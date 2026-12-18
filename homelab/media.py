"""Runs as the media UID. No shell, Telegram token, Docker socket or sudo."""

import fcntl
import json
import re
import shutil
import sys
import tempfile
import time
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, build_opener

from common import (
    BASE,
    DATA,
    ETC,
    LIB,
    PORTS,
    SYSTEM_RESERVE,
    NoRedirect,
    Refuse,
    check_mount,
    db,
    file_id,
    http,
    profile,
    relative_file,
    require,
    safe_error,
    take,
    ticket,
)

KINDS = {
    "movie": ("radarr", 3, "movie", "movies"),
    "series": ("sonarr", 3, "series", "tv"),
    "album": ("lidarr", 1, "album", "music"),
    "book": ("chaptarr", 1, "book", "books"),
}


def settings():
    return json.loads((ETC / "media.json").read_text())


def api(app, path, params=None, body=None, method=None):
    version = {"radarr": 3, "sonarr": 3}.get(app, 1)
    url = f"http://127.0.0.1:{PORTS[app]}/api/v{version}/" + path
    if params:
        url += "?" + urlencode(params)
    return http(url, body, {"X-Api-Key": settings()["keys"][app]}, method)


def qb(cfg=None):
    if cfg is None:
        cfg = settings()["qb"]
    base = "http://127.0.0.1:8080"
    cookies = CookieJar()
    op = build_opener(NoRedirect(), HTTPCookieProcessor(cookies))

    def request(path, **params):
        return http(
            base + "/api/v2/" + path,
            urlencode(params).encode() if params else None,
            {"Referer": base + "/"},
            opener=op,
        )

    result = request("auth/login", **cfg)
    # qBittorrent 5.3 can return an empty body on a successful login.
    has_session = any(
        cookie.value and (cookie.name == "SID" or cookie.name.startswith("QBT_SID_"))
        for cookie in cookies
    )
    require(result in (None, "Ok.") and has_session, "qBittorrent login failed.")
    return request


def summary(x):
    fields = "id title year releaseDate authorName artistName disambiguation tmdbId tvdbId foreignAlbumId foreignBookId seasonNumber episodeNumber hasFile isExisting"
    out = {k: x[k] for k in fields.split() if k in x}
    for k in ("author", "artist"):
        if isinstance(x.get(k), dict):
            out[k] = x[k].get(k + "Name")
    return out


def track(kind, x):
    app, _, entity, folder = KINDS[kind]
    root = "/data/library/" + folder
    key = dict(
        movie="tmdbId", series="tvdbId", album="foreignAlbumId", book="foreignBookId"
    )[kind]
    require(x.get(key), "Missing canonical identifier.")
    for found in api(app, entity):
        if found.get(key) == x[key]:
            return summary(found)
    roots = api(app, "rootfolder")
    require(
        any(r["path"].rstrip("/") == root for r in roots),
        "Configure the library root " + root + " first.",
    )
    profile = settings()["profiles"][app]
    x.update(monitored=False, rootFolderPath=root, qualityProfileId=profile["quality"])
    x.pop("id", None)
    if kind == "movie":
        x["addOptions"] = {"searchForMovie": False}
    elif kind == "series":
        x.update(
            seasonFolder=True,
            monitorNewItems="none",
            addOptions={"monitor": "none", "searchForMissingEpisodes": False},
        )
        for s in x.get("seasons", []):
            s["monitored"] = False
    else:
        parent = x["author" if kind == "book" else "artist"]
        parent.update(
            rootFolderPath=root,
            qualityProfileId=profile["quality"],
            metadataProfileId=profile["metadata"],
            monitored=False,
            monitorNewItems="none",
            addOptions={"monitor": "none"},
        )
        if kind == "album":
            x.update(addOptions={"searchForNewAlbum": False})
        else:
            parent.update(
                ebookRootFolderPath=root,
                ebookQualityProfileId=profile["quality"],
                ebookMetadataProfileId=profile["metadata"],
                ebookMonitored=False,
                audiobookMonitored=False,
            )
            x.update(
                ebookMonitored=False,
                audiobookMonitored=False,
                mediaType="ebook",
                addOptions={"searchForNewBook": False, "monitorBook": False},
            )
    return summary(api(app, entity, body=x))


def reserve_space(size, rows, pending, free):
    require(type(size) is int and size > 0, "Unknown release size. Refusing download.")
    require(
        all(
            isinstance(t.get("amount_left"), int)
            and t["amount_left"] >= 0
            and t.get("total_size", 0) > 0
            for t in rows
        ),
        "Wait for all current torrents to report sizes.",
    )
    available = free - sum(t["amount_left"] for t in rows) - pending - 512 * 1024**2
    require(
        size <= available,
        f"Insufficient USB space. {max(0, available) // 1048576} MiB available after reservations.",
    )
    require(shutil.disk_usage("/").free >= 1024**3, "System card below 1 GiB reserve.")


def release(kind, r):
    return dict(
        kind=kind,
        guid=r["guid"],
        indexerId=r["indexerId"],
        size=r.get("size"),
        title=r["title"],
        quality=r.get("quality", {}).get("quality", {}).get("name", ""),
        languages=[i.get("name") for i in r.get("languages", [])],
        seeders=r.get("seeders"),
        leechers=r.get("leechers"),
        reasons=r.get("rejections", []),
        fullSeason=r.get("fullSeason", False),
    )


def swarm_rank(release):
    """Prefer more reported seeders, then fewer reported leechers."""
    seeders = release["seeders"]
    leechers = release["leechers"]
    return (
        -seeders if type(seeders) is int and seeders > 0 else 0,
        seeders == 0,
        leechers if type(leechers) is int and leechers >= 0 else float("inf"),
    )


def public(r):
    return {k: v for k, v in r.items() if k not in ("guid", "indexerId")}


def grab(con, r, approved=False):
    kind = r["kind"]
    app = KINDS[kind][0]
    require(
        not r["reasons"],
        "Manager rejected this release. Check its reasons and choose another.",
    )
    if kind in ("movie", "series"):
        material = r["quality"].lower()
        policy = profile()
        primary, fallback = policy["quality"], policy["fallback"]
        allowed = [str(q) for q in (primary, fallback) if q is not None]
        require(any(q in material for q in allowed), "Release quality conflicts with your media profile.")
        if not approved and (str(primary) not in material or r["fullSeason"]):
            return {"approval": {"action": "grab", "release": r}, "summary": public(r)}
    now = time.time()
    rows = qb()("torrents/info")
    con.execute(
        "CREATE TABLE IF NOT EXISTS grabs(guid TEXT PRIMARY KEY,size INTEGER,created REAL,title TEXT)"
    )
    pending = 0
    for row in con.execute("SELECT * FROM grabs"):
        if row["guid"] == r["guid"] and now - row["created"] < 86400:
            raise Refuse(
                "Already submitted or pending. Check the queue before retrying."
            )
        if now - row["created"] < 600:
            pending += row["size"]
    free = shutil.disk_usage(DATA).free
    if (ETC / "media.fsroot").exists() and DATA.stat().st_dev == Path("/").stat().st_dev:
        free -= SYSTEM_RESERVE
    reserve_space(r["size"], rows, pending, free)
    with con:
        con.execute(
            "INSERT OR REPLACE INTO grabs VALUES(?,?,?,?)",
            (r["guid"], r["size"], now, r["title"]),
        )
    # Never retry a write after a timeout. The manager may already have accepted it.
    api(app, "release", body={"guid": r["guid"], "indexerId": r["indexerId"]})
    return {"submitted": public(r), "status": "Check queue for progress."}


def cleanup_plan(relative, rows):
    p = relative_file(LIB, relative)
    identity = file_id(p)
    plan = dict(
        action="cleanup",
        path=relative,
        identity=identity,
        bytes_if_unlinked=p.stat().st_size if identity[-1] == 1 else 0,
    )
    if identity[-1] > 1:
        matches = []
        for row in rows:
            content = row.get("content_path", "")
            if not content.startswith("/data/downloads/"):
                continue
            q = DATA / content.removeprefix("/data/")
            if q.is_dir() and q.resolve() == q:
                require(
                    not any(f.is_file() and f.samefile(p) for f in q.rglob("*")),
                    "Shared or multi-file torrent. Review individual files manually.",
                )
            if q.is_file() and q.resolve() == q and q.samefile(p):
                matches.append((row["hash"], str(q.relative_to(DATA))))
        require(
            len(matches) == 1 and identity[-1] == 2,
            "Unidentified shared links. Review manually.",
        )
        plan.update(
            torrent=matches[0][0], copy=matches[0][1], bytes_if_unlinked=identity[2]
        )
    return plan


def monitoring(relative):
    """Identify exactly the records affected. Refuse ambiguous matches."""
    folder = Path(relative).parts[0]
    kind = next((k for k, v in KINDS.items() if v[3] == folder), None)
    require(kind, "Unknown library.")
    app, _, entity, _ = KINDS[kind]
    path = "/data/library/" + relative
    if kind == "movie":
        rows = [
            x
            for x in api(app, "movie")
            if (x.get("movieFile") or {}).get("path") == path
        ]
    elif kind == "series":
        entity = "episode"
        rows = []
        for series in api(app, "series"):
            if not path.startswith(series["path"].rstrip("/") + "/"):
                continue
            ids = [
                x["id"]
                for x in api(app, "episodefile", {"seriesId": series["id"]})
                if x.get("path") == path
            ]
            rows.extend(
                x
                for x in api(app, "episode", {"seriesId": series["id"]})
                if x.get("episodeFileId") in ids
            )
    elif kind == "book":
        rows = []
        for author in api(app, "author"):
            matches = api(
                app, "bookfile", {"authorId": author["id"], "mediaType": "ebook"}
            )
            rows.extend(
                api(app, "book/" + str(x["bookId"]))
                for x in matches
                if x.get("path") == path
            )
    else:
        rows = []
        for artist in api(app, "artist"):
            if not path.startswith(artist["path"].rstrip("/") + "/"):
                continue
            matches = api(app, "trackfile", {"artistId": artist["id"]})
            rows.extend(
                api(app, "album/" + str(x["albumId"]))
                for x in matches
                if x.get("path") == path
            )
    require(rows, "No matching manager record. Review this file manually.")
    return [
        dict(
            app=app,
            entity=entity,
            id=x["id"],
            title=x.get("title"),
            monitored=bool(x.get("ebookMonitored" if kind == "book" else "monitored")),
        )
        for x in rows
    ]


def preview(relative, client):
    plan = cleanup_plan(relative, client("torrents/info"))
    plan["unmonitor"] = monitoring(relative)
    return plan


def library_preview(relative, client):
    """Offer torrent removal only for one exact media link plus optional artwork."""
    p = relative_file(LIB, relative)
    identity = file_id(p)
    size, links = identity[2], identity[-1]
    plan = dict(path=relative, identity=identity, unmonitor=monitoring(relative),
                bytes_if_unlinked=size if links == 1 else 0)
    if links != 2:
        return plan
    matches = []
    for row in client("torrents/info"):
        content = row.get("content_path", "")
        if not content.startswith("/data/downloads/"):
            continue
        target = DATA / content.removeprefix("/data/")
        if target.resolve() != target:
            continue
        files = target.rglob("*") if target.is_dir() else [target]
        linked = []
        safe = True
        for item in files:
            if item.is_symlink():
                safe = False
            elif item.is_file():
                if item.samefile(p):
                    linked.append(item)
                elif item.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                    safe = False
        if linked:
            if not safe or len(linked) != 1:
                return plan
            matches.append((row, linked[0]))
    if len(matches) == 1:
        row, copy = matches[0]
        require(re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", row["hash"]), "Invalid torrent.")
        plan.update(torrent=row["hash"], added_on=row["added_on"],
                    copy=str(copy.relative_to(DATA)), bytes_if_unlinked=size)
    return plan


def unmonitor(records):
    for row in records:
        if not row["monitored"]:
            continue
        app = row["app"]
        endpoint = row["entity"] + "/" + str(row["id"])
        item = api(app, endpoint)
        field = "ebookMonitored" if row["entity"] == "book" else "monitored"
        item[field] = False
        api(app, endpoint, body=item, method="PUT")
        require(
            api(app, endpoint).get(field) is False,
            "Could not verify monitoring change. Files retained.",
        )


def clean(plan, mode=None):
    client = qb()
    inspect = library_preview if mode else preview
    require(
        inspect(plan["path"], client) == plan,
        "Files or torrent changed. Request a new preview.",
    )
    # The installation uses manual-only searches. Refuse cleanup if RSS was enabled later.
    folder = Path(plan["path"]).parts[0]
    app = next((v[0] for v in KINDS.values() if v[3] == folder), None)
    require(
        app
        and not any(
            i.get("enableRss") or i.get("enableAutomaticSearch")
            for i in api(app, "indexer")
        ),
        "Disable RSS and automatic searches and unmonitor the item before cleanup.",
    )
    p = relative_file(LIB, plan["path"])
    unmonitor(plan["unmonitor"])
    before = shutil.disk_usage(DATA).free
    require(file_id(p) == plan["identity"], "File changed during cleanup.")
    if "torrent" in plan and mode != "library":
        q = relative_file(DATA, plan["copy"])
        require(q.samefile(p), "Download changed during cleanup.")
        client("torrents/delete", hashes=plan["torrent"], deleteFiles="false")
        for _ in range(10):
            if not any(t["hash"] == plan["torrent"] for t in client("torrents/info")):
                break
            time.sleep(0.2)
        else:
            raise Refuse("Torrent removal pending. No files removed. Inspect before retrying.")
        require(
            q.samefile(p) and file_id(p) == plan["identity"],
            "File changed during cleanup.",
        )
        q.unlink()
        require(file_id(p) == plan["identity"][:-1] + [1], "Library file changed.")
    p.unlink()
    remove_empty_movie_folder(p.parent)
    return dict(
        removed=plan["path"],
        free_space_change=shutil.disk_usage(DATA).free - before,
        refresh=refresh_jellyfin(folder == 'movies'),
    )


def remove_empty_movie_folder(folder):
    # Only a direct title directory, never the library root or a nested tree.
    if folder.parent == LIB / "movies":
        try:
            folder.rmdir()
        except OSError:
            # Sidecars, other editions or a concurrent import must survive.
            pass


def scan_empty_movies(base, headers, movies):
    # Jellyfin skips empty roots. Keep a non-media file until the scan completes.
    def last_scan():
        tasks = http(base + "/ScheduledTasks", headers=headers, timeout=4)
        task = next(t for t in tasks if t["Key"] == "RefreshLibrary")
        return task.get("LastExecutionResult") or {}

    previous = last_scan().get("EndTimeUtc")
    with tempfile.NamedTemporaryFile(dir=movies, prefix="scan-", suffix=".txt"):
        http(base + "/Library/Refresh", b"", headers, timeout=15)
        for _ in range(12):
            time.sleep(1)
            current = last_scan()
            if current.get("EndTimeUtc") != previous:
                if current.get("Status") == "Completed":
                    return "Jellyfin refresh completed"
                return "Jellyfin scan failed. Check the library manually."
    return "Jellyfin refresh requested. Check the empty library manually."


def refresh_jellyfin(movie_removed=False):
    """Request a scan without turning a completed deletion into a retry."""
    try:
        cfg = settings()
        token = cfg.get("jellyfin_key", "").strip()
        if not token:
            return "Jellyfin refresh skipped. Configure a refresh API key."
        base = "http://" + cfg["jellyfin_host"] + ":8096"
        headers = {"Authorization": f'MediaBrowser Token="{token}"'}
        movies = LIB / "movies"
        if movie_removed and movies.resolve() == movies and not any(movies.iterdir()):
            try:
                return scan_empty_movies(base, headers, movies)
            except (OSError, StopIteration, ValueError):
                # A normal refresh can still work without task access or write access.
                pass
        http(base + "/Library/Refresh", b"", headers, timeout=15)
        return "Jellyfin refresh requested"
    except HTTPError as exc:
        exc.close()
        return f"Jellyfin refresh failed (HTTP {exc.code}). Check access and scan manually."
    except Exception:
        return "Jellyfin refresh unavailable. Check settings and scan manually."


def change_download(client, action, identity):
    require(action in ("stop", "start", "remove", "delete"), "Unknown download action.")
    digest, added, name, path = identity
    require(re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", digest), "Invalid torrent.")
    rows = client("torrents/info", hashes=digest)
    require(len(rows) == 1 and torrent_identity(rows[0]) == identity,
            "Download changed. Refresh /queue.")
    if action in ("remove", "delete"):
        if action == "delete":
            root = DATA / "downloads"
            target = DATA / Path(path).relative_to("/data")
            require(root.resolve() == root and target.resolve() == target
                    and root in target.parents and target.exists(),
                    "Cannot verify download path. Files retained.")
            for other in client("torrents/info"):
                if other["hash"] == digest:
                    continue
                peer = (DATA / Path(other["content_path"]).relative_to("/data")).resolve()
                require(peer != target and peer not in target.parents and target not in peer.parents,
                        "Shared download path. Files retained.")
        client("torrents/delete", hashes=digest, deleteFiles="true" if action == "delete" else "false")
    else:
        if action == "start" and (ETC / "media.fsroot").exists():
            require(shutil.disk_usage(DATA).free > 4 * 1024**3, "Free disk space before resuming.")
        client("torrents/" + action, hashes=digest)
    return {"requested": action}


def torrent_identity(row):
    return [row[k] for k in ("hash", "added_on", "name", "content_path")]


def execute(name, a):
    check_mount()
    con = db(BASE / "worker/media.sqlite")
    if name == "library_preview":
        return library_preview(a["path"], qb())
    if name == "library_delete":
        require(a["mode"] in ("library", "both"), "Unknown deletion mode.")
        require(a["mode"] != "both" or "torrent" in a["plan"], "No matching torrent.")
        return clean(a["plan"], a["mode"])
    if name == "approved":
        if a["action"] == "cleanup":
            return clean(a)
        require(a["action"] == "grab", "Invalid action.")
        return grab(con, a["release"], True)
    if name == "catalogue":
        from urllib.request import urlopen
        from xml.etree import ElementTree as ET

        url = "https://www.gutenberg.org/ebooks/search.opds/?" + urlencode(
            {"query": a["term"]}
        )
        with urlopen(url, timeout=20) as response:
            feed = ET.fromstring(response.read(2000000))
        return [
            dict(title=e.findtext("{*}title"), catalogue=e.findtext("{*}id"))
            for e in feed.findall("{*}entry")[:20]
        ]
    if name == "download_action":
        return change_download(qb(), a["action"], a["identity"])
    if name in ("queue", "telegram_queue"):
        return [
            dict(
                {
                    k: t.get(k)
                    for k in (
                        "name",
                        "progress",
                        "eta",
                        "dlspeed",
                        "state",
                        "amount_left",
                    )
                },
                **({"identity": torrent_identity(t)} if name == "telegram_queue" else {}),
                connected_seeders=t.get("num_seeds"),
                connected_leechers=t.get("num_leechs"),
                reported_seeders=t.get("num_complete"),
                reported_leechers=t.get("num_incomplete"),
            )
            for t in qb()("torrents/info")
        ]
    if name == "files":
        return [
            str(p.relative_to(LIB))
            for p in LIB.rglob("*")
            if p.is_file()
            and not p.is_symlink()
            and p.suffix.lower()
            in (
                ".epub",
                ".pdf",
                ".mp4",
                ".mkv",
                ".avi",
                ".m4v",
                ".flac",
                ".mp3",
                ".m4a",
                ".ogg",
                ".opus",
                ".wav",
                ".webm",
            )
            and a.get("term", "").casefold() in str(p).casefold()
        ][:100]
    if name == "cleanup":
        plan = preview(a["path"], qb())
        return dict(approval=plan, summary=plan)
    if name == "episodes":
        return [
            summary(x)
            for x in api("sonarr", "episode", {"seriesId": int(a["series_id"])})
        ]
    if name == "track":
        kind, x = take(con, a["selection"], "lookup")
        return track(kind, x)
    if name == "grab":
        return grab(con, take(con, a["selection"], "release"))
    kind = a["kind"]
    require(kind in KINDS, "Choose movie, series, album or book.")
    app, _, entity, _ = KINDS[kind]
    params = {"mediaType": "ebook"} if kind == "book" else {}
    if name == "lookup":
        rows = api(app, entity + "/lookup", dict(params, term=a["term"]))
        return [
            dict(summary(x), selection=ticket(con, "lookup", [kind, x]))
            for x in rows[:12]
        ]
    if name == "library":
        return [
            summary(x)
            for x in api(app, entity, params)
            if a.get("term", "").casefold() in str(summary(x)).casefold()
        ][:80]
    require(name == "releases", "Unsupported operation.")
    params[("episode" if kind == "series" else entity) + "Id"] = int(a["item_id"])
    rows = api(app, "release", params)
    releases = [
        release(kind, row)
        for row in rows
        if row.get("protocol") in ("torrent", 2) and row.get("guid")
    ]
    releases.sort(key=swarm_rank)
    return [
        dict(public(r), selection=ticket(con, "release", r, ttl=900))
        for r in releases[:60]
    ]


if __name__ == "__main__":
    try:
        with (BASE / "worker/lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = execute(*json.load(sys.stdin))
    except Exception as e:
        result = {"error": safe_error(e)}
    print(json.dumps(result))
