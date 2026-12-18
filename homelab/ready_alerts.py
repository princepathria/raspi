"""Owner alerts for newly indexed, stable Jellyfin movies and episodes."""

import hashlib
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode

from common import ETC, LIB, check_mount, db, http, require, safe_error
from media import settings

ROOTS = {"Movie": "movies", "Episode": "tv"}


def catalog(cfg):
    base = "http://" + cfg["jellyfin_host"] + ":8096"
    headers = {"Authorization": 'MediaBrowser Token="' + cfg["jellyfin_key"].strip() + '"'}
    rows = []
    while True:
        query = urlencode(dict(Recursive="true", IncludeItemTypes="Movie,Episode",
                               Fields="Path,MediaStreams", StartIndex=len(rows), Limit=100,
                               SortBy="SortName"))
        page = http(base + "/Items?" + query, headers=headers, timeout=12)
        rows.extend(page["Items"])
        if len(rows) >= page["TotalRecordCount"]:
            return rows
        require(page["Items"], "Incomplete Jellyfin results.")


def identity(item):
    kind = item.get("Type")
    if kind not in ROOTS or item.get("LocationType") in ("Virtual", "Remote"):
        return None
    try:
        rel = Path(item.get("Path") or "").relative_to(Path("/library") / ROOTS[kind])
        path = LIB / ROOTS[kind] / rel
        if ".." in rel.parts or path.resolve() != path or not path.is_file():
            return None
        stat = path.stat()
    except (OSError, ValueError):
        return None
    if not stat.st_size:
        return None
    # A replacement import can reuse a Jellyfin ID. Seeding link counts can change.
    key = (item["Id"], stat.st_ino, stat.st_size, stat.st_mtime_ns)
    return hashlib.sha256(repr(key).encode()).hexdigest()


def message(item):
    name = item["Name"]
    if item["Type"] == "Movie":
        year = item.get("ProductionYear")
        title = f"{name} ({year})" if year and f"({year})" not in name else name
        heading = "🎬 Movie ready in Jellyfin"
    else:
        season, number = item.get("ParentIndexNumber"), item.get("IndexNumber")
        code = f"S{season:02d}E{number:02d}" if None not in (season, number) else ""
        series = item.get("SeriesName")
        if series and code and name.casefold() == f"{series} {code}".casefold():
            name = ""
        title = " · ".join(filter(None, [series, code, name]))
        heading = "📺 Episode ready in Jellyfin"
    return heading + "\n" + " ".join(title.split())[:500]


def process(con, rows, previous, notify):
    with con:
        con.execute("CREATE TABLE IF NOT EXISTS jellyfin_alerts (fingerprint TEXT PRIMARY KEY, message_id INTEGER)")
    baseline = not con.execute("SELECT 1 FROM jellyfin_alerts WHERE fingerprint='baseline'").fetchone()
    seen = {row[0] for row in con.execute("SELECT fingerprint FROM jellyfin_alerts")}
    pending = set()
    for item in rows:
        key = identity(item)
        if not key or key in seen:
            continue
        if baseline:
            con.execute("INSERT OR IGNORE INTO jellyfin_alerts VALUES (?, NULL)", (key,))
            continue
        if not any(stream.get("Type") == "Video" for stream in item.get("MediaStreams") or []):
            continue
        if key not in previous:
            pending.add(key)
            continue
        receipt = notify(message(item))
        with con:
            con.execute("INSERT INTO jellyfin_alerts VALUES (?, ?)", (key, receipt["message_id"]))
        seen.add(key)
    if baseline:
        with con:
            con.execute("INSERT INTO jellyfin_alerts VALUES ('baseline', NULL)")
    return pending


def watch(state, notify):
    pending = set()
    while True:
        try:
            if (ETC / "media.json").is_file():
                cfg = settings()
                if cfg.get("jellyfin_key") and cfg.get("jellyfin_host"):
                    check_mount()
                    rows = catalog(cfg)
                    with closing(db(state)) as con:
                        pending = process(con, rows, pending, notify)
        except Exception as exc:
            print("Jellyfin ready alerts:", safe_error(exc), flush=True)
        time.sleep(20)
