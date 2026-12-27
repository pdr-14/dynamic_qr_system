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


def require_auth(authorization: str | None = Header(default=None)) -> None:
    if (
        not authorization
        or not authorization.startswith("Bearer ")
        or not verify_token(authorization[7:])
    ):
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
