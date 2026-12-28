"""FastAPI application: admin API, QR rendering, redirects and the Vue frontend."""
import hashlib
import io
import ipaddress
import json
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections import Counter, OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field, field_validator, model_validator

from . import config, db
from .auth import (
    MIN_PASSWORD_LENGTH,
    check_password,
    make_token,
    password_changed_in_app,
    require_auth,
    set_password,
)
from .qr import QRStyle, render_png, render_svg
from .ua import parse_ua

SLUG_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RESERVED_SLUGS = {"api", "assets", "admin", "health", "static"}
SLUG_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")
MAX_FILE_BYTES = config.MAX_FILE_MB * 1024 * 1024
TAG_STRIP_RE = re.compile(r"[^\w -]+")
FILENAME_STRIP_RE = re.compile(r"[^A-Za-z0-9 ._-]+")
MAX_TAGS = 12


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    cleanup_orphan_files()
    if password_changed_in_app():
        print("\n  [dynamic-qr] Using the admin password set in the dashboard "
              "(run `python main.py --reset-password` to go back to ADMIN_PASSWORD).\n", flush=True)
    elif not config.ADMIN_PASSWORD_FROM_ENV:
        print(
            "\n  [dynamic-qr] ADMIN_PASSWORD is not set. A generated password is stored in "
            f"{config.DATA_DIR / '.admin_password'}\n  [dynamic-qr] Admin password: {config.ADMIN_PASSWORD}\n",
            flush=True,
        )
    yield


app = FastAPI(
    title="Dynamic QR",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
    lifespan=lifespan,
)

auth_dep = [Depends(require_auth)]


# --------------------------------------------------------------------------- helpers

def validate_url(value: str) -> str:
    value = value.strip()
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    if len(value) > 4096:
        raise ValueError("URL is too long")
    return value


def validate_slug(value: str) -> str:
    value = value.strip()
    if not SLUG_RE.match(value):
        raise ValueError("Slug may only contain letters, numbers, '-' and '_' (max 64)")
    if value.lower() in RESERVED_SLUGS:
        raise ValueError(f"'{value}' is reserved")
    return value


BASE_URL_KEY = "base_url"


def saved_base_url() -> str:
    """Public address set on the Settings page ('' when not set)."""
    return db.get_setting(BASE_URL_KEY) or ""


def base_url_source(request: Request) -> tuple[str, str]:
    """(url, source): the Settings page wins, then the BASE_URL env var, then the request host."""
    cached = getattr(request.state, "base_url", None)
    if cached:
        return cached
    saved = saved_base_url()
    if saved:
        result = (saved, "settings")
    elif config.BASE_URL:
        result = (config.BASE_URL, "env")
    else:
        result = (str(request.base_url).rstrip("/"), "request")
    request.state.base_url = result  # one lookup per request, even for long lists
    return result


def base_url(request: Request) -> str:
    return base_url_source(request)[0]


def normalize_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Use a full address such as https://go.example.com")
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("The address can't contain a query, fragment or login")
    if len(value) > 255:
        raise ValueError("The address is too long")
    return value


def exposes_server_address(url: str) -> bool:
    """True when short links would contain a raw IP address or a local hostname.

    Anyone scanning such a QR code sees the server's address, and the code breaks
    if the IP changes. Setting BASE_URL to a domain avoids both.
    """
    host = (urlparse(url).hostname or "").strip("[]").lower()
    if host in ("localhost", "") or host.endswith((".local", ".localhost", ".internal")):
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def qr_data(row: sqlite3.Row, style: QRStyle, request: Request) -> str:
    """The text a link's QR code encodes: the short link by default, or the destination.

    Links that serve an uploaded file always encode the short link: that is the
    only address the file is reachable at, and it keeps the file replaceable.
    """
    if style.encode == "direct" and not row["file_id"]:
        return row["target_url"]
    return f"{base_url(request)}/{row['slug']}"


# --------------------------------------------------------------------------- tags

def normalize_tags(values: list[str]) -> list[str]:
    """Lower-case, trimmed, de-duplicated tags (letters, digits, space, '-', '_')."""
    out: list[str] = []
    for value in values:
        tag = " ".join(TAG_STRIP_RE.sub("", str(value)).split()).lower()[:32]
        if tag and tag not in out:
            out.append(tag)
    return out[:MAX_TAGS]


def tags_to_db(tags: list[str]) -> str:
    return f",{','.join(tags)}," if tags else ""


def tags_from_db(value: str) -> list[str]:
    return [t for t in (value or "").split(",") if t]


# --------------------------------------------------------------------------- files

def sniff_file(head: bytes) -> tuple[str, str] | None:
    """(mime, extension) from the file's first bytes. Only PDFs and raster images
    are accepted, so nothing uploaded can run script in the dashboard's origin."""
    if b"%PDF-" in head[:1024]:
        return "application/pdf", "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif", "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def clean_filename(name: str | None, ext: str) -> str:
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    stem = base.rsplit(".", 1)[0] if "." in base else base
    stem = " ".join(FILENAME_STRIP_RE.sub("", stem).split()).strip(" .")[:80]
    return f"{stem or 'file'}.{ext}"


def delete_file(conn: sqlite3.Connection, file_id: str | None) -> None:
    if not file_id or not UPLOAD_ID_RE.match(file_id):
        return
    conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
    (config.FILE_DIR / file_id).unlink(missing_ok=True)


def cleanup_orphan_files() -> None:
    """Remove uploads that were never attached to a link (e.g. a dialog that was cancelled)."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT id FROM files WHERE created_at < ? "
            "AND id NOT IN (SELECT file_id FROM links WHERE file_id IS NOT NULL)",
            (cutoff,),
        ).fetchall()
        for r in rows:
            delete_file(conn, r["id"])
        conn.commit()
    except sqlite3.OperationalError:
        pass
    finally:
        conn.close()


def check_file_free(conn: sqlite3.Connection, file_id: str, link_id: int | None = None) -> None:
    """The file must exist and must not already belong to another link."""
    if not conn.execute("SELECT 1 FROM files WHERE id = ?", (file_id,)).fetchone():
        raise HTTPException(400, "Uploaded file not found. Please upload it again.")
    other = conn.execute(
        "SELECT 1 FROM links WHERE file_id = ? AND id IS NOT ?", (file_id, link_id)
    ).fetchone()
    if other:
        raise HTTPException(409, "That file is already used by another link")


def new_slug(conn: sqlite3.Connection, length: int = 6) -> str:
    for attempt in range(20):
        slug = "".join(secrets.choice(SLUG_ALPHABET) for _ in range(length + attempt // 5))
        if not conn.execute("SELECT 1 FROM links WHERE slug = ?", (slug,)).fetchone():
            return slug
    raise HTTPException(500, "Could not generate a unique slug")


LINK_SELECT = (
    "SELECT links.*, files.name AS file_name, files.mime AS file_mime, files.size AS file_size "
    "FROM links LEFT JOIN files ON files.id = links.file_id"
)


def link_out(row: sqlite3.Row, request: Request) -> dict:
    data = dict(row)
    data["active"] = bool(data["active"])
    data["qr_style"] = json.loads(data["qr_style"] or "{}")
    data["short_url"] = f"{base_url(request)}/{data['slug']}"
    data["tags"] = tags_from_db(data.get("tags", ""))
    name, mime, size = data.pop("file_name", None), data.pop("file_mime", None), data.pop("file_size", None)
    file_id = data.pop("file_id", None)
    data["file"] = {"id": file_id, "name": name, "mime": mime, "size": size} if file_id else None
    if file_id:
        data["qr_style"]["encode"] = "short"  # see qr_data()
    return data


def get_link_row(conn: sqlite3.Connection, link_id: int) -> sqlite3.Row:
    row = conn.execute(f"{LINK_SELECT} WHERE links.id = ?", (link_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Link not found")
    return row


# Rendered images are cached in memory: list pages ask for the same thumbnails on
# every visit and encoding a QR code (mask search) is the slow part.
_QR_CACHE: "OrderedDict[str, tuple[bytes, str]]" = OrderedDict()
_QR_CACHE_MAX = 300
_QR_LOCK = threading.Lock()


def _render_cached(data: str, style: QRStyle, fmt: str, size: int) -> tuple[bytes, str, str]:
    key = hashlib.sha256(f"{fmt}|{size}|{data}|{style.model_dump_json()}".encode()).hexdigest()
    with _QR_LOCK:
        hit = _QR_CACHE.get(key)
        if hit is not None:
            _QR_CACHE.move_to_end(key)
    if hit is None:
        if fmt == "svg":
            hit = (render_svg(data, style, size), "image/svg+xml")
        else:
            hit = (render_png(data, style, size), "image/png")
        with _QR_LOCK:
            _QR_CACHE[key] = hit
            while len(_QR_CACHE) > _QR_CACHE_MAX:
                _QR_CACHE.popitem(last=False)
    return hit[0], hit[1], f'"{key[:32]}"'


def qr_response(data: str, style: QRStyle, fmt: str, size: int, filename: str | None = None,
                request: Request | None = None) -> Response:
    try:
        body, media, etag = _render_cached(data, style, fmt, size)
    except ValueError as exc:  # e.g. data too long for a QR code
        raise HTTPException(400, str(exc)) from exc
    # Private cache that must revalidate: an unchanged code costs a 304, a changed one is re-sent.
    headers = {"Cache-Control": "private, no-cache", "ETag": etag}
    if request is not None and request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    if filename:
        headers["Content-Disposition"] = f'attachment; filename="{filename}.{fmt}"'
    return Response(body, media_type=media, headers=headers)


# --------------------------------------------------------------------------- models

class LoginIn(BaseModel):
    password: str


class BaseUrlIn(BaseModel):
    base_url: str = Field("", max_length=300)  # "" clears the saved value

    @field_validator("base_url")
    @classmethod
    def _base(cls, v: str) -> str:
        return normalize_base_url(v) if v.strip() else ""


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=256)


Kind = Literal["qr", "link"]


def validate_file_id(v: Optional[str]) -> Optional[str]:
    if v is None or not v.strip():
        return None
    if not UPLOAD_ID_RE.match(v.strip()):
        raise ValueError("Invalid file id")
    return v.strip()


class LinkCreate(BaseModel):
    """A link goes to a URL (target_url) or serves an uploaded file (file_id)."""
    target_url: Optional[str] = None
    file_id: Optional[str] = None
    kind: Kind = "qr"
    slug: Optional[str] = None
    title: str = Field("", max_length=200)
    tags: list[str] = Field(default_factory=list, max_length=50)
    qr_style: Optional[QRStyle] = None

    @field_validator("target_url")
    @classmethod
    def _url(cls, v: Optional[str]) -> Optional[str]:
        return validate_url(v) if v and v.strip() else None

    @field_validator("file_id")
    @classmethod
    def _file(cls, v: Optional[str]) -> Optional[str]:
        return validate_file_id(v)

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: Optional[str]) -> Optional[str]:
        return validate_slug(v) if v and v.strip() else None

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        return normalize_tags(v)

    @model_validator(mode="after")
    def _target(self):
        if bool(self.target_url) == bool(self.file_id):
            raise ValueError("Give either a destination URL or an uploaded file")
        return self


class LinkUpdate(BaseModel):
    """Setting target_url switches a file link back to a URL; setting file_id does the reverse."""
    target_url: Optional[str] = None
    file_id: Optional[str] = None
    kind: Optional[Kind] = None
    slug: Optional[str] = None
    title: Optional[str] = Field(None, max_length=200)
    tags: Optional[list[str]] = Field(None, max_length=50)
    active: Optional[bool] = None
    qr_style: Optional[QRStyle] = None

    @field_validator("target_url")
    @classmethod
    def _url(cls, v: Optional[str]) -> Optional[str]:
        return validate_url(v) if v is not None else None

    @field_validator("file_id")
    @classmethod
    def _file(cls, v: Optional[str]) -> Optional[str]:
        return validate_file_id(v)

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: Optional[str]) -> Optional[str]:
        return validate_slug(v) if v is not None else None

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        return normalize_tags(v) if v is not None else None


class RenderIn(BaseModel):
    data: str = Field(min_length=1, max_length=2000)
    style: QRStyle = Field(default_factory=QRStyle)
    format: Literal["png", "svg"] = "png"
    size: int = Field(512, ge=128, le=4096)


# --------------------------------------------------------------------------- auth & meta

@app.get("/health", include_in_schema=False)
def health():
    return {"ok": True}


@app.post("/api/login")
def login(body: LoginIn):
    if not check_password(body.password):
        time.sleep(1)  # slow down brute force
        raise HTTPException(401, "Wrong password")
    return {"token": make_token()}


@app.post("/api/password", dependencies=auth_dep)
def change_password(body: PasswordChangeIn):
    if not check_password(body.current_password):
        time.sleep(1)
        raise HTTPException(400, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(400, "New password must be different from the current one")
    set_password(body.new_password)
    # Old tokens are now invalid everywhere; hand this session a fresh one.
    return {"token": make_token()}


@app.get("/api/me", dependencies=auth_dep)
def me(request: Request):
    url, source = base_url_source(request)
    return {
        "ok": True,
        "base_url": url,
        "base_url_source": source,  # settings | env | request
        "base_url_configured": source != "request",
        "saved_base_url": saved_base_url(),
        "env_base_url": config.BASE_URL,
        "exposes_server_address": exposes_server_address(url),
    }


@app.put("/api/settings/base-url", dependencies=auth_dep)
def update_base_url(body: BaseUrlIn, request: Request):
    db.set_setting(BASE_URL_KEY, body.base_url or None)
    request.state.base_url = None
    return me(request)


@app.get("/api/overview", dependencies=auth_dep)
def overview(conn: sqlite3.Connection = Depends(db.get_db)):
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    counts = dict(conn.execute("SELECT kind, COUNT(*) FROM links GROUP BY kind").fetchall())
    clicks = conn.execute("SELECT COALESCE(SUM(clicks), 0) FROM links").fetchone()[0]
    recent = conn.execute("SELECT COUNT(*) FROM clicks WHERE ts >= ?", (week_ago,)).fetchone()[0]
    return {
        "qr_codes": counts.get("qr", 0),
        "short_links": counts.get("link", 0),
        "clicks": clicks,
        "clicks_7d": recent,
    }


# --------------------------------------------------------------------------- links

@app.get("/api/links", dependencies=auth_dep)
def list_links(
    request: Request,
    q: str = "",
    kind: Optional[Kind] = None,
    tag: str = "",
    conn: sqlite3.Connection = Depends(db.get_db),
):
    where, params = [], []
    if kind:
        where.append("links.kind = ?")
        params.append(kind)
    if tag.strip():
        where.append("instr(links.tags, ?) > 0")
        params.append(f",{tag.strip().lower()},")
    if q.strip():
        where.append(
            "(links.slug LIKE ? OR links.target_url LIKE ? OR links.title LIKE ? "
            "OR links.tags LIKE ? OR files.name LIKE ?)"
        )
        params += [f"%{q.strip()}%"] * 5
    sql = LINK_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY links.id DESC"
    return [link_out(r, request) for r in conn.execute(sql, params).fetchall()]


@app.get("/api/tags", dependencies=auth_dep)
def list_tags(kind: Optional[Kind] = None, conn: sqlite3.Connection = Depends(db.get_db)):
    """Every tag in use with how many links carry it, alphabetically."""
    sql, params = "SELECT tags FROM links WHERE tags != ''", []
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    counts = Counter(t for (value,) in conn.execute(sql, params).fetchall() for t in tags_from_db(value))
    return [{"tag": t, "count": c} for t, c in sorted(counts.items())]


@app.post("/api/links", dependencies=auth_dep, status_code=201)
def create_link(body: LinkCreate, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    if body.file_id:
        check_file_free(conn, body.file_id)
    slug = body.slug or new_slug(conn)
    style = (body.qr_style or QRStyle()).model_dump_json()
    try:
        cur = conn.execute(
            "INSERT INTO links (slug, kind, target_url, file_id, title, tags, qr_style) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (slug, body.kind, body.target_url or "", body.file_id, body.title.strip(),
             tags_to_db(body.tags), style),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, f"Slug '{slug}' is already taken") from exc
    return link_out(get_link_row(conn, cur.lastrowid), request)


@app.get("/api/links/{link_id}", dependencies=auth_dep)
def get_link(link_id: int, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    return link_out(get_link_row(conn, link_id), request)


@app.patch("/api/links/{link_id}", dependencies=auth_dep)
def update_link(link_id: int, body: LinkUpdate, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    old_file = get_link_row(conn, link_id)["file_id"]
    fields = body.model_dump(exclude_unset=True)
    updates: dict = {}
    # Destination: a new file replaces the URL (or the old file); a URL replaces the file.
    if body.file_id:
        check_file_free(conn, body.file_id, link_id)
        updates["file_id"] = body.file_id
        updates["target_url"] = ""
    elif body.target_url:
        updates["target_url"] = body.target_url
        updates["file_id"] = None
    for key, value in fields.items():
        if value is None or key in ("file_id", "target_url"):
            continue
        if key == "qr_style":
            updates[key] = body.qr_style.model_dump_json()
        elif key == "active":
            updates[key] = int(value)
        elif key == "title":
            updates[key] = value.strip()
        elif key == "tags":
            updates[key] = tags_to_db(value)
        else:
            updates[key] = value
    if updates:
        sets = ", ".join(f"{k} = ?" for k in updates)
        try:
            conn.execute(
                f"UPDATE links SET {sets}, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                (*updates.values(), link_id),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "That slug is already taken") from exc
        if old_file and "file_id" in updates and updates["file_id"] != old_file:
            delete_file(conn, old_file)  # replaced, or switched back to a URL
    return link_out(get_link_row(conn, link_id), request)


@app.delete("/api/links/{link_id}", dependencies=auth_dep, status_code=204)
def delete_link(link_id: int, conn: sqlite3.Connection = Depends(db.get_db)):
    row = get_link_row(conn, link_id)
    conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
    delete_file(conn, row["file_id"])
    return Response(status_code=204)


@app.get("/api/links/{link_id}/stats", dependencies=auth_dep)
def link_stats(link_id: int, days: int = Query(30, ge=1, le=365), conn: sqlite3.Connection = Depends(db.get_db)):
    row = get_link_row(conn, link_id)
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    since = start.isoformat()

    per_day = dict(conn.execute(
        "SELECT substr(ts, 1, 10) AS day, COUNT(*) FROM clicks WHERE link_id = ? AND ts >= ? GROUP BY day",
        (link_id, since),
    ).fetchall())
    daily = [
        {"day": (d := (start + timedelta(days=i)).isoformat()), "count": per_day.get(d, 0)}
        for i in range(days)
    ]

    def top(column: str) -> list:
        rows = conn.execute(
            f"SELECT {column} AS label, COUNT(*) AS count FROM clicks WHERE link_id = ? AND ts >= ? "
            f"GROUP BY {column} ORDER BY count DESC LIMIT 8",
            (link_id, since),
        ).fetchall()
        return [{"label": r["label"] or "Direct", "count": r["count"]} for r in rows]

    return {
        "total": row["clicks"],
        "period_total": sum(d["count"] for d in daily),
        "daily": daily,
        "referrers": top("referrer"),
        "devices": top("device"),
        "browsers": top("browser"),
        "os": top("os"),
    }


# --------------------------------------------------------------------------- QR & uploads

@app.post("/api/qr/render", dependencies=auth_dep)
def render_qr(body: RenderIn):
    return qr_response(body.data, body.style, body.format, body.size)


@app.get("/api/links/{link_id}/qr.{fmt}", dependencies=auth_dep)
def link_qr(
    link_id: int,
    fmt: Literal["png", "svg"],
    request: Request,
    size: int = Query(1024, ge=128, le=4096),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    row = get_link_row(conn, link_id)
    style = QRStyle.model_validate_json(row["qr_style"] or "{}")
    return qr_response(qr_data(row, style, request), style, fmt, size, filename=f"qr-{row['slug']}", request=request)


@app.post("/api/uploads", dependencies=auth_dep)
async def upload_logo(file: UploadFile = File(...)):
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Logo must be 5 MB or smaller")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception as exc:
        raise HTTPException(400, "Unsupported image. Use PNG, JPG, WebP or GIF.") from exc
    img = img.convert("RGBA")
    img.thumbnail((1024, 1024))
    upload_id = uuid.uuid4().hex
    img.save(config.UPLOAD_DIR / f"{upload_id}.png", "PNG")
    return {"id": upload_id}


@app.get("/api/uploads/{upload_id}", include_in_schema=False)
def get_upload(upload_id: str):
    path = config.UPLOAD_DIR / f"{upload_id}.png"
    if not UPLOAD_ID_RE.match(upload_id) or not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="image/png")


@app.post("/api/files", dependencies=auth_dep, status_code=201)
async def upload_file(file: UploadFile = File(...), conn: sqlite3.Connection = Depends(db.get_db)):
    """Upload a PDF or image for a link to serve (a menu, flyer, price list, ...)."""
    head = await file.read(2048)
    sniffed = sniff_file(head)
    if not sniffed:
        raise HTTPException(415, "Upload a PDF or an image (PNG, JPG, WebP or GIF)")
    mime, ext = sniffed
    file_id = uuid.uuid4().hex
    path = config.FILE_DIR / file_id
    size = len(head)
    try:
        with open(path, "wb") as out:
            out.write(head)
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise HTTPException(413, f"File must be {config.MAX_FILE_MB} MB or smaller")
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    name = clean_filename(file.filename, ext)
    conn.execute("INSERT INTO files (id, name, mime, size) VALUES (?, ?, ?, ?)", (file_id, name, mime, size))
    cleanup_orphan_files()
    return {"id": file_id, "name": name, "mime": mime, "size": size}


# --------------------------------------------------------------------------- frontend & redirects

NOT_FOUND_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Link not found</title>
<style>body{font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;
background:#09090b;color:#fafafa;text-align:center}h1{font-size:3rem;margin:0}p{color:#a1a1aa}</style></head>
<body><div><h1>404</h1><p>This link doesn't exist or has been disabled.</p></div></body></html>"""

app.mount("/assets", StaticFiles(directory=config.STATIC_DIR / "assets", check_dir=False), name="assets")


@app.get("/", include_in_schema=False)
def index():
    page = config.STATIC_DIR / "index.html"
    if page.exists():
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
    return HTMLResponse(
        "<h1>Dynamic QR API is running</h1><p>Frontend not built yet: run "
        "<code>npm install && npm run build</code> inside <code>frontend/</code>. "
        "API docs: <a href='api/docs'>/api/docs</a></p>"
    )


@app.get("/{slug}", include_in_schema=False)
def follow(slug: str, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    static_file = config.STATIC_DIR / slug  # favicon.svg, robots.txt, ...
    if "." in slug and static_file.is_file():
        return FileResponse(static_file)

    row = conn.execute(
        "SELECT links.id, links.target_url, links.active, links.file_id, files.name AS file_name, "
        "files.mime AS file_mime FROM links LEFT JOIN files ON files.id = links.file_id "
        "WHERE links.slug = ?",
        (slug,),
    ).fetchone()
    if not row or not row["active"]:
        return HTMLResponse(NOT_FOUND_HTML, status_code=404)
    file_path = config.FILE_DIR / row["file_id"] if row["file_id"] and row["file_mime"] else None
    if row["file_id"] and not (file_path and file_path.is_file()):
        return HTMLResponse(NOT_FOUND_HTML, status_code=404)

    info = parse_ua(request.headers.get("user-agent", ""))
    if not info["bot"]:  # link-preview bots and crawlers don't count as clicks
        ref = urlparse(request.headers.get("referer", "")).netloc
        ip = request.client.host if (config.STORE_IP and request.client) else None
        conn.execute(
            "INSERT INTO clicks (link_id, referrer, device, browser, os, ip) VALUES (?, ?, ?, ?, ?, ?)",
            (row["id"], ref, info["device"], info["browser"], info["os"], ip),
        )
        conn.execute("UPDATE links SET clicks = clicks + 1 WHERE id = ?", (row["id"],))

    if file_path:
        # Served at the short URL itself (no redirect), so the address stays short and
        # the file can be replaced later. no-store makes phones fetch the newest version.
        return FileResponse(file_path, media_type=row["file_mime"], headers={
            "Cache-Control": "no-store, max-age=0",
            "Content-Disposition": f'inline; filename="{row["file_name"]}"',
            "X-Content-Type-Options": "nosniff",
        })

    # 302 (not 301) so browsers never cache it, which keeps the link editable.
    return RedirectResponse(row["target_url"], status_code=302, headers={"Cache-Control": "no-store, max-age=0"})
