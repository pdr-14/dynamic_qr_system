"""Settings loaded from environment variables (and an optional .env file)."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env(path: Path) -> None:
    """Tiny .env loader so we don't need python-dotenv. Real env vars win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(ROOT / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data")).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"  # QR logos
FILE_DIR = DATA_DIR / "files"  # PDFs / images served by links (menus, flyers, ...)
DB_PATH = DATA_DIR / "app.db"
STATIC_DIR = ROOT / "app" / "static"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
FILE_DIR.mkdir(parents=True, exist_ok=True)

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))
BASE_URL = os.getenv("BASE_URL", "").rstrip("/")
STORE_IP = os.getenv("STORE_IP", "false").lower() in ("1", "true", "yes")
TOKEN_TTL = int(os.getenv("TOKEN_TTL_HOURS", "168")) * 3600
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "20"))


def _persisted_secret(filename: str, env_name: str, nbytes: int) -> str:
    """Use the env var if set; otherwise generate once and keep it in DATA_DIR."""
    value = os.getenv(env_name)
    if value:
        return value
    path = DATA_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    value = secrets.token_urlsafe(nbytes)
    path.write_text(value, encoding="utf-8")
    return value


ADMIN_PASSWORD_FROM_ENV = bool(os.getenv("ADMIN_PASSWORD"))
ADMIN_PASSWORD = _persisted_secret(".admin_password", "ADMIN_PASSWORD", 12)
SECRET_KEY = _persisted_secret(".secret_key", "SECRET_KEY", 32)
