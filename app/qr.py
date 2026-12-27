"""Custom QR renderer: module shapes, eye styles, gradients and center logo.

The symbol is described once as a list of primitive shapes in "module units",
then drawn either into Pillow masks (PNG) or into SVG <mask> elements, so both
output formats look the same.

Primitive tuples:
    ("rect",   value, x, y, w, h, radius)
    ("circle", value, cx, cy, r)
value 1 paints, value 0 clears (used to cut the hole in eye frames).
"""
import base64
import io
import math
from typing import Annotated, Literal, Optional

import segno
from PIL import Image, ImageColor, ImageDraw, ImageOps
from pydantic import BaseModel, Field

from . import config

Image.MAX_IMAGE_PIXELS = 40_000_000

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
LOGO_ID_PATTERN = r"^[a-f0-9]{32}$"
SUPERSAMPLE = 3
DOT_RADIUS = 0.45


class Fill(BaseModel):
    type: Literal["solid", "linear", "radial"] = "solid"
    color1: Color = "#0f172a"
    color2: Color = "#6366f1"
    angle: int = Field(45, ge=0, le=360)


class QRStyle(BaseModel):
    module: Literal["square", "rounded", "dots"] = "square"
    eye_frame: Literal["square", "rounded", "circle"] = "square"
    eye_ball: Literal["square", "rounded", "circle"] = "square"
    fg: Fill = Field(default_factory=Fill)
    eye: Optional[Fill] = None  # None -> same as fg
    bg: Color = "#ffffff"
    transparent: bool = False
    logo: Optional[str] = Field(default=None, pattern=LOGO_ID_PATTERN)
    logo_size: float = Field(0.22, ge=0.1, le=0.3)
    margin: int = Field(2, ge=0, le=10)
    ec: Literal["L", "M", "Q", "H"] = "M"
    # What the code contains. "short" = the short link (dynamic: editable + tracked, default).
    # "direct" = the destination URL itself (static: never touches this server when scanned).
    encode: Literal["short", "direct"] = "short"


# --------------------------------------------------------------------------- layout

def _eye_frame(kind: str, x: float, y: float) -> list:
    if kind == "circle":
        return [("circle", 1, x + 3.5, y + 3.5, 3.5), ("circle", 0, x + 3.5, y + 3.5, 2.5)]
    outer, inner = (2.0, 1.2) if kind == "rounded" else (0, 0)
    return [("rect", 1, x, y, 7, 7, outer), ("rect", 0, x + 1, y + 1, 5, 5, inner)]


def _eye_ball(kind: str, x: float, y: float) -> list:
    if kind == "circle":
        return [("circle", 1, x + 3.5, y + 3.5, 1.5)]
    return [("rect", 1, x + 2, y + 2, 3, 3, 0.9 if kind == "rounded" else 0)]


def _alignment_centers(version: int, n: int) -> list[tuple[int, int]]:
    """Centres of the 5x5 alignment patterns (ISO 18004 table, computed)."""
    if version < 2:
        return []
    count = version // 7 + 2
    step = 26 if version == 32 else (version * 4 + count * 2 + 1) // (count * 2 - 2) * 2
    pos = sorted([n - 7 - i * step for i in range(count - 1)] + [6])
    corners = {(6, 6), (6, n - 7), (n - 7, 6)}  # these overlap finder patterns
    return [(r, c) for r in pos for c in pos if (r, c) not in corners]


def _alignment_shape(kind: str, cx: float, cy: float) -> list:
    """Alignment patterns are drawn as solid shapes: scanners find them far more
    reliably than when they are broken into individual dots."""
    if kind == "dots":
        return [("circle", 1, cx, cy, 2.5), ("circle", 0, cx, cy, 1.5), ("circle", 1, cx, cy, 0.6)]
    outer, inner, ball = (1.4, 0.8, 0.5) if kind == "rounded" else (0, 0, 0)
    return [("rect", 1, cx - 2.5, cy - 2.5, 5, 5, outer),
            ("rect", 0, cx - 1.5, cy - 1.5, 3, 3, inner),
            ("rect", 1, cx - 0.5, cy - 0.5, 1, 1, ball)]


def _layout(data: str, style: QRStyle):
    ec = "H" if style.logo else style.ec
    qr = segno.make(data, error=ec.lower(), boost_error=False, micro=False)
    matrix = [bytes(row) for row in qr.matrix]
    n = len(matrix)
    m = style.margin
    total = n + 2 * m
    finders = [(0, 0), (0, n - 7), (n - 7, 0)]
    aligns = _alignment_centers(qr.version, n)

    logo_lo = logo_hi = None
    if style.logo:
        size = n * style.logo_size
        logo_lo, logo_hi = (n - size) / 2, (n + size) / 2

    def in_finder(r: int, c: int) -> bool:
        return any(fr <= r < fr + 7 and fc <= c < fc + 7 for fr, fc in finders)

    def in_logo(r: int, c: int) -> bool:
        if logo_lo is None:
            return False
        # Clear modules whose centre falls inside the logo box (+ half a module of padding).
        return logo_lo - 0.5 <= r + 0.5 <= logo_hi + 0.5 and logo_lo - 0.5 <= c + 0.5 <= logo_hi + 0.5

    def in_align(r: int, c: int) -> bool:
        return any(abs(r - ar) <= 2 and abs(c - ac) <= 2 for ar, ac in aligns)

    def dark(r: int, c: int) -> bool:
        return (0 <= r < n and 0 <= c < n and bool(matrix[r][c])
                and not in_finder(r, c) and not in_align(r, c) and not in_logo(r, c))

    modules = []
    for ar, ac in aligns:
        hidden = any(in_logo(ar + dr, ac + dc) for dr in range(-2, 3) for dc in range(-2, 3))
        if not hidden:
            modules += _alignment_shape(style.module, ac + m + 0.5, ar + m + 0.5)
    for r in range(n):
        for c in range(n):
            if not dark(r, c):
                continue
            x, y = c + m, r + m
            if style.module == "square":
                modules.append(("rect", 1, x, y, 1, 1, 0))
            elif style.module == "dots":
                modules.append(("circle", 1, x + 0.5, y + 0.5, DOT_RADIUS))
            else:  # rounded / "liquid": round modules, bridged to dark neighbours
                modules.append(("rect", 1, x, y, 1, 1, 0.5))
                if dark(r, c + 1):
                    modules.append(("rect", 1, x + 0.5, y, 1, 1, 0))
                if dark(r + 1, c):
                    modules.append(("rect", 1, x, y + 0.5, 1, 1, 0))

    eyes = []
    for fr, fc in finders:
        eyes += _eye_frame(style.eye_frame, fc + m, fr + m)
        eyes += _eye_ball(style.eye_ball, fc + m, fr + m)

    logo_box = (logo_lo + m, logo_hi - logo_lo) if logo_lo is not None else None
    return total, modules, eyes, logo_box


def _logo_path(logo_id: str):
    path = config.UPLOAD_DIR / f"{logo_id}.png"
    return path if path.exists() else None


# --------------------------------------------------------------------------- PNG

def _mask(prims: list, width: int, k: float) -> Image.Image:
    mask = Image.new("L", (width, width), 0)
    draw = ImageDraw.Draw(mask)

    def px(v: float) -> int:
        return int(round(v * k))

    for p in prims:
        fill = 255 if p[1] else 0
        if p[0] == "rect":
            _, _, x, y, w, h, r = p
            box = [px(x), px(y), px(x + w) - 1, px(y + h) - 1]
            if r > 0:
                draw.rounded_rectangle(box, radius=int(r * k), fill=fill)
            else:
                draw.rectangle(box, fill=fill)
        else:
            _, _, cx, cy, r = p
            draw.ellipse([px(cx - r), px(cy - r), px(cx + r) - 1, px(cy + r) - 1], fill=fill)
    return mask


def _fill_image(fill: Fill, width: int) -> Image.Image:
    c1 = ImageColor.getrgb(fill.color1)
    if fill.type == "solid":
        return Image.new("RGBA", (width, width), c1 + (255,))
    c2 = ImageColor.getrgb(fill.color2)
    work = 512  # build the gradient small, then upscale (it's smooth anyway)
    if fill.type == "radial":
        grad = Image.radial_gradient("L").resize((work, work), Image.BILINEAR)
    else:
        diag = math.ceil(work * math.sqrt(2))
        grad = Image.linear_gradient("L").resize((diag, diag), Image.BILINEAR)
        grad = grad.rotate(fill.angle + 90, resample=Image.BILINEAR)
        off = (diag - work) // 2
        grad = grad.crop((off, off, off + work, off + work))
    grad = grad.resize((width, width), Image.BILINEAR)
    a = Image.new("RGBA", (width, width), c1 + (255,))
    b = Image.new("RGBA", (width, width), c2 + (255,))
    return Image.composite(b, a, grad)


def render_png(data: str, style: QRStyle, size: int = 512) -> bytes:
    total, modules, eyes, logo_box = _layout(data, style)
    # Only the shape masks are supersampled (for smooth edges); colour layers are
    # built at final size. Large outputs need little or no supersampling.
    ss = max(1, min(SUPERSAMPLE, 6000 // size))
    width = size * ss
    k = width / total

    bg = (0, 0, 0, 0) if style.transparent else ImageColor.getrgb(style.bg) + (255,)
    img = Image.new("RGBA", (size, size), bg)
    for fill, prims in ((style.fg, modules), (style.eye or style.fg, eyes)):
        mask = _mask(prims, width, k)
        if ss > 1:
            mask = mask.resize((size, size), Image.BOX)
        layer = _fill_image(fill, size)
        layer.putalpha(mask)
        img = Image.alpha_composite(img, layer)

    if logo_box and (path := _logo_path(style.logo)):
        k = size / total
        start, box = logo_box
        box_px = max(1, int(box * k))
        logo = ImageOps.contain(Image.open(path).convert("RGBA"), (box_px, box_px), Image.LANCZOS)
        x = int(start * k + (box_px - logo.width) / 2)
        y = int(start * k + (box_px - logo.height) / 2)
        img.alpha_composite(logo, (x, y))

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


# --------------------------------------------------------------------------- SVG

def _n(v: float) -> str:
    return f"{round(v, 3):g}"


def _svg_paint(gid: str, fill: Fill, total: int) -> tuple[str, str]:
    if fill.type == "solid":
        return "", fill.color1
    c = total / 2
    stops = f'<stop offset="0" stop-color="{fill.color1}"/><stop offset="1" stop-color="{fill.color2}"/>'
    if fill.type == "radial":
        defs = (f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" '
                f'cx="{_n(c)}" cy="{_n(c)}" r="{_n(c)}">{stops}</radialGradient>')
    else:
        a = math.radians(fill.angle)
        h = total * math.sqrt(2) / 2
        vx, vy = math.cos(a), -math.sin(a)
        defs = (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
                f'x1="{_n(c - vx * h)}" y1="{_n(c - vy * h)}" x2="{_n(c + vx * h)}" y2="{_n(c + vy * h)}">'
                f"{stops}</linearGradient>")
    return defs, f"url(#{gid})"


def _svg_mask(mid: str, prims: list, total: int) -> str:
    out = [f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="0" y="0" width="{total}" height="{total}">',
           f'<rect width="{total}" height="{total}" fill="#000"/>']
    for p in prims:
        color = "#fff" if p[1] else "#000"
        if p[0] == "rect":
            _, value, x, y, w, h, r = p
            if value and not r:  # tiny overlap hides anti-aliasing seams between squares
                x, y, w, h = x - 0.01, y - 0.01, w + 0.02, h + 0.02
            rx = f' rx="{_n(r)}"' if r else ""
            out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}"{rx} fill="{color}"/>')
        else:
            _, _, cx, cy, r = p
            out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{color}"/>')
    out.append("</mask>")
    return "".join(out)


def render_svg(data: str, style: QRStyle, size: int = 512) -> bytes:
    total, modules, eyes, logo_box = _layout(data, style)
    fg_defs, fg_paint = _svg_paint("fg", style.fg, total)
    eye_defs, eye_paint = _svg_paint("eye", style.eye or style.fg, total)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" width="{size}" height="{size}">',
        "<defs>", fg_defs, eye_defs, _svg_mask("mods", modules, total), _svg_mask("eyes", eyes, total), "</defs>",
    ]
    if not style.transparent:
        parts.append(f'<rect width="{total}" height="{total}" fill="{style.bg}"/>')
    parts.append(f'<rect width="{total}" height="{total}" fill="{fg_paint}" mask="url(#mods)"/>')
    parts.append(f'<rect width="{total}" height="{total}" fill="{eye_paint}" mask="url(#eyes)"/>')

    if logo_box and (path := _logo_path(style.logo)):
        start, box = logo_box
        b64 = base64.b64encode(path.read_bytes()).decode()
        parts.append(f'<image href="data:image/png;base64,{b64}" x="{_n(start)}" y="{_n(start)}" '
                     f'width="{_n(box)}" height="{_n(box)}" preserveAspectRatio="xMidYMid meet"/>')
    parts.append("</svg>")
    return "".join(parts).encode()
