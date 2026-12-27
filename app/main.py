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
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field, field_validator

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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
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
    """The text a link's QR code encodes: the short link by default, or the destination."""
    if style.encode == "direct":
        return row["target_url"]
    return f"{base_url(request)}/{row['slug']}"


def new_slug(conn: sqlite3.Connection, length: int = 6) -> str:
    for attempt in range(20):
        slug = "".join(secrets.choice(SLUG_ALPHABET) for _ in range(length + attempt // 5))
        if not conn.execute("SELECT 1 FROM links WHERE slug = ?", (slug,)).fetchone():
            return slug
    raise HTTPException(500, "Could not generate a unique slug")


def link_out(row: sqlite3.Row, request: Request) -> dict:
    data = dict(row)
    data["active"] = bool(data["active"])
    data["qr_style"] = json.loads(data["qr_style"] or "{}")
    data["short_url"] = f"{base_url(request)}/{data['slug']}"
    return data


def get_link_row(conn: sqlite3.Connection, link_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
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


class LinkCreate(BaseModel):
    target_url: str
    kind: Kind = "qr"
    slug: Optional[str] = None
    title: str = Field("", max_length=200)
    qr_style: Optional[QRStyle] = None

    @field_validator("target_url")
    @classmethod
    def _url(cls, v: str) -> str:
        return validate_url(v)

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: Optional[str]) -> Optional[str]:
        return validate_slug(v) if v and v.strip() else None


class LinkUpdate(BaseModel):
    target_url: Optional[str] = None
    kind: Optional[Kind] = None
    slug: Optional[str] = None
    title: Optional[str] = Field(None, max_length=200)
    active: Optional[bool] = None
    qr_style: Optional[QRStyle] = None

    @field_validator("target_url")
    @classmethod
    def _url(cls, v: Optional[str]) -> Optional[str]:
        return validate_url(v) if v is not None else None

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: Optional[str]) -> Optional[str]:
        return validate_slug(v) if v is not None else None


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
    conn: sqlite3.Connection = Depends(db.get_db),
):
    where, params = [], []
    if kind:
        where.append("kind = ?")
        params.append(kind)
    if q:
        where.append("(slug LIKE ? OR target_url LIKE ? OR title LIKE ?)")
        params += [f"%{q}%"] * 3
    sql = "SELECT * FROM links" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC"
    return [link_out(r, request) for r in conn.execute(sql, params).fetchall()]


@app.post("/api/links", dependencies=auth_dep, status_code=201)
def create_link(body: LinkCreate, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    slug = body.slug or new_slug(conn)
    style = (body.qr_style or QRStyle()).model_dump_json()
    try:
        cur = conn.execute(
            "INSERT INTO links (slug, kind, target_url, title, qr_style) VALUES (?, ?, ?, ?, ?)",
            (slug, body.kind, body.target_url, body.title.strip(), style),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, f"Slug '{slug}' is already taken") from exc
    return link_out(get_link_row(conn, cur.lastrowid), request)


@app.get("/api/links/{link_id}", dependencies=auth_dep)
def get_link(link_id: int, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    return link_out(get_link_row(conn, link_id), request)


@app.patch("/api/links/{link_id}", dependencies=auth_dep)
def update_link(link_id: int, body: LinkUpdate, request: Request, conn: sqlite3.Connection = Depends(db.get_db)):
    get_link_row(conn, link_id)
    fields = body.model_dump(exclude_unset=True)
    updates: dict = {}
    for key, value in fields.items():
        if value is None:
            continue
        if key == "qr_style":
            updates[key] = body.qr_style.model_dump_json()
        elif key == "active":
            updates[key] = int(value)
        elif key == "title":
            updates[key] = value.strip()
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
    return link_out(get_link_row(conn, link_id), request)


@app.delete("/api/links/{link_id}", dependencies=auth_dep, status_code=204)
def delete_link(link_id: int, conn: sqlite3.Connection = Depends(db.get_db)):
    get_link_row(conn, link_id)
    conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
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

    row = conn.execute("SELECT id, target_url, active FROM links WHERE slug = ?", (slug,)).fetchone()
    if not row or not row["active"]:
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

    # 302 (not 301) so browsers never cache it, which keeps the link editable.
    return RedirectResponse(row["target_url"], status_code=302, headers={"Cache-Control": "no-store, max-age=0"})
