"""Online configuration and SQLite snapshots, individually consistent per database.

For a coordinated full restore point use backup.sh during a maintenance window.
The output is a sensitive binary tar stream. Never write it inside the checkout.
"""

import os
import sqlite3
import stat
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import quote

from common import BASE, ETC


def sqlite_copy(src, dst):
    conn = sqlite3.connect("file:" + quote(str(src)) + "?mode=ro", uri=True)
    target = sqlite3.connect(dst)
    try:
        conn.backup(target, pages=256)
        if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise RuntimeError("SQLite verification failed")
    finally:
        target.close()
        conn.close()


def include(p):
    rel = p.relative_to(BASE)
    if any(
        x.lower()
        in {
            "cache",
            "logs",
            "log",
            "transcodes",
            "metadata",
            "plugins",
            "backups",
            "__pycache__",
            ".cache",
            ".git",
            "node_modules",
            "venv",
            ".venv",
        }
        for x in rel.parts
    ):
        return False
    return (
        p.suffix.lower()
        in {
            ".xml",
            ".json",
            ".yaml",
            ".yml",
            ".conf",
            ".ini",
            ".db",
            ".sqlite",
            ".sqlite3",
            ".md",
            ".fastresume",
            ".torrent",
            ".key",
            ".pem",
        }
        or p.name in (".env", "offset")
    ) and not p.name.lower().startswith("logs.db")


def main():
    if os.geteuid() != 0 or sys.stdout.isatty():
        raise SystemExit("Run as root and redirect to a private archive.")
    os.umask(0o077)
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|gz", dereference=False) as tar:
        for path in (
            ETC,
            Path("/opt/homelab"),
            Path("/etc/fstab"),
            Path("/etc/docker/daemon.json"),
        ):
            tar.add(path, arcname=str(path).lstrip("/"))
        for p in BASE.rglob("*"):
            if (
                not include(p)
                or not stat.S_ISREG(p.lstat().st_mode)
                or p.resolve() != p
            ):
                continue
            name = str(p).lstrip("/")
            with p.open("rb") as f:
                sqlite = f.read(16) == b"SQLite format 3\0"
            if not sqlite:
                tar.add(p, arcname=name, recursive=False)
                continue
            # Open application-controlled SQLite files under their own service UID.
            uid = p.stat().st_uid
            if uid not in (0, 11001, 11002):
                raise RuntimeError("Unexpected database owner")
            with tempfile.TemporaryDirectory() as tmp:
                os.chown(tmp, uid, uid)
                dest = Path(tmp) / "snapshot"
                pid = os.fork()
                if not pid:
                    try:
                        os.setgroups([])
                        os.setgid(uid)
                        os.setuid(uid)
                        sqlite_copy(p, dest)
                    except Exception:
                        os._exit(1)
                    os._exit(0)
                if os.waitpid(pid, 0)[1] != 0 or not stat.S_ISREG(dest.lstat().st_mode):
                    raise RuntimeError("Database backup failed: " + name)
                info = tar.gettarinfo(str(p), arcname=name)
                info.size = dest.stat().st_size
                with dest.open("rb") as f:
                    tar.addfile(info, f)


if __name__ == "__main__":
    main()
