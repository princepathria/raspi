"""Connect a wizard-installed Jellyfin to the local media controller."""
import fcntl
import json
import os
import sys
from urllib.parse import urlencode

from common import ETC, http, require, safe_error
from ready_alerts import catalog
from setup import save

BASE = "http://127.0.0.1:8096"
APP = "Homelab media controller"


def controller_key(headers):
    endpoint = BASE + "/Auth/Keys"

    def matches():
        return [item["AccessToken"] for item in http(endpoint, headers=headers)["Items"]
                if item["AppName"] == APP and not item.get("DateRevoked")]

    keys = matches()
    if not keys:
        http(endpoint + "?" + urlencode({"app": APP}), b"", headers)
        keys = matches()
    require(len(keys) == 1 and keys[0], "Review controller keys in the Jellyfin dashboard.")
    return keys[0]


def configure():
    path = ETC / "media.json"
    original = path.read_text()
    cfg = json.loads(original)
    require(cfg.get("jellyfin_host") in (None, "127.0.0.1"), "Review existing Jellyfin host.")
    if not cfg.get("jellyfin_key"):
        account = json.loads((ETC / "app-logins.json").read_text())["jellyfin"]
        headers = {"Authorization": 'MediaBrowser Client="Homelab", Device="Pi", DeviceId="homelab-key", Version="1.0"'}
        result = http(BASE + "/Users/AuthenticateByName",
                      dict(Username=account["username"], Pw=account["password"]), headers)
        headers["Authorization"] += ', Token="' + result["AccessToken"] + '"'
        try:
            cfg["jellyfin_key"] = controller_key(headers)
        finally:
            http(BASE + "/Sessions/Logout", b"", headers)
    cfg["jellyfin_host"] = "127.0.0.1"
    catalog(cfg)
    require(path.read_text() == original, "Media configuration changed. Retry.")
    if cfg != json.loads(original):
        save(path, json.dumps(cfg, indent=2) + "\n", 11001)
    print("Jellyfin controller catalog access verified.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        require(os.geteuid() == 0, "Run as root on the Pi.")
        with open("/run/homelab-provision.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            configure()
    except Exception as exc:
        sys.exit(safe_error(exc))
