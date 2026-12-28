"""Backups: one zip with the database, QR logos and uploaded files.

The database is copied with SQLite's online backup API, so a backup is consistent
even while the app is serving requests. Restoring copies the backup's database
over the live one the same way, then puts the logos and files in place.
Generated secrets (.secret_key, .admin_password) are never included.
"""
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import config, db

LOGO_RE = re.compile(r"^[a-f0-9]{32}\.png$")
FILE_RE = re.compile(r"^[a-f0-9]{32}$")
MAX_RESTORE_BYTES = 4 * 1024 * 1024 * 1024  # uncompressed, guards against zip bombs


def temp_path(suffix: str) -> Path:
    fd, name = tempfile.mkstemp(dir=config.DATA_DIR, prefix=".tmp-", suffix=suffix)
    os.close(fd)
    return Path(name)


def _snapshot_db(dest: Path) -> None:
    src = db.connect()
    out = sqlite3.connect(dest)
    try:
        src.backup(out)
    finally:
        out.close()
        src.close()


def make_backup(dest: Path) -> None:
    snapshot = temp_path(".db")
    try:
        _snapshot_db(snapshot)
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("backup.json", json.dumps({
                "app": "dynamic-qr",
                "format": 1,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }))
            zf.write(snapshot, "app.db")
            for p in sorted(config.UPLOAD_DIR.iterdir()):
                if p.is_file() and LOGO_RE.match(p.name):
                    zf.write(p, f"uploads/{p.name}", compress_type=zipfile.ZIP_STORED)
            for p in sorted(config.FILE_DIR.iterdir()):
                if p.is_file() and FILE_RE.match(p.name):
                    zf.write(p, f"files/{p.name}", compress_type=zipfile.ZIP_STORED)
    finally:
        snapshot.unlink(missing_ok=True)


def _check_db(path: Path) -> int:
    """Number of links in a backup's database; raises ValueError if it isn't ours or is damaged."""
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("The backup's database is damaged")
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if "links" not in tables:
                raise ValueError("This zip isn't a Dynamic QR backup")
            return conn.execute("SELECT COUNT(*) FROM links").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise ValueError("The backup's database can't be read") from exc


def restore_backup(zip_path: Path) -> dict:
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise ValueError("That file isn't a zip backup") from exc
    with zf:
        infos = zf.infolist()
        if "app.db" not in {i.filename for i in infos}:
            raise ValueError("This zip isn't a Dynamic QR backup (app.db is missing)")
        if sum(i.file_size for i in infos) > MAX_RESTORE_BYTES:
            raise ValueError("The backup is too large")

        staged = temp_path(".db")
        try:
            with zf.open("app.db") as src, open(staged, "wb") as out:
                shutil.copyfileobj(src, out)
            links = _check_db(staged)
            src_conn = sqlite3.connect(staged)
            live = db.connect()
            try:
                src_conn.backup(live)
            finally:
                live.close()
                src_conn.close()
        finally:
            staged.unlink(missing_ok=True)
        db.init()  # bring an older backup up to the current schema

        logos, files = set(), set()
        for info in infos:
            folder, _, name = info.filename.partition("/")
            if folder == "uploads" and LOGO_RE.match(name):
                target = config.UPLOAD_DIR / name
                logos.add(name)
            elif folder == "files" and FILE_RE.match(name):
                target = config.FILE_DIR / name
                files.add(name)
            else:
                continue  # anything else is ignored; paths are never taken from the zip
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)

    # Drop what the restored state doesn't know about.
    conn = db.connect()
    try:
        known = {r[0] for r in conn.execute("SELECT id FROM files")}
    finally:
        conn.close()
    for p in config.FILE_DIR.iterdir():
        if FILE_RE.match(p.name) and p.name not in known:
            p.unlink(missing_ok=True)
    for p in config.UPLOAD_DIR.iterdir():
        if LOGO_RE.match(p.name) and p.name not in logos:
            p.unlink(missing_ok=True)
    return {"links": links, "files": len(files & known), "logos": len(logos)}
