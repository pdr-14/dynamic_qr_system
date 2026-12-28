"""FastAPI application: admin API, QR rendering, redirects and the Vue frontend."""
import asyncio
import csv
import hashlib
import hmac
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
from typing import Any, Literal, Optional
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field, field_validator
from starlette.background import BackgroundTask

from . import backup, config, db, pages
from .auth import (
    MIN_PASSWORD_LENGTH,
    check_link_password,
    check_password,
    hash_link_password,
    link_pass_cookie,
    make_token,
    new_api_key,
    password_changed_in_app,
    require_auth,
    require_session,
    set_password,
)
from .content import CONTENT_TYPES, SHORT_ONLY, STATIC_ONLY, LinkType, direct_data, validate_content, vcard_text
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

auth_dep = [Depends(require_auth)]  # dashboard session or API key
session_dep = [Depends(require_session)]  # dashboard session only


# --------------------------------------------------------------------------- helpers

def validate_url(value: str) -> str:
    value = value.strip()
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    if re.search(r"\s", value):
        raise ValueError("That doesn't look like a web address")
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


def row_direct_data(row: sqlite3.Row) -> Optional[str]:
    return direct_data(row["type"], row["target_url"], json.loads(row["content"] or "{}"))


def qr_data(row: sqlite3.Row, style: QRStyle, request: Request) -> str:
    """The text a link's QR code encodes: the short link by default, or the content itself.

    Files and link pages always encode the short link (it's the only address they
    have); Wi-Fi always encodes the network itself (a web link can't join one).
    """
    if row["type"] in STATIC_ONLY or (style.encode == "direct" and row["type"] not in SHORT_ONLY):
        data = row_direct_data(row)
        if data:
            return data
    return f"{base_url(request)}/{row['slug']}"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def checked_content(link_type: str, raw: Any) -> str:
    try:
        return json.dumps(validate_content(link_type, raw))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def normalize_web_url(value: str) -> str:
    """Accept 'example.com' (CSV imports, API callers) and add https://."""
    value = value.strip()
    return value if re.match(r"^[a-z][a-z0-9+.-]*://", value, re.I) else f"https://{value}"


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
    data["content"] = json.loads(data.get("content") or "{}")
    name, mime, size = data.pop("file_name", None), data.pop("file_mime", None), data.pop("file_size", None)
    file_id = data.pop("file_id", None)
    data["file"] = {"id": file_id, "name": name, "mime": mime, "size": size} if file_id else None
    data["has_password"] = bool(data.pop("password_hash", None))
    data["expired"] = bool(data.get("expires_at") and data["expires_at"] <= now_iso())
    # What the code holds when it encodes the content directly (None for files and pages).
    data["direct_data"] = direct_data(data["type"], data["target_url"], data["content"])
    if data["type"] in SHORT_ONLY:
        data["qr_style"]["encode"] = "short"  # see qr_data()
    elif data["type"] in STATIC_ONLY:
        data["qr_style"]["encode"] = "direct"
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
    """What the link opens depends on ``type``:

    * url: ``target_url``  ·  file: ``file_id`` (from POST /api/files)
    * page, vcard, wifi, phone, sms, email: ``content`` (see the schema of each in content.py)

    ``type`` may be left out: it is then "file" when file_id is given, else "url".
    """
    type: Optional[LinkType] = None
    target_url: Optional[str] = None
    file_id: Optional[str] = None
    content: Optional[dict] = None
    kind: Kind = "qr"
    slug: Optional[str] = None
    title: str = Field("", max_length=200)
    tags: list[str] = Field(default_factory=list, max_length=50)
    qr_style: Optional[QRStyle] = None
    expires_at: Optional[datetime] = None
    password: Optional[str] = Field(None, max_length=128)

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


class LinkUpdate(BaseModel):
    """Send only what changes. Changing ``type`` needs the matching target_url, file_id or content.

    ``expires_at: null`` removes the expiry and ``password: ""`` removes the password.
    """
    type: Optional[LinkType] = None
    target_url: Optional[str] = None
    file_id: Optional[str] = None
    content: Optional[dict] = None
    kind: Optional[Kind] = None
    slug: Optional[str] = None
    title: Optional[str] = Field(None, max_length=200)
    tags: Optional[list[str]] = Field(None, max_length=50)
    active: Optional[bool] = None
    qr_style: Optional[QRStyle] = None
    expires_at: Optional[datetime] = None
    password: Optional[str] = Field(None, max_length=128)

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


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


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


@app.post("/api/password", dependencies=session_dep)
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


@app.put("/api/settings/base-url", dependencies=session_dep)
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
            "OR links.tags LIKE ? OR files.name LIKE ? OR links.content LIKE ?)"
        )
        params += [f"%{q.strip()}%"] * 6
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


def check_kind_type(kind: str, link_type: str) -> None:
    if kind == "link" and link_type in STATIC_ONLY:
        raise HTTPException(400, "Wi-Fi only works as a QR code")


def insert_link(conn: sqlite3.Connection, *, kind: str, link_type: str, target_url: str = "",
                file_id: Optional[str] = None, content: str = "{}", slug: Optional[str] = None,
                title: str = "", tags: list[str] | None = None, qr_style: Optional[QRStyle] = None,
                expires_at: Optional[str] = None, password_hash: Optional[str] = None,
                active: bool = True) -> int:
    check_kind_type(kind, link_type)
    slug = slug or new_slug(conn)
    try:
        cur = conn.execute(
            "INSERT INTO links (slug, kind, type, target_url, file_id, content, title, tags, qr_style, "
            "expires_at, password_hash, active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (slug, kind, link_type, target_url, file_id, content, title.strip(), tags_to_db(tags or []),
             (qr_style or QRStyle()).model_dump_json(), expires_at, password_hash, int(active)),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, f"Slug '{slug}' is already taken") from exc
    return cur.lastrowid


@app.post("/api/links", dependencies=auth_dep, status_code=201)
def create_link(body: LinkCreate, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    link_type = body.type or ("file" if body.file_id else "url")
    target_url, file_id, content = "", None, "{}"
    if link_type == "url":
        if not body.target_url:
            raise HTTPException(422, "Enter the destination URL")
        target_url = body.target_url
    elif link_type == "file":
        if not body.file_id:
            raise HTTPException(422, "Upload a file first")
        check_file_free(conn, body.file_id)
        file_id = body.file_id
    else:
        content = checked_content(link_type, body.content)
    link_id = insert_link(
        conn, kind=body.kind, link_type=link_type, target_url=target_url, file_id=file_id,
        content=content, slug=body.slug, title=body.title, tags=body.tags, qr_style=body.qr_style,
        expires_at=to_iso(body.expires_at),
        password_hash=hash_link_password(body.password) if body.password else None,
    )
    return link_out(get_link_row(conn, link_id), request)


@app.get("/api/links/{link_id}", dependencies=auth_dep)
def get_link(link_id: int, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    return link_out(get_link_row(conn, link_id), request)


@app.patch("/api/links/{link_id}", dependencies=auth_dep)
def update_link(link_id: int, body: LinkUpdate, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    row = get_link_row(conn, link_id)
    old_file, cur_type = row["file_id"], row["type"]
    fields = body.model_dump(exclude_unset=True)
    updates: dict = {}

    # What the link opens. A new type replaces the old destination (and deletes an old file).
    new_type = body.type or ("file" if body.file_id else "url" if body.target_url else None)
    if new_type is None and body.content is not None:
        new_type = cur_type
    if new_type == "url":
        url = body.target_url or (row["target_url"] if cur_type == "url" else None)
        if not url:
            raise HTTPException(422, "Enter the destination URL")
        updates.update(type="url", target_url=url, file_id=None, content="{}")
    elif new_type == "file":
        file_id = body.file_id or (old_file if cur_type == "file" else None)
        if not file_id:
            raise HTTPException(422, "Upload a file first")
        if body.file_id:
            check_file_free(conn, body.file_id, link_id)
        updates.update(type="file", target_url="", file_id=file_id, content="{}")
    elif new_type in CONTENT_TYPES:
        if body.content is not None:
            raw = body.content
        elif cur_type == new_type:
            raw = json.loads(row["content"] or "{}")
        else:
            raise HTTPException(422, "Fill in the details for this type")
        updates.update(type=new_type, target_url="", file_id=None, content=checked_content(new_type, raw))
    check_kind_type(body.kind or row["kind"], updates.get("type", cur_type))
    if cur_type in STATIC_ONLY and updates.get("type", cur_type) not in STATIC_ONLY and body.qr_style is None:
        # Leaving Wi-Fi: go back to the editable short link rather than a static code.
        style = json.loads(row["qr_style"] or "{}")
        style["encode"] = "short"
        updates["qr_style"] = json.dumps(style)

    # Expiry and password: an explicit null / "" removes them.
    if "expires_at" in fields:
        updates["expires_at"] = to_iso(body.expires_at)
    if "password" in fields:
        updates["password_hash"] = hash_link_password(body.password) if body.password else None

    for key, value in fields.items():
        if value is None or key in ("type", "file_id", "target_url", "content", "expires_at", "password"):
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
            delete_file(conn, old_file)  # replaced, or switched to another type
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


# --------------------------------------------------------------------------- API keys

@app.get("/api/keys", dependencies=session_dep)
def list_api_keys(conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute("SELECT id, name, prefix, created_at, last_used_at FROM api_keys ORDER BY id DESC")
    return [dict(r) for r in rows.fetchall()]


@app.post("/api/keys", dependencies=session_dep, status_code=201)
def create_api_key(body: ApiKeyIn, conn: sqlite3.Connection = Depends(db.get_db)):
    """The key is returned once. Send it as ``Authorization: Bearer <key>`` or ``X-API-Key: <key>``."""
    key, prefix, key_hash = new_api_key()
    cur = conn.execute(
        "INSERT INTO api_keys (name, prefix, key_hash) VALUES (?, ?, ?)", (body.name.strip(), prefix, key_hash)
    )
    row = conn.execute("SELECT id, name, prefix, created_at, last_used_at FROM api_keys WHERE id = ?",
                       (cur.lastrowid,)).fetchone()
    return {**dict(row), "key": key}


@app.delete("/api/keys/{key_id}", dependencies=session_dep, status_code=204)
def delete_api_key(key_id: int, conn: sqlite3.Connection = Depends(db.get_db)):
    if not conn.execute("DELETE FROM api_keys WHERE id = ?", (key_id,)).rowcount:
        raise HTTPException(404, "API key not found")
    return Response(status_code=204)


# --------------------------------------------------------------------------- backup & restore

@app.get("/api/backup", dependencies=session_dep)
def download_backup():
    """A zip with the database, QR logos and uploaded files."""
    path = backup.temp_path(".zip")
    try:
        backup.make_backup(path)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    name = f"dynamic-qr-backup-{datetime.now(timezone.utc):%Y%m%d-%H%M}.zip"
    return FileResponse(path, media_type="application/zip", filename=name,
                        background=BackgroundTask(path.unlink, missing_ok=True),
                        headers={"Cache-Control": "no-store"})


@app.post("/api/restore", dependencies=session_dep)
async def restore(file: UploadFile = File(...)):
    """Replace everything with a backup zip. Returns a fresh session token, because a
    backup may carry a different admin password."""
    path = backup.temp_path(".zip")
    try:
        with open(path, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                out.write(chunk)
        try:
            result = await run_in_threadpool(backup.restore_backup, path)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    finally:
        path.unlink(missing_ok=True)
    with _QR_LOCK:
        _QR_CACHE.clear()
    return {**result, "token": make_token()}


# --------------------------------------------------------------------------- CSV import & export

CSV_COLUMNS = ["kind", "type", "slug", "title", "target_url", "content", "tags", "active",
               "clicks", "created_at", "short_url"]
CSV_RISKY = ("=", "+", "-", "@", "\t", "\r")
MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 5000


def csv_cell(value: Any) -> str:
    """Stop spreadsheet apps from running cell text as a formula."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(CSV_RISKY) else text


def csv_uncell(text: str | None) -> str:
    text = (text or "").strip()
    return text[1:] if text.startswith("'") and text[1:].startswith(CSV_RISKY) else text


@app.get("/api/export.csv", dependencies=auth_dep)
def export_csv(request: Request, kind: Optional[Kind] = None, conn: sqlite3.Connection = Depends(db.get_db)):
    """Every link as CSV. File links are listed, but the files themselves are only in backups."""
    sql, params = LINK_SELECT, []
    if kind:
        sql += " WHERE links.kind = ?"
        params.append(kind)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    for row in conn.execute(sql + " ORDER BY links.id", params).fetchall():
        link = link_out(row, request)
        content = link["content"] if link["type"] in CONTENT_TYPES else ""
        writer.writerow([csv_cell(v) for v in (
            link["kind"], link["type"], link["slug"], link["title"],
            link["target_url"] or (link["file"]["name"] if link["file"] else ""),
            json.dumps(content, ensure_ascii=False) if content else "",
            ", ".join(link["tags"]), "yes" if link["active"] else "no",
            link["clicks"], link["created_at"], link["short_url"],
        )])
    name = f"links-{datetime.now(timezone.utc):%Y%m%d}.csv"
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store",
    })


@app.post("/api/import", dependencies=auth_dep)
async def import_csv(
    file: UploadFile = File(...),
    kind: Kind = Form("link"),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    """Create links from a CSV. Needs a ``target_url`` (or ``url``) column; ``slug``, ``title``,
    ``tags``, ``kind``, ``type``, ``content`` and ``active`` are optional. The same columns as
    the export, so an export can be imported elsewhere. ``kind`` is used for rows without one."""
    raw = await file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSV must be 5 MB or smaller")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    fields = {(f or "").strip().lower() for f in (reader.fieldnames or [])}
    if not fields & {"target_url", "url", "destination", "content"}:
        raise HTTPException(400, "The CSV needs a 'target_url' column (a header row with column names)")

    created, skipped = 0, []
    for line, rec in enumerate(reader, start=2):
        if line - 1 > MAX_CSV_ROWS:
            skipped.append({"row": line, "error": f"Only the first {MAX_CSV_ROWS} rows are imported"})
            break
        rec = {(k or "").strip().lower(): csv_uncell(v if isinstance(v, str) else "") for k, v in rec.items()}
        if not any(rec.values()):
            continue
        try:
            row_kind = rec.get("kind") if rec.get("kind") in ("qr", "link") else kind
            link_type = rec.get("type") or "url"
            target_url, content = "", "{}"
            if link_type == "file":
                raise ValueError("File links can't be imported from CSV (use a backup instead)")
            if link_type == "url":
                url = rec.get("target_url") or rec.get("url") or rec.get("destination") or ""
                if not url:
                    raise ValueError("No destination URL")
                target_url = validate_url(normalize_web_url(url))
            elif link_type in CONTENT_TYPES:
                try:
                    data = json.loads(rec.get("content") or "")
                except json.JSONDecodeError as exc:
                    raise ValueError("The content column isn't valid JSON") from exc
                content = json.dumps(validate_content(link_type, data))
            else:
                raise ValueError(f"Unknown type '{link_type}'")
            slug = validate_slug(rec["slug"]) if rec.get("slug") else None
            tags = normalize_tags(re.split(r"[,;|]", rec.get("tags", "")))
            active = rec.get("active", "").lower() not in ("no", "false", "0", "paused")
            insert_link(conn, kind=row_kind, link_type=link_type, target_url=target_url, content=content,
                        slug=slug, title=rec.get("title", "")[:200], tags=tags, active=active)
            created += 1
        except HTTPException as exc:
            skipped.append({"row": line, "error": exc.detail})
        except ValueError as exc:
            skipped.append({"row": line, "error": str(exc)})
    return {"created": created, "skipped": skipped}


# --------------------------------------------------------------------------- frontend & redirects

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


PASS_COOKIE_HOURS = 12


def page_buttons(conn: sqlite3.Connection, content: dict) -> list[tuple[str, str]]:
    """(label, href) for a link page. Buttons pointing at your own links use their short
    link (relative, so it works on any address) and count clicks there."""
    ids = [i["link_id"] for i in content.get("items", []) if i.get("link_id") is not None]
    slugs = {}
    if ids:
        marks = ",".join("?" * len(ids))
        slugs = dict(conn.execute(
            f"SELECT id, slug FROM links WHERE id IN ({marks}) AND active = 1", ids
        ).fetchall())
    out = []
    for item in content.get("items", []):
        if item.get("link_id") is not None:
            if item["link_id"] in slugs:
                out.append((item["label"], slugs[item["link_id"]]))
        elif item.get("url"):
            out.append((item["label"], item["url"]))
    return out


@app.api_route("/{slug}", methods=["GET", "POST"], include_in_schema=False)
async def follow(slug: str, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    static_file = config.STATIC_DIR / slug  # favicon.svg, robots.txt, ...
    if "." in slug and static_file.is_file() and request.method == "GET":
        return FileResponse(static_file)

    row = conn.execute(f"{LINK_SELECT} WHERE links.slug = ?", (slug,)).fetchone()
    if not row or not row["active"]:
        return pages.not_found()
    link_type = row["type"]
    if link_type in STATIC_ONLY:
        return pages.wifi_info()  # never reveal the network password at a web address
    if row["expires_at"] and row["expires_at"] <= now_iso():
        return pages.expired()
    file_path = config.FILE_DIR / row["file_id"] if row["file_id"] and row["file_mime"] else None
    if link_type == "file" and not (file_path and file_path.is_file()):
        return pages.not_found()

    if row["password_hash"]:
        cookie_name = f"dqr_pass_{row['id']}"
        expected = link_pass_cookie(row["id"], row["password_hash"])
        if not hmac.compare_digest(request.cookies.get(cookie_name, ""), expected):
            if request.method != "POST":
                return pages.password_form()
            form = await request.form()
            given = str(form.get("password", ""))[:128]
            if not await run_in_threadpool(check_link_password, given, row["password_hash"]):
                await asyncio.sleep(1)  # slow down guessing
                return pages.password_form("Wrong password, try again.")
            # Post/redirect/get: the visitor lands on the link itself with a cookie.
            resp = RedirectResponse(slug, status_code=303, headers={"Cache-Control": "no-store"})
            resp.set_cookie(cookie_name, expected, max_age=PASS_COOKIE_HOURS * 3600, httponly=True,
                            samesite="lax", secure=request.url.scheme == "https")
            return resp
    if request.method == "POST":
        return RedirectResponse(slug, status_code=303)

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

    content = json.loads(row["content"] or "{}")
    if link_type == "page":
        return pages.link_page(content, page_buttons(conn, content), row["title"] or row["slug"])
    if link_type == "vcard":
        return Response(vcard_text(content), media_type="text/vcard; charset=utf-8", headers={
            "Cache-Control": "no-store, max-age=0",
            "Content-Disposition": f'inline; filename="{pages.vcard_filename(content)}"',
            "X-Content-Type-Options": "nosniff",
        })
    if link_type in ("phone", "sms", "email"):
        return pages.action_page(link_type, content)

    # 302 (not 301) so browsers never cache it, which keeps the link editable.
    return RedirectResponse(row["target_url"], status_code=302, headers={"Cache-Control": "no-store, max-age=0"})
