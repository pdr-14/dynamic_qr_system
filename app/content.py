"""What a link opens besides a website or a file.

Each type has a small payload stored as JSON in ``links.content``:

* page:  a link-in-bio page (title, bio, avatar and a list of buttons)
* vcard: a contact card visitors can save to their phone
* wifi:  network name and password (only works encoded in the QR code itself)
* phone, sms, email: open the dialer, the messages app or the mail app
"""
import re
from typing import Literal, Optional
from urllib.parse import quote, urlparse

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

LinkType = Literal["url", "file", "page", "vcard", "wifi", "phone", "sms", "email"]
CONTENT_TYPES = {"page", "vcard", "wifi", "phone", "sms", "email"}
SHORT_ONLY = {"file", "page"}  # only reachable through the short link
STATIC_ONLY = {"wifi"}  # phones join a network from the code itself; a web link can't do that

PHONE_RE = re.compile(r"^\+?[0-9 ().-]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")


def _phone(value: str, required: bool = True) -> str:
    value = " ".join(value.split())
    if not value and not required:
        return ""
    if not PHONE_RE.match(value) or len(re.sub(r"\D", "", value)) < 3:
        raise ValueError("Enter a valid phone number, for example +1 555 123 4567")
    return value


def _email(value: str, required: bool = True) -> str:
    value = value.strip()
    if not value and not required:
        return ""
    if not EMAIL_RE.match(value) or len(value) > 254:
        raise ValueError("Enter a valid email address")
    return value


def dial(number: str) -> str:
    """Digits and a leading + only, as tel: and SMSTO: expect."""
    return re.sub(r"[^0-9+]", "", number)


class PhoneContent(BaseModel):
    number: str = Field(max_length=40)

    @field_validator("number")
    @classmethod
    def _n(cls, v: str) -> str:
        return _phone(v)


class SmsContent(BaseModel):
    number: str = Field(max_length=40)
    message: str = Field("", max_length=500)

    @field_validator("number")
    @classmethod
    def _n(cls, v: str) -> str:
        return _phone(v)


class EmailContent(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field("", max_length=200)
    body: str = Field("", max_length=1000)

    @field_validator("to")
    @classmethod
    def _to(cls, v: str) -> str:
        return _email(v)


class WifiContent(BaseModel):
    ssid: str = Field(max_length=32)
    password: str = Field("", max_length=63)
    security: Literal["WPA", "WEP", "nopass"] = "WPA"
    hidden: bool = False

    @model_validator(mode="after")
    def _check(self):
        if not self.ssid.strip():
            raise ValueError("Enter the network name")
        if self.security == "nopass":
            self.password = ""
        elif not self.password:
            raise ValueError("Enter the Wi-Fi password, or choose 'No password'")
        return self


class VCardContent(BaseModel):
    first_name: str = Field("", max_length=60)
    last_name: str = Field("", max_length=60)
    org: str = Field("", max_length=100)
    job_title: str = Field("", max_length=100)
    phone: str = Field("", max_length=40)
    email: str = Field("", max_length=254)
    website: str = Field("", max_length=300)
    address: str = Field("", max_length=300)
    note: str = Field("", max_length=500)

    @field_validator("phone")
    @classmethod
    def _p(cls, v: str) -> str:
        return _phone(v, required=False)

    @field_validator("email")
    @classmethod
    def _e(cls, v: str) -> str:
        return _email(v, required=False)

    @field_validator("website")
    @classmethod
    def _w(cls, v: str) -> str:
        v = v.strip()
        if v and not re.match(r"^https?://", v, re.I):
            v = f"https://{v}"
        if v and not urlparse(v).netloc:
            raise ValueError("Enter a valid website address")
        return v

    @model_validator(mode="after")
    def _name(self):
        if not (self.first_name.strip() or self.last_name.strip() or self.org.strip()):
            raise ValueError("Enter a name or a company")
        return self


class PageItem(BaseModel):
    """A button on a link page: an outside address, or one of your own links (its clicks are counted)."""
    label: str = Field(max_length=80)
    url: str = Field("", max_length=2000)
    link_id: Optional[int] = None

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Every button needs a label")
        return v

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if not v:
            return ""
        if not re.match(r"^[a-z][a-z0-9+.-]*:", v, re.I):
            v = f"https://{v}"
        scheme = urlparse(v).scheme.lower()
        if scheme not in ("http", "https", "mailto", "tel", "sms"):
            raise ValueError("Button links must be web, mailto:, tel: or sms: addresses")
        if scheme in ("http", "https") and not urlparse(v).netloc:
            raise ValueError("Enter a valid button address")
        return v

    @model_validator(mode="after")
    def _target(self):
        if bool(self.url) == (self.link_id is not None):
            raise ValueError(f"Button '{self.label}' needs an address or one of your links")
        return self


class PageContent(BaseModel):
    title: str = Field("", max_length=80)
    bio: str = Field("", max_length=300)
    avatar: Optional[str] = None  # a logo upload id
    theme: Literal["dark", "light"] = "dark"
    button_color: str = ""  # '' = theme default
    items: list[PageItem] = Field(default_factory=list, max_length=50)

    @field_validator("avatar")
    @classmethod
    def _avatar(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return None
        if not UPLOAD_ID_RE.match(v):
            raise ValueError("Invalid avatar")
        return v

    @field_validator("button_color")
    @classmethod
    def _color(cls, v: str) -> str:
        v = v.strip()
        if v and not HEX_RE.match(v):
            raise ValueError("Button color must look like #18181b")
        return v.lower()


MODELS: dict[str, type[BaseModel]] = {
    "page": PageContent,
    "vcard": VCardContent,
    "wifi": WifiContent,
    "phone": PhoneContent,
    "sms": SmsContent,
    "email": EmailContent,
}


def validate_content(link_type: str, data) -> dict:
    """Validated payload for a content type. Raises ValueError with a readable message."""
    if not isinstance(data, dict):
        raise ValueError("Fill in the details for this type")
    try:
        return MODELS[link_type].model_validate(data).model_dump()
    except ValidationError as exc:
        err = exc.errors()[0]
        msg = str(err.get("msg", "Invalid value")).removeprefix("Value error, ")
        loc = [str(p) for p in err.get("loc", ()) if not isinstance(p, int)]
        if err.get("type") in ("missing", "string_too_long", "too_long") and loc:
            msg = f"{loc[-1].replace('_', ' ').capitalize()}: {msg.lower()}"
        raise ValueError(msg) from None


# --------------------------------------------------------------------------- encodings

def _wifi_escape(value: str) -> str:
    return re.sub(r'([\\;,:"])', r"\\\1", value)


def _vcard_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def wifi_text(c: dict) -> str:
    parts = [f"T:{c['security']}", f"S:{_wifi_escape(c['ssid'])}"]
    if c["security"] != "nopass":
        parts.append(f"P:{_wifi_escape(c['password'])}")
    if c.get("hidden"):
        parts.append("H:true")
    return "WIFI:" + ";".join(parts) + ";;"


def vcard_name(c: dict) -> str:
    return " ".join(p for p in (c.get("first_name", ""), c.get("last_name", "")) if p).strip() or c.get("org", "")


def vcard_text(c: dict) -> str:
    e = _vcard_escape
    lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        f"N:{e(c['last_name'])};{e(c['first_name'])};;;",
        f"FN:{e(vcard_name(c))}",
    ]
    if c["org"]:
        lines.append(f"ORG:{e(c['org'])}")
    if c["job_title"]:
        lines.append(f"TITLE:{e(c['job_title'])}")
    if c["phone"]:
        lines.append(f"TEL;TYPE=CELL:{dial(c['phone'])}")
    if c["email"]:
        lines.append(f"EMAIL:{c['email']}")
    if c["website"]:
        lines.append(f"URL:{c['website']}")
    if c["address"]:
        lines.append(f"ADR;TYPE=WORK:;;{e(c['address'])};;;;")
    if c["note"]:
        lines.append(f"NOTE:{e(c['note'])}")
    lines.append("END:VCARD")
    return "\r\n".join(lines) + "\r\n"


def action_url(link_type: str, c: dict) -> str:
    """The tel:, sms: or mailto: address a phone, SMS or email link opens."""
    if link_type == "phone":
        return f"tel:{dial(c['number'])}"
    if link_type == "sms":
        num = dial(c["number"])
        return f"sms:{num}?&body={quote(c['message'])}" if c["message"] else f"sms:{num}"
    query = "&".join(f"{k}={quote(c[k])}" for k in ("subject", "body") if c[k])
    return f"mailto:{c['to']}" + (f"?{query}" if query else "")


def direct_data(link_type: str, target_url: str, c: dict) -> Optional[str]:
    """What the QR code holds when it encodes the content itself instead of the short link.

    None for files and link pages, which only exist behind the short link.
    """
    try:
        if link_type == "url":
            return target_url or None
        if link_type == "wifi":
            return wifi_text(c)
        if link_type == "vcard":
            return vcard_text(c)
        if link_type == "phone":
            return f"tel:{dial(c['number'])}"
        if link_type == "sms":
            return f"SMSTO:{dial(c['number'])}:{c['message']}"
        if link_type == "email":
            return action_url("email", c)
    except (KeyError, TypeError):
        return None
    return None
