"""Wire manually authenticated managers using their published schemas. Never create users."""

import json
import sys

from common import check_mount, require, safe_error
from media import KINDS, api, qb, settings

CANDIDATES = {
    "internetarchive",
    "ebookbay",
    "1337x",
    "knaben",
    "eztv",
    "yts",
    "torrentdownloads",
}


def field(obj, name, value, required=True):
    for f in obj["fields"]:
        if f["name"] == name:
            f["value"] = value
            return
    require(not required, "Unsupported schema field " + name)


def create(app, endpoint, obj):
    api(app, endpoint + "/test", body=obj)
    return api(app, endpoint, body=obj)


def indexers(selected=None):
    selected = CANDIDATES if selected is None else set(selected)
    seen = set()
    existing = {i.get("definitionName", "").lower() for i in api("prowlarr", "indexer")}
    for item in api("prowlarr", "indexer/schema"):
        key = item.get("definitionName", "").lower()
        seen.add(key)
        if key not in selected or key in existing:
            continue
        if item.get("indexerUrls"):
            field(item, "baseUrl", item["indexerUrls"][0])
        item.update(enable=True, priority=25, appProfileId=1)
        try:
            create("prowlarr", "indexer", item)
            print(key, "passed and added")
        except Exception as e:
            print(key, "skipped", safe_error(e))
    for name in sorted(selected - seen - existing):
        print(name, "unavailable in the installed Prowlarr catalogue")
    print(
        "Configured public sources:",
        [i["name"] for i in api("prowlarr", "indexer") if i.get("enable")],
    )


def downloads(verify=False):
    client = qb()
    prefs = dict(
        save_path="/data/downloads/",
        temp_path_enabled=True,
        temp_path="/data/downloads/incomplete/",
        upnp=False,
        queueing_enabled=True,
        max_active_downloads=1,
        preallocate_all=True,
    )
    client("app/setPreferences", json=json.dumps(prefs))
    categories = client("torrents/categories")
    for _, (app, _, _, folder) in KINDS.items():
        if app not in settings()["profiles"]:
            continue
        path = "/data/downloads/" + folder
        if folder not in categories:
            client("torrents/createCategory", category=folder, savePath=path)
        else:
            require(
                categories[folder]["savePath"].rstrip("/") == path,
                "Review existing category path " + folder,
            )
        existing = next(
            (
                c
                for c in api(app, "downloadclient")
                if c.get("name") == "Pi qBittorrent"
            ),
            None,
        )
        if existing is None:
            obj = next(
                c
                for c in api(app, "downloadclient/schema")
                if c["implementation"].lower() == "qbittorrent"
            )
            obj.update(
                name="Pi qBittorrent",
                enable=True,
                priority=1,
                removeCompletedDownloads=False,
            )
            for k, v in dict(host="qbittorrent", port=8080, **settings()["qb"]).items():
                field(obj, k, v)
            cat = next(
                f["name"]
                for f in obj["fields"]
                if f["name"].lower().endswith("category")
                and "import" not in f["name"].lower()
            )
            field(obj, "ebookCategory" if app == "chaptarr" else cat, folder)
            field(obj, "sequentialOrder", True)
            create(app, "downloadclient", obj)
        elif any(
            f["name"] == "sequentialOrder" and f.get("value") is not True
            for f in existing["fields"]
        ):
            field(existing, "sequentialOrder", True)
            api(app, f"downloadclient/{existing['id']}", body=existing, method="PUT")
        if verify:
            client_settings = next(c for c in api(app, "downloadclient") if c["name"] == "Pi qBittorrent")
            for k, v in settings()["qb"].items():
                field(client_settings, k, v)
            api(app, "downloadclient/test", body=client_settings)
        print(app, "download client configured")


def torznab():
    # Manual-only feeds keep subsequent RSS and upgrade jobs outside the approved request.
    for kind, (app, _, _, _) in KINDS.items():
        if app not in settings()["profiles"]:
            continue
        existing = {i["name"] for i in api(app, "indexer")}
        for source in api("prowlarr", "indexer"):
            if not source.get("enable") or source.get("protocol") != "torrent":
                continue
            name = "Pi " + source["name"]
            if name in existing:
                continue
            obj = next(
                i
                for i in api(app, "indexer/schema")
                if i["implementation"].lower() == "torznab"
            )
            obj.update(
                name=name,
                enableRss=False,
                enableAutomaticSearch=False,
                enableInteractiveSearch=True,
                priority=25,
            )
            field(obj, "baseUrl", "http://prowlarr:9696/" + str(source["id"]) + "/")
            field(obj, "apiPath", "/api", False)
            field(obj, "apiKey", settings()["keys"]["prowlarr"])
            field(
                obj,
                "categories",
                {
                    "movie": [2000],
                    "series": [5000],
                    "album": [3000],
                    "book": [7000, 7020],
                }[kind],
            )
            try:
                create(app, "indexer", obj)
                print(app, name, "tested and linked")
            except Exception as e:
                print(app, name, "skipped", safe_error(e))


if __name__ == "__main__":
    try:
        check_mount()
        {"indexers": indexers, "downloads": downloads, "feeds": torznab}[sys.argv[1]]()
    except Exception as e:
        sys.exit(safe_error(e))
