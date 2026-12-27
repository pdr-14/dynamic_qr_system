"""Very small user-agent classifier (no external dependency)."""
import re

BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|facebookexternalhit|whatsapp|telegram|discord|slack|"
    r"preview|curl|wget|python-requests|httpx|go-http-client|headless|monitor",
    re.I,
)


def parse_ua(ua: str) -> dict:
    u = ua.lower()
    bot = not ua or bool(BOT_RE.search(ua))

    if "iphone" in u or "ipad" in u or "ipod" in u:
        os_name = "iOS"
    elif "android" in u:
        os_name = "Android"
    elif "windows" in u:
        os_name = "Windows"
    elif "cros" in u:
        os_name = "ChromeOS"
    elif "macintosh" in u or "mac os x" in u:
        os_name = "macOS"
    elif "linux" in u:
        os_name = "Linux"
    else:
        os_name = "Other"

    if "ipad" in u or "tablet" in u or ("android" in u and "mobile" not in u):
        device = "Tablet"
    elif "mobi" in u or "iphone" in u:
        device = "Mobile"
    else:
        device = "Desktop"

    if "edg/" in u:
        browser = "Edge"
    elif "opr/" in u or "opera" in u:
        browser = "Opera"
    elif "samsungbrowser" in u:
        browser = "Samsung"
    elif "firefox" in u or "fxios" in u:
        browser = "Firefox"
    elif "chrome" in u or "crios" in u:
        browser = "Chrome"
    elif "safari" in u:
        browser = "Safari"
    else:
        browser = "Other"

    return {"bot": bot, "os": os_name, "device": device, "browser": browser}
