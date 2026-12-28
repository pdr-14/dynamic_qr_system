"""Small server-rendered pages visitors see: link pages, password prompts, errors.

Everything is self-contained (inline CSS, no external fonts or scripts), so a visit
never contacts a third party. Every value is HTML-escaped.
"""
import json
from html import escape

from fastapi.responses import HTMLResponse

from .content import action_url, vcard_name

BASE_CSP = "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"

THEMES = {
    "dark": {"bg": "#09090b", "card": "#18181b", "border": "#27272a", "text": "#fafafa", "muted": "#a1a1aa"},
    "light": {"bg": "#fafafa", "card": "#ffffff", "border": "#e4e4e7", "text": "#09090b", "muted": "#71717a"},
}


def _shell(title: str, body: str, theme: str = "dark", extra_css: str = "", head: str = "") -> str:
    t = THEMES.get(theme, THEMES["dark"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>{escape(title)}</title>{head}
<style>
*{{box-sizing:border-box}}
body{{margin:0;min-height:100vh;font:16px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
background:{t['bg']};color:{t['text']};-webkit-font-smoothing:antialiased}}
main{{max-width:440px;margin:0 auto;padding:48px 20px;display:grid;gap:14px;text-align:center}}
.center{{min-height:100vh;display:grid;place-items:center;align-content:center}}
h1{{font-size:1.4rem;margin:0;letter-spacing:-.01em}}
p{{margin:0;color:{t['muted']}}}
.big{{font-size:3rem;font-weight:700;letter-spacing:-.03em}}
input{{width:100%;height:46px;padding:0 14px;font:inherit;border-radius:12px;border:1px solid {t['border']};
background:{t['card']};color:{t['text']};outline:none}}
input:focus{{border-color:{t['muted']}}}
.btn{{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:50px;padding:12px 18px;
border-radius:999px;border:1px solid {t['border']};background:{t['card']};color:{t['text']};font:inherit;
font-weight:600;text-decoration:none;cursor:pointer;transition:transform .12s,opacity .12s}}
.btn:hover{{transform:translateY(-1px)}}
.btn.primary{{background:{t['text']};color:{t['bg']};border-color:{t['text']}}}
.err{{color:#f87171;font-size:.9rem}}
{extra_css}
</style></head><body>{body}</body></html>"""


def _page(html: str, status: int = 200, csp: str = BASE_CSP, robots: str = "noindex") -> HTMLResponse:
    return HTMLResponse(html, status_code=status, headers={
        "Content-Security-Policy": csp,
        "X-Robots-Tag": robots,
        "Cache-Control": "no-store, max-age=0",
        "X-Content-Type-Options": "nosniff",
    })


def not_found() -> HTMLResponse:
    body = """<main class="center"><div class="big">404</div>
<p>This link doesn't exist or has been disabled.</p></main>"""
    return _page(_shell("Link not found", body), 404)


def expired() -> HTMLResponse:
    body = """<main class="center"><div class="big">⌛</div><h1>This link has expired</h1>
<p>Ask whoever shared it for a new one.</p></main>"""
    return _page(_shell("Link expired", body), 410)


def wifi_info() -> HTMLResponse:
    body = """<main class="center"><div class="big">📶</div><h1>Scan the code to join</h1>
<p>This Wi-Fi code works when it's scanned with a phone camera.</p></main>"""
    return _page(_shell("Wi-Fi", body), 404)


def password_form(error: str = "") -> HTMLResponse:
    err = f'<p class="err" role="alert">{escape(error)}</p>' if error else ""
    body = f"""<main class="center"><div style="width:100%;display:grid;gap:14px">
<div class="big">🔒</div><h1>This link is protected</h1><p>Enter the password to continue.</p>
<form method="post" style="display:grid;gap:10px;margin-top:6px">
<input type="password" name="password" placeholder="Password" autocomplete="current-password" autofocus required>
{err}<button class="btn primary" type="submit">Continue</button></form></div></main>"""
    return _page(_shell("Password required", body), 401 if error else 200)


def action_page(link_type: str, content: dict) -> HTMLResponse:
    """Phone, SMS and email links open the right app straight away, with a button as a fallback."""
    href = action_url(link_type, content)
    if link_type == "phone":
        title, label, detail = "Call", "Call now", content["number"]
    elif link_type == "sms":
        title, label, detail = "Send a message", "Open messages", content["number"]
    else:
        title, label, detail = "Send an email", "Write email", content["to"]
    h = escape(href, quote=True)
    body = f"""<main class="center"><div style="width:100%;display:grid;gap:14px">
<h1>{escape(title)}</h1><p>{escape(detail)}</p>
<a class="btn primary" href="{h}">{escape(label)}</a></div></main>
<script>location.replace({_js_string(href)})</script>"""
    csp = BASE_CSP + "; script-src 'unsafe-inline'"
    return _page(_shell(title, body), csp=csp)


def _js_string(value: str) -> str:
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _readable_on(hex_color: str) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#09090b" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def link_page(content: dict, buttons: list[tuple[str, str]], fallback_title: str) -> HTMLResponse:
    """A link-in-bio page. ``buttons`` are (label, href) pairs, already resolved."""
    theme = content.get("theme") or "dark"
    title = content.get("title") or fallback_title
    avatar = ""
    if content.get("avatar"):
        avatar = f'<img class="avatar" src="api/uploads/{escape(content["avatar"])}" alt="">'
    bio = f'<p class="bio">{escape(content["bio"])}</p>' if content.get("bio") else ""
    items = "".join(
        f'<a class="btn" href="{escape(href, quote=True)}" rel="noopener">{escape(label)}</a>'
        for label, href in buttons
    ) or '<p>Nothing here yet.</p>'
    color = content.get("button_color") or ""
    extra = """
.avatar{width:96px;height:96px;border-radius:50%;object-fit:cover;margin:0 auto 4px;background:#fff;
box-shadow:0 0 0 1px rgba(127,127,127,.25)}
.links{display:grid;gap:12px;margin-top:14px}
.bio{white-space:pre-line}"""
    if color:
        extra += f".links .btn{{background:{color};border-color:{color};color:{_readable_on(color)}}}"
    body = f"""<main>{avatar}<h1>{escape(title)}</h1>{bio}
<nav class="links">{items}</nav></main>"""
    return _page(_shell(title, body, theme, extra), robots="all")


def vcard_filename(content: dict) -> str:
    name = "".join(ch for ch in vcard_name(content) if ch.isalnum() or ch in " -_").strip()
    return f"{name or 'contact'}.vcf"
