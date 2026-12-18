"""Create selected libraries and watch movie and TV import destinations."""

import os
from urllib.parse import urlencode

from common import LIB, check_mount, http, require


def prepare_watch_roots(selected):
    """Keep empty import roots visible to Jellyfin during scans and restarts."""
    check_mount()
    for folder in ("movies", "tv"):
        if folder not in selected:
            continue
        root = LIB / folder
        require(root.resolve() == root and root.is_dir(), f"Check media path {root}.")
        marker = root / "homelab-library.txt"
        try:
            with marker.open("xb") as f:
                os.fchmod(f.fileno(), 0o644)
        except FileExistsError:
            require(not marker.is_symlink() and marker.is_file(), f"Check marker {marker}.")



def ensure_libraries(base, headers, selected):
    url = base + "/Library/VirtualFolders"
    folders = http(url, headers=headers)
    types = {"movies": "movies", "tv": "tvshows", "music": "music", "books": "books"}
    titles = {"movies": "Movies", "tv": "TV", "music": "Music", "books": "Books"}
    for folder in selected:
        path = f"/library/{folder}"
        watch = folder in ("movies", "tv")
        matches = [x for x in folders if path in x["Locations"]]
        if matches:
            if not watch:
                continue
            require(len(matches) == 1 and matches[0]["CollectionType"] == types[folder],
                    f"Review overlapping or incorrectly typed Jellyfin libraries for {path}.")
            current = matches[0]
            options = current["LibraryOptions"]
            if options.get("EnableRealtimeMonitor"):
                continue
            http(url + "/LibraryOptions", {
                "Id": current["ItemId"],
                "LibraryOptions": dict(options, EnableRealtimeMonitor=True),
            }, headers)
        else:
            query = urlencode(dict(name=titles[folder], collectionType=types[folder],
                                   refreshLibrary="true"))
            options = {"PathInfos": [{"Path": path}]}
            if watch:
                options["EnableRealtimeMonitor"] = True
            http(url + "?" + query, {"LibraryOptions": options}, headers)
        folders = http(url, headers=headers)
        if watch:
            require(any(path in x["Locations"] and x["CollectionType"] == types[folder]
                        and x["LibraryOptions"].get("EnableRealtimeMonitor") for x in folders),
                    f"Jellyfin monitoring was not enabled for {path}.")
