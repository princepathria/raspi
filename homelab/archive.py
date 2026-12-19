"""Add distinct removable libraries, leaving primary Jellyfin libraries alone."""
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from common import http, require, safe_error
from media import settings

BASE = "http://127.0.0.1:8096"
FOLDERS = BASE + "/Library/VirtualFolders"
TYPES = {"movies": ("Movies", "movies"), "tv": ("TV", "tvshows"),
         "music": ("Music", "music"), "books": ("Books", "books")}


def missing(folders):
    result = []
    for folder, (title, kind) in TYPES.items():
        name, path = "USB " + title, "/archive/" + folder
        matches = [f for f in folders if path in f["Locations"] or f["Name"] == name]
        if matches:
            require(len(matches) == 1 and matches[0]["Locations"] == [path]
                    and matches[0]["CollectionType"] == kind,
                    "Conflicting Jellyfin library for " + name)
        else:
            result.append((name, path, kind))
    return result


def run(action):
    cfg = settings()
    require(cfg.get("jellyfin_host") == "127.0.0.1" and cfg.get("jellyfin_key"),
            "Run jellyfin_key.py before installing the archive.")
    headers = {"Authorization": 'MediaBrowser Token="' + cfg["jellyfin_key"] + '"'}
    for attempt in range(60):
        try:
            folders = http(FOLDERS, headers=headers, timeout=3)
            break
        except (OSError, URLError) as exc:
            if action in ("check", "refresh") or attempt == 59 or (
                    isinstance(exc, HTTPError) and exc.code < 500):
                raise
            time.sleep(2)
    if action == "check":
        require(not any(s.get("NowPlayingItem") for s in http(BASE + "/Sessions", headers=headers)),
                "Stop Jellyfin playback before installation.")
        missing(folders)
        return
    if action == "configure":
        for name, path, kind in missing(folders):
            query = urlencode(dict(name=name, collectionType=kind, refreshLibrary="false"))
            http(FOLDERS + "?" + query, {"LibraryOptions": {
                "PathInfos": [{"Path": path}], "EnableRealtimeMonitor": False}}, headers)
        require(not missing(http(FOLDERS, headers=headers)), "Archive libraries incomplete.")
        return
    http(BASE + "/Library/Refresh", b"", headers, timeout=10)


if __name__ == "__main__":
    try:
        require(sys.argv[1:] in (["check"], ["configure"], ["scan"], ["refresh"]), "Unknown action.")
        run(sys.argv[1])
    except Exception as exc:
        print(safe_error(exc), file=sys.stderr)
        # Shutdown or physical removal must not depend on a running API.
        sys.exit(0 if sys.argv[1:] == ["refresh"] else 1)
