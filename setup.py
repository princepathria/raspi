#!/usr/bin/env python3
"""Run the Raspberry Pi installer from a desktop with Python and OpenSSH."""

import argparse
import io
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
APP_PORTS = (8123, 8096, 8080, 9696, 7878, 8989, 8686, 8789)
MEDIA = dict(movies="radarr", tv="sonarr", music="lidarr", books="chaptarr")
DEFAULTS = dict(
    media=list(MEDIA), tailscale=True, hermes=True, home_assistant=False, storage="system",
    access=["lan", "tailnet"], timezone="Etc/UTC", quality=1080,
    fallback=None, audio=None, subtitles=None, devices=None,
    formats=["EPUB", "PDF"], indexers=[], routes=[], exit_node=False,
)


def normalize(values):
    if not isinstance(values, dict) or set(values) - DEFAULTS.keys() - {"host", "user"}:
        raise ValueError("Unknown setup setting. See setup.example.json.")
    cfg = {**DEFAULTS, **values}
    for key in ("tailscale", "hermes", "home_assistant", "exit_node"):
        if type(cfg[key]) is not bool:
            raise ValueError(f"{key} must be true or false.")
    choices = {
        "media": MEDIA, "access": ("lan", "tailnet"), "formats": ("EPUB", "PDF"),
    }
    for key in ("media", "access", "formats", "indexers", "routes"):
        items = cfg[key]
        if not isinstance(items, list) or any(not isinstance(x, str) or not x for x in items):
            raise ValueError(f"{key} must be a list of nonempty strings.")
        if len(set(items)) != len(items) or (key in choices and set(items) - set(choices[key])):
            raise ValueError(f"Invalid or duplicate selection in {key}.")
    if not cfg["formats"] and "books" in cfg["media"]:
        raise ValueError("Choose at least one book format.")
    if cfg["storage"] not in ("system", "usb"):
        raise ValueError("Choose system or usb storage.")
    if type(cfg["quality"]) is not int or cfg["quality"] not in (720, 1080, 2160) or (
        cfg["fallback"] is not None
        and (type(cfg["fallback"]) is not int or cfg["fallback"] not in [q for q in (720, 1080) if q < cfg["quality"]])
    ):
        raise ValueError("Choose a supported video resolution and an optional lower fallback.")
    import ipaddress
    cfg["routes"] = [str(ipaddress.ip_network(x)) for x in cfg["routes"]]
    if not cfg["tailscale"]:
        if cfg["routes"] or cfg["exit_node"]:
            raise ValueError("Routes and exit-node service require Tailscale.")
        cfg["access"] = [x for x in cfg["access"] if x != "tailnet"]
    if cfg["home_assistant"] and "lan" not in cfg["access"]:
        raise ValueError("Home Assistant requires LAN access for HomeKit Bridge.")
    for key in ("audio", "subtitles", "devices"):
        value = cfg[key]
        if value is not None and (
            not isinstance(value, str) or len(value) > 160 or not value.isprintable()
        ):
            raise ValueError(f"Invalid {key} preference.")
    if not isinstance(cfg["timezone"], str) or not re.fullmatch(
        r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*", cfg["timezone"]
    ):
        raise ValueError("Enter an IANA timezone such as Etc/UTC.")
    if any(not re.fullmatch(r"[a-z0-9_-]+", x) for x in cfg["indexers"]):
        raise ValueError("Use Prowlarr definition names for indexers.")
    return cfg


def services(cfg):
    media = ["jellyfin", "qbittorrent", "prowlarr", *(MEDIA[x] for x in cfg["media"])]
    return ((["tailscale"] if cfg["tailscale"] else [])
            + (["hermes"] if cfg["hermes"] else [])
            + (["home-assistant"] if cfg["home_assistant"] else [])
            + (media if cfg["media"] else []))


def ask(label, default):
    answer = input(f"{label} [{default}]: ").strip()
    return answer or default


def yes(label, default=False):
    return ask(label, "Y/n" if default else "y/N").lower() in ("y", "yes", "y/n")


def choose_list(label, default):
    reply = ask(label + " (comma-separated, or none)", ",".join(default) or "none")
    return [] if reply == "none" else [item.strip() for item in reply.split(",")]


def interview(seed):
    cfg = normalize(seed)
    cfg["media"] = choose_list("Libraries (movies, tv, music, books)", cfg["media"])
    cfg["tailscale"] = yes("Install Tailscale?", cfg["tailscale"])
    cfg["hermes"] = yes("Install Hermes?", cfg["hermes"])
    cfg["home_assistant"] = yes("Install Home Assistant?", cfg["home_assistant"])
    if cfg["tailscale"]:
        cfg["routes"] = choose_list("Optional subnet routes in CIDR notation", cfg["routes"])
        cfg["exit_node"] = yes("Advertise the Pi as an exit node?", cfg["exit_node"])
    if cfg["media"]:
        cfg["storage"] = ask("Media storage (system or usb)", cfg["storage"])
        cfg["access"] = choose_list("App access (lan, tailnet)", [
            x for x in cfg["access"] if x != "tailnet" or cfg["tailscale"]
        ])
        cfg["timezone"] = ask("Container timezone", cfg["timezone"])
        if set(cfg["media"]) & {"movies", "tv"}:
            cfg["quality"] = int(ask("Video quality (720, 1080, 2160)", cfg["quality"]))
            fallback = ask("Lower resolution requiring approval (720, 1080, none)", cfg["fallback"] or "none")
            cfg["fallback"] = None if fallback == "none" else int(fallback)
        if "books" in cfg["media"]:
            cfg["formats"] = choose_list("Book formats (EPUB, PDF)", cfg["formats"])
        for key, label in (
            ("audio", "Preferred audio language"),
            ("subtitles", "Preferred subtitle language"),
            ("devices", "Playback devices"),
        ):
            answer = ask(label, cfg[key] or "none")
            cfg[key] = None if answer == "none" else answer
        cfg["indexers"] = choose_list("Prowlarr definition names you are authorized to use", cfg["indexers"])
    return normalize(cfg)


def ssh_command(host, user, identity=None, first=False):
    if not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:%-]*", host):
        raise ValueError("Use a Pi hostname or IP address.")
    if not isinstance(user, str) or not re.fullmatch(r"[a-z_][a-z0-9_-]*", user):
        raise ValueError("Use the Pi username configured in Imager.")
    command = [
        "ssh", "-o", "StrictHostKeyChecking=" + ("ask" if first else "yes"),
        "-o", "UpdateHostKeys=no", "-o", "ConnectTimeout=10",
        "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
        "-o", "PreferredAuthentications=publickey",
    ]
    if identity:
        command += ["-o", "IdentitiesOnly=yes", "-i", identity]
    return command, f"{user}@{host}"


def bundle(cfg, archive):
    # Only ship reviewed program files and configuration templates.
    suffices = {".py", ".sh", ".yaml", ".service", ".lock"}
    with tarfile.open(fileobj=archive, mode="w") as tar:
        for path in sorted((ROOT / "homelab").iterdir()):
            if path.is_file() and (path.suffix in suffices or path.name in ("stack", "SOUL.md")):
                tar.add(path, arcname=path.name, recursive=False)
        source = ROOT / "scripts/install-tailscale.sh"
        tar.add(source, arcname=source.name)
        payload = json.dumps({k: v for k, v in cfg.items() if k not in ("host", "user")}).encode()
        info = tarfile.TarInfo("profile.json")
        info.mode, info.size = 0o600, len(payload)
        tar.addfile(info, io.BytesIO(payload))
    archive.seek(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("install", "add-home-assistant", "status", "credentials", "tunnel"),
                        default="install")
    parser.add_argument("--config", type=Path, help="JSON preferences from setup.example.json")
    parser.add_argument("--host", help="Pi hostname or IP")
    parser.add_argument("--user", help="Pi username")
    parser.add_argument("--identity", help="private SSH key path on this computer")
    parser.add_argument("--plan", action="store_true", help="print the selected setup without connecting")
    parser.add_argument("--json", action="store_true", help="machine-readable status")
    args = parser.parse_args()
    cfg = normalize(json.loads(args.config.read_text(encoding="utf-8")) if args.config else {})
    if args.action == "install" and not args.config and not args.plan:
        cfg = interview(cfg)
    host, user = args.host or cfg.get("host"), args.user or cfg.get("user")
    adding = args.action == "add-home-assistant"
    if args.plan and adding:
        print("Add Home Assistant using the saved Pi profile. Existing services keep their settings.")
        return
    if args.plan:
        print(json.dumps({**cfg, "host": host, "user": user, "services": services(cfg)}, indent=2))
        return
    if not shutil.which("ssh"):
        raise ValueError("Install or enable the OpenSSH client on this computer.")
    if args.json and args.action != "status":
        raise ValueError("--json is available for status only.")
    host = host or (input("Pi hostname or IP: ").strip() if not args.json else "")
    user = user or (input("Pi username from Imager: ").strip() if not args.json else "")
    first, target = ssh_command(host, user, args.identity, first=not args.json)
    strict, _ = ssh_command(host, user, args.identity)
    subprocess.run([*first, target, "true"], check=True)
    if args.action == "tunnel":
        forwards = []
        for port in APP_PORTS:
            forwards.extend(["-L", f"127.0.0.1:{port}:127.0.0.1:{port}"])
        print("Open the app at http://127.0.0.1:PORT. Press Ctrl+C to disconnect.", flush=True)
        subprocess.run(
            [*strict, "-N", "-o", "ExitOnForwardFailure=yes", *forwards, target], check=True
        )
        return
    if args.action not in ("install", "add-home-assistant"):
        command = f"sudo /usr/bin/python3 /opt/homelab/provision.py {args.action}"
        if args.json:
            command = command.replace("sudo ", "sudo -n ", 1)
        subprocess.run([*strict, "-T" if args.json else "-t", target, command], check=True)
        return
    if adding:
        print(f"Add Home Assistant to {target} using its saved profile.", flush=True)
    else:
        print(json.dumps(dict(target=target, services=services(cfg), storage=cfg["storage"],
                              access=cfg["access"], routes=cfg["routes"], exit_node=cfg["exit_node"]), indent=2))
    if not yes("Apply this setup to the selected Pi?"):
        return
    directory = subprocess.check_output(
        [*strict, target, "mktemp -d /tmp/homelab-setup.XXXXXXXX"], text=True
    ).strip()
    if not re.fullmatch(r"/tmp/homelab-setup\.[A-Za-z0-9]{8}", directory):
        raise ValueError("The Pi did not return a valid staging directory.")
    stage = shlex.quote(directory)
    try:
        with tempfile.TemporaryFile() as archive:
            bundle(cfg, archive)
            subprocess.run([*strict, target, f"tar -xf - -C {stage}"], stdin=archive, check=True)
        subprocess.run(
            [*strict, "-t", target, f"sudo /usr/bin/python3 -B {stage}/provision.py {args.action}"],
            check=True,
        )
    except subprocess.CalledProcessError:
        invocation = subprocess.list2cmdline(sys.argv) if sys.platform == "win32" else shlex.join(sys.argv)
        interpreter = "py -3" if sys.platform == "win32" else "python3"
        print(f"Setup paused. Keep the same selections and run {interpreter} {invocation}", file=sys.stderr)
        raise
    finally:
        subprocess.run([*strict, target, f"rm -rf -- {stage}"], check=False)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit("Setup interrupted.")
