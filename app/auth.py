"""Single-admin auth: stateless HMAC-signed bearer tokens.

The password comes from ADMIN_PASSWORD (or the generated DATA_DIR/.admin_password)
until it is changed in the dashboard. After that, a PBKDF2 hash stored in the
database takes over. `python main.py --reset-password` removes it again.
"""
import hashlib
import hmac
import secrets
import time

from fastapi import Header, HTTPException

from . import config, db

PASSWORD_KEY = "admin_password_hash"
PBKDF2_ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 8


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def _verify_hash(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, expected = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), expected)


def stored_password_hash() -> str | None:
    return db.get_setting(PASSWORD_KEY)


def password_changed_in_app() -> bool:
    return stored_password_hash() is not None


def _key() -> bytes:
    # Mixing in the current password (or its hash) means changing it
    # invalidates every existing token.
    secret = stored_password_hash() or config.ADMIN_PASSWORD
    return (config.SECRET_KEY + ":" + secret).encode()


def _sign(msg: str) -> str:
    return hmac.new(_key(), msg.encode(), hashlib.sha256).hexdigest()


def make_token() -> str:
    msg = f"admin:{int(time.time()) + config.TOKEN_TTL}"
    return f"{msg}:{_sign(msg)}"


def verify_token(token: str) -> bool:
    try:
        user, exp, sig = token.split(":")
    except ValueError:
        return False
    if not exp.isdigit() or int(exp) < time.time():
        return False
    return hmac.compare_digest(sig, _sign(f"{user}:{exp}"))


def check_password(password: str) -> bool:
    stored = stored_password_hash()
    if stored:
        return _verify_hash(password, stored)
    return hmac.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode())


def set_password(password: str) -> None:
    db.set_setting(PASSWORD_KEY, hash_password(password))


def reset_password() -> None:
    """Forget the dashboard-set password; ADMIN_PASSWORD applies again."""
    db.set_setting(PASSWORD_KEY, None)


# --------------------------------------------------------------------------- API keys
# Keys let other software use the API without the admin password. Only a SHA-256
# hash is stored; the key itself is shown once when it is created.

API_KEY_PREFIX = "dqr_"


def new_api_key() -> tuple[str, str, str]:
    """(key, display prefix, hash)."""
    key = API_KEY_PREFIX + secrets.token_urlsafe(30)
    return key, key[:10], hash_api_key(key)


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def check_api_key(key: str) -> bool:
    if not key.startswith(API_KEY_PREFIX) or len(key) > 100:
        return False
    conn = db.connect()
    try:
        row = conn.execute("SELECT id, last_used_at FROM api_keys WHERE key_hash = ?", (hash_api_key(key),)).fetchone()
        if not row:
            return False
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if (row["last_used_at"] or "")[:16] != now[:16]:  # at most one write a minute
            conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (now, row["id"]))
            conn.commit()
        return True
    except Exception:  # table missing on a very old database
        return False
    finally:
        conn.close()


def _credentials(authorization: str | None, x_api_key: str | None) -> str | None:
    """'session' for a dashboard login, 'key' for an API key, None otherwise."""
    token = authorization[7:].strip() if authorization and authorization.startswith("Bearer ") else ""
    if token and not token.startswith(API_KEY_PREFIX) and verify_token(token):
        return "session"
    key = (x_api_key or "").strip() or (token if token.startswith(API_KEY_PREFIX) else "")
    if key and check_api_key(key):
        return "key"
    return None


def require_auth(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> str:
    """Dashboard session or API key."""
    who = _credentials(authorization, x_api_key)
    if not who:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    return who


def require_session(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> None:
    """Dashboard session only: password, API keys, backups and restores can't be used with a key."""
    who = _credentials(authorization, x_api_key)
    if who == "key":
        raise HTTPException(403, "This action needs the admin password, not an API key")
    if who != "session":
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})


# --------------------------------------------------------------------------- link passwords

LINK_PBKDF2_ITERATIONS = 120_000  # visitors wait for this on every attempt, so lighter than the admin hash


def hash_link_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), LINK_PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${LINK_PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def check_link_password(password: str, stored: str) -> bool:
    return _verify_hash(password, stored)


def link_pass_cookie(link_id: int, password_hash: str) -> str:
    """Cookie value proving the visitor entered this link's current password."""
    return hmac.new(config.SECRET_KEY.encode(), f"link:{link_id}:{password_hash}".encode(), hashlib.sha256).hexdigest()
