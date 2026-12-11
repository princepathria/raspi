"""Prepare libraries and manual-search feeds without changing local user accounts."""

import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from urllib.error import HTTPError

from common import BASE, ETC, check_mount, require, safe_error
from link import indexers, torznab
from media import KINDS, api, settings
from setup import save


def keys():
    cfg = settings() if (ETC / "media.json").exists() else dict(keys={}, profiles={})
    for app in ["prowlarr", "radarr", "sonarr", "lidarr", "chaptarr"]:
        p = BASE / app / "config.xml"
        if p.exists():
            raw = subprocess.check_output(
                ["cat", str(p)], user=11001, group=11001, extra_groups=[]
            )
            key = ET.fromstring(raw).findtext("ApiKey")
            require(key, "Missing key for " + app)
            cfg["keys"][app] = key
    save(ETC / "media.json", json.dumps(cfg), 11001)


def profile(app, policy=None):
    policy = policy or {"quality": 2160, "fallback": 1080, "formats": ["EPUB", "PDF"]}
    existing = api(app, "qualityprofile")
    if app == "lidarr":
        return dict(
            quality=next(p["id"] for p in existing if p["name"] == "Any"),
            metadata=next(
                p["id"] for p in api(app, "metadataprofile") if p["name"] == "Standard"
            ),
        )
    book = app == "chaptarr"
    resolutions = tuple(q for q in (policy["quality"], policy["fallback"]) if q)
    name = ("Homelab " + "/".join(policy["formats"]) if book else
            "Homelab " + "/".join(str(q) + "p" for q in resolutions))
    match = next((p for p in existing if p["name"] == name), None)
    if not match:
        p = next(p for p in existing if p["name"] == ("E-Book" if book else "Any"))
        p.pop("id")
        p.update(name=name, upgradeAllowed=False)

        def allow(item):
            if item.get("items"):
                item["allowed"] = any([allow(i) for i in item["items"]])
            else:
                q = item["quality"]
                item["allowed"] = (
                    q["name"] in policy["formats"]
                    if book
                    else q.get("resolution") in resolutions
                )
            return item["allowed"]

        for i in p["items"]:
            allow(i)
        top = next(i for i in reversed(p["items"]) if i["allowed"])
        p["cutoff"] = top.get("id") or top["quality"]["id"]
        if app == "radarr":
            p["language"] = next(
                i for i in api(app, "language") if i["name"] == "Original"
            )
        match = api(app, "qualityprofile", body=p)
    out = dict(quality=match["id"])
    if book:
        out["metadata"] = next(
            p["id"] for p in api(app, "metadataprofile") if p["name"] == "Ebook Default"
        )
    return out


def roots(policy=None, strict=False):
    cfg = settings()
    for kind, (app, _, _, folder) in KINDS.items():
        if app not in cfg["keys"]:
            continue
        try:
            ids = cfg["profiles"].get(app) or profile(app, policy)
            cfg["profiles"][app] = ids
            save(ETC / "media.json", json.dumps(cfg), 11001)
            root = dict(path="/data/library/" + folder, name="Pi " + folder)
            if kind == "album":
                root.update(
                    defaultQualityProfileId=ids["quality"],
                    defaultMetadataProfileId=ids["metadata"],
                    defaultMonitorOption="none",
                    defaultNewItemMonitorOption="none",
                    defaultTags=[],
                )
            if kind == "book":
                root.update(
                    folderType=2,
                    ebook=dict(
                        qualityProfileId=ids["quality"],
                        metadataProfileId=ids["metadata"],
                        monitored=False,
                        monitorExistingMode="none",
                        monitorFuture=False,
                        tags=[],
                    ),
                    ebookQualityProfileId=ids["quality"],
                    ebookMetadataProfileId=ids["metadata"],
                    ebookMonitored=False,
                    ebookMonitorExistingMode="none",
                    ebookMonitorFuture=False,
                    defaultTags=[],
                )
            if not any(
                x["path"].rstrip("/") == root["path"] for x in api(app, "rootfolder")
            ):
                api(app, "rootfolder", body=root)
            print(app, ids, root["path"], "ready", flush=True)
        except HTTPError as e:
            if strict:
                raise
            try:
                print(
                    app,
                    e.code,
                    [
                        (x.get("propertyName"), x.get("errorMessage", "")[:150])
                        for x in json.load(e)
                    ],
                )
            except Exception:
                print(app, e.code)
        except Exception as e:
            if strict:
                raise
            print(app, safe_error(e))


if __name__ == "__main__":
    os.umask(0o077)
    check_mount()
    for stage in sys.argv[1:]:
        {"keys": keys, "roots": roots, "indexers": indexers, "feeds": torznab}[stage]()
