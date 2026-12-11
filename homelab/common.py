import json
import secrets
import sqlite3
import time
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = Path("/var/lib/homelab")
ETC = Path("/etc/homelab")
MEDIA = Path("/srv/media")
DATA = MEDIA / "data"
LIB = DATA / "library"
SYSTEM_RESERVE = 2 * 1024**3
PORTS = dict(
    jellyfin=8096,
    qbittorrent=8080,
    prowlarr=9696,
    radarr=7878,
    sonarr=8989,
    lidarr=8686,
    chaptarr=8789,
)


class Refuse(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refuse(message)


def safe_error(e):
    if isinstance(e, Refuse):
        return str(e)
    return (
        type(e).__name__
        + (" " + str(e.code) if hasattr(e, "code") else "")
        + ". Check local settings and service health."
    )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def http(url, body=None, headers=None, method=None, timeout=90, opener=None):
    h = dict(headers or {})
    if isinstance(body, (dict, list)):
        h["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    req = Request(url, data=body, headers=h, method=method)
    with (opener or build_opener(NoRedirect())).open(req, timeout=timeout) as res:
        raw = res.read(16000000)
        if not raw:
            return None
        if raw.lstrip().startswith((b"[", b"{")):
            return json.loads(raw)
        return raw.decode()


def check_mount():
    import subprocess

    expected = (ETC / "media.uuid").read_text().strip()
    actual = subprocess.check_output(
        ["findmnt", "-n", "-o", "UUID", "-M", str(MEDIA)], text=True
    ).strip()
    fsroot = ETC / "media.fsroot"
    if fsroot.exists():
        actual_root = subprocess.check_output(
            ["findmnt", "-n", "-o", "FSROOT", "-M", str(MEDIA)], text=True
        ).strip()
        require(actual_root == fsroot.read_text().strip(), "Unexpected media mount root.")
    require(
        expected
        and actual == expected
        and DATA.is_dir()
        and not DATA.is_symlink()
        and MEDIA.stat().st_dev == DATA.stat().st_dev,
        "Expected media volume unavailable. Writes blocked.",
    )


def db(path):
    con = sqlite3.connect(path, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute(
        "CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,expires REAL,payload TEXT)"
    )
    return con


def ticket(con, kind, payload, owner="", ttl=600):
    key = secrets.token_hex(8)
    with con:
        con.execute("DELETE FROM tickets WHERE expires<=?", (time.time(),))
        con.execute(
            "INSERT INTO tickets VALUES(?,?,?,?,?)",
            (key, kind, owner, time.time() + ttl, json.dumps(payload)),
        )
    return key


def take(con, key, kind, owner="", consume=True):
    with con:
        sql = (
            "DELETE FROM tickets" if consume else "SELECT * FROM tickets"
        ) + " WHERE id=? AND kind=? AND owner=? AND expires>?"
        if consume:
            sql += " RETURNING *"
        row = con.execute(sql, (key, kind, owner, time.time())).fetchone()
    require(row, "Selection expired, already used or invalid. Look it up again.")
    return json.loads(row["payload"])


def relative_file(root, relative):
    p = root / relative
    require(
        isinstance(relative, str)
        and relative
        and not Path(relative).is_absolute()
        and ".." not in Path(relative).parts
        and p.resolve() == p
        and p.is_file()
        and p.stat().st_dev == root.stat().st_dev,
        "Expected a regular file beneath the library.",
    )
    return p


def file_id(p):
    s = p.stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_nlink]


def profile():
    path = ETC / "profile.json"
    if path.exists():
        return json.loads(path.read_text())
    # Preserve the release policy of installs created by the original runbook.
    return {"quality": 2160, "fallback": 1080, "formats": ["EPUB", "PDF"]}


def compose_settings():
    path = ETC / "compose.env"
    if not path.exists():
        return {}
    return dict(
        line.split("=", 1) for line in path.read_text().splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    )
