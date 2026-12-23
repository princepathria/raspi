"""Publish authenticated media web interfaces on one Pi LAN interface."""

import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import HTTPError

from common import PORTS, http, require, safe_error
from media import api, qb

APPS = ("prowlarr", "radarr", "sonarr", "lidarr", "chaptarr")
UNITS = Path("/etc/systemd/system")
PROXY = "/usr/lib/systemd/systemd-socket-proxyd"


def run(*args):
    return subprocess.check_output(args, text=True, timeout=45)


def ensure_private_api(url):
    try:
        http(url, timeout=5)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        require(status in (401, 403), f"Unexpected HTTP {status} at {url}.")
        return
    require(False, f"Unauthenticated API request succeeded at {url}.")


def lock_down(address, backup):
    for app in APPS:
        host = api(app, "config/host")
        require(
            host["authenticationMethod"] in ("forms", "basic"),
            f"Set a web login for {app} first.",
        )
        hosts = [
            item.strip()
            for item in (host.get("allowedHosts") or "").split(",")
            if item.strip()
        ]
        old = {key: host[key] for key in ("authenticationRequired", "allowedHosts")}
        (backup / (app + ".json")).write_text(json.dumps(old))
        host["authenticationRequired"] = "enabled"
        if hosts and "*" not in hosts and address not in hosts:
            host["allowedHosts"] = ", ".join([*hosts, address])
        if any(host[key] != value for key, value in old.items()):
            api(app, "config/host", body=host, method="PUT")
        require(
            api(app, "config/host")["authenticationRequired"] == "enabled",
            f"{app} did not retain the authentication setting.",
        )

    client = qb()
    prefs = client("app/preferences")
    keys = ("bypass_local_auth", "bypass_auth_subnet_whitelist_enabled")
    require(
        all(key in prefs for key in keys),
        "qBittorrent did not report its authentication settings.",
    )
    (backup / "qbittorrent.json").write_text(json.dumps({k: prefs[k] for k in keys}))
    client("app/setPreferences", json=json.dumps(dict.fromkeys(keys, False)))
    require(
        all(client("app/preferences")[key] is False for key in keys),
        "qBittorrent did not disable its login bypasses.",
    )


def lan_socket(app, address, interface, port=None):
    # BindToDevice orders against the NIC. FreeBind allows DHCP to finish later.
    # Waiting for network-online here creates a cycle through sockets.target.
    return f"""[Unit]
Description=LAN access to {app}

[Socket]
ListenStream={address}:{PORTS[app] if port is None else port}
BindToDevice={interface}
FreeBind=yes

[Install]
WantedBy=sockets.target
"""


def install_units(files, backup):
    changes = {}
    for name, contents in files.items():
        path = UNITS / name
        require(not path.is_symlink(), f"Review linked unit {path}.")
        if path.exists():
            old = path.read_text()
            if old == contents:
                continue
            legacy = contents.replace(
                "\n\n[Socket]", "\nWants=network-online.target\nAfter=network-online.target\n\n[Socket]"
            )
            require(name.endswith(".socket") and old == legacy,
                    f"Review existing unit {path} before changing the listener.")
            (backup / name).write_text(old)
        changes[path] = contents
    for path, contents in changes.items():
        with tempfile.NamedTemporaryFile(mode="w", dir=UNITS, delete=False) as tmp:
            tmp.write(contents)
            os.fchmod(tmp.fileno(), 0o644)
        os.replace(tmp.name, path)


def publish(address, interface):
    require(os.geteuid() == 0, "Run as root.")
    addr = ipaddress.IPv4Address(address)
    require(
        addr.is_private and not addr.is_loopback and not addr.is_link_local,
        "Use a private LAN IPv4 address.",
    )
    require(
        re.fullmatch(r"[a-zA-Z0-9_.-]+", interface)
        and interface not in ("lo", "tailscale0"),
        "Use the physical LAN interface.",
    )
    links = json.loads(run("ip", "-j", "-4", "addr", "show", "dev", interface))
    require(
        any(entry["local"] == address for link in links for entry in link["addr_info"]),
        "The provided address is not assigned to that interface.",
    )
    require(Path(PROXY).is_file(), "The systemd socket proxy is missing.")

    os.umask(0o077)
    backup = Path(tempfile.mkdtemp(prefix="homelab-lan.", dir="/var/backups"))
    lock_down(address, backup)
    print("Previous authentication settings saved in", backup, flush=True)

    apps = (*APPS, "qbittorrent")
    names = [f"homelab-lan@{PORTS[a]}.socket" for a in apps]
    files = {
        "homelab-lan@.service": f"""[Unit]
Description=Forward homelab LAN UI to loopback port %i

[Service]
ExecStart={PROXY} --exit-idle-time=5min 127.0.0.1:%i
DynamicUser=yes
NoNewPrivileges=yes
"""
    }
    for app, name in zip(apps, names):
        files[name] = lan_socket(app, address, interface)
    install_units(files, backup)

    # Check the backend before publishing. Verify the device-bound sockets
    # afterwards from a different machine on the physical LAN.
    for app in apps:
        if app == "qbittorrent":
            endpoint = "/api/v2/app/version"
        else:
            version = 3 if app in ("radarr", "sonarr") else 1
            endpoint = f"/api/v{version}/system/status"
        ensure_private_api(f"http://127.0.0.1:{PORTS[app]}{endpoint}")

    run("systemctl", "daemon-reload")
    try:
        run("systemctl", "enable", "--now", *names)
    except Exception:
        run("systemctl", "disable", "--now", *names)
        raise
    print(
        "LAN listeners active. Test the login pages and API access from a LAN device."
    )


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 3, "Usage: publish_lan.py LAN_IPV4 INTERFACE")
        publish(*sys.argv[1:])
    except Exception as exc:
        sys.exit(safe_error(exc))
