"""Interactive owner onboarding. Run only in a private terminal on the Pi."""

import getpass
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from urllib.error import HTTPError, URLError

from common import BASE, ETC, Refuse, check_mount, http, require, safe_error
from service import STACK


def ask(prompt, secret=False, *, preserve_whitespace=False):
    s = (getpass.getpass if secret else input)(prompt + " ")
    if not preserve_whitespace:
        s = s.strip()
    require(s and "\n" not in s, "A value is required.")
    return s


def save(path, value, uid=0):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(value)
        os.fchown(tmp.fileno(), uid, uid)
    os.replace(tmp.name, path)


def account():
    h = BASE / "hermes"
    key = ask("OpenRouter key for free fallback (hidden):", True)
    require(re.fullmatch(r"[A-Za-z0-9_.-]+", key), "Invalid key format.")
    lines = [
        s
        for s in (h / ".env").read_text().splitlines()
        if not s.startswith("OPENROUTER_API_KEY=")
    ]
    save(h / ".env", "\n".join(lines + ["OPENROUTER_API_KEY=" + key, ""]), 11002)
    print(
        "Select OpenAI Codex, authenticate with ChatGPT and choose an eligible model."
    )
    subprocess.run(
        [
            STACK,
            "exec",
            "-u",
            "11002:11002",
            "-e",
            "HOME=/opt/data",
            "-e",
            "HERMES_HOME=/opt/data",
            "hermes",
            "hermes",
            "model",
        ],
        check=True,
    )
    print("Restarting the local gateway to load account settings.")
    subprocess.run(
        [STACK, "up", "-d", "--no-deps", "--force-recreate", "hermes"], check=True
    )


def telegram_bot_info(token):
    for attempt in range(3):
        try:
            return http("https://api.telegram.org/bot" + token + "/getMe", timeout=10)[
                "result"
            ]
        except HTTPError as exc:
            exc.close()
            if exc.code in (401, 404):
                raise Refuse(
                    "Telegram rejected the bot token. Check the current token in BotFather."
                ) from None
            if not 500 <= exc.code < 600 or attempt == 2:
                raise Refuse(f"Telegram getMe returned HTTP {exc.code}.") from None
        except (URLError, OSError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise Refuse(
                    "The Pi could not verify Telegram's HTTPS certificate. Check the Pi clock and CA certificates."
                ) from None
            if attempt == 2:
                if isinstance(reason, socket.gaierror):
                    detail = "DNS lookup failed"
                elif isinstance(reason, TimeoutError):
                    detail = "the connection timed out"
                else:
                    detail = "the HTTPS connection failed"
                raise Refuse(
                    f"Could not reach api.telegram.org from the Pi after 3 attempts. {detail.capitalize()}."
                ) from None
        time.sleep(attempt + 1)


def telegram():
    token = ask("Telegram bot token from BotFather (hidden):", True)
    require(re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token), "Invalid Telegram token.")
    owner = ask("Your numeric Telegram user ID:")
    require(re.fullmatch("[1-9][0-9]+", owner), "Invalid ID.")
    info = telegram_bot_info(token)
    require(
        ask(
            "Verify @"
            + info["username"]
            + " and owner ID "
            + owner
            + ". Type YES to enable polling:"
        )
        == "YES",
        "Cancelled.",
    )
    save(ETC / "telegram.json", json.dumps(dict(token=token, owner=owner)))
    subprocess.run(
        ["systemctl", "enable", "--now", "homelab-control.service"], check=True
    )
    subprocess.run(["systemctl", "restart", "homelab-control.service"], check=True)
    print("Send /health in a private chat with your bot.")


def kindle():
    cfg = dict(
        host=ask("TLS SMTP hostname:"),
        port=int(ask("Implicit TLS port, usually 465:")),
        login=ask("SMTP login:"),
        password=ask("SMTP app password (hidden):", True),
        sender=ask("Sender approved in your Amazon account:"),
        to=ask("Your Send to Kindle email address:"),
        max_message_mib=int(
            ask("Maximum complete message size in MiB allowed by both services:")
        ),
    )
    require(
        all(re.fullmatch(r"[^@,;\s<>]+@[^@,;\s<>]+", cfg[k]) for k in ("sender", "to")),
        "One address per field.",
    )
    require(
        0 < cfg["max_message_mib"] <= 50 and 0 < cfg["port"] < 65536, "Invalid limits."
    )
    save(ETC / "kindle.json", json.dumps(cfg))
    print("Use /kindle followed by the path relative to the books folder.")


def publish():
    addr = ipaddress.ip_address(
        ask("Pi LAN IPv4 address reachable over the approved Tailscale subnet route:")
    )
    require(
        addr.version == 4 and addr.is_private and not addr.is_loopback,
        "Private LAN IPv4 required.",
    )
    require(
        str(addr) in subprocess.check_output(["hostname", "-I"], text=True).split(),
        "Address is not assigned here.",
    )
    current = "127.0.0.1"
    if (ETC / "compose.env").exists():
        current = (ETC / "compose.env").read_text().strip().split("=", 1)[1]
    info = http("http://" + current + ":8096/System/Info/Public")
    require(
        info.get("StartupWizardCompleted") is True,
        "Complete Jellyfin setup privately first.",
    )
    require(
        ask("Recreate Jellyfin and expose port 8096 on " + str(addr) + "? Type YES:")
        == "YES",
        "Cancelled.",
    )
    check_mount()
    save(ETC / "compose.env", "JELLYFIN_BIND=" + str(addr) + "\n")
    subprocess.run([STACK, "up", "-d", "--no-deps", "jellyfin"], check=True)
    if (ETC / "media.json").exists():
        cfg = json.loads((ETC / "media.json").read_text())
        cfg["jellyfin_host"] = str(addr)
        save(ETC / "media.json", json.dumps(cfg), 11001)


def media():
    from media import KINDS, api, qb

    cfg = (
        json.loads((ETC / "media.json").read_text())
        if (ETC / "media.json").exists()
        else dict(keys={}, profiles={})
    )
    cfg["qb"] = dict(
        username=ask("qBittorrent username:"),
        password=ask("qBittorrent password (hidden):", True, preserve_whitespace=True),
    )
    qb(cfg["qb"])("app/version")
    cfg["jellyfin_host"] = (
        (ETC / "compose.env").read_text().strip().split("=", 1)[1]
        if (ETC / "compose.env").exists()
        else "127.0.0.1"
    )
    cfg["jellyfin_key"] = getpass.getpass(
        "Jellyfin refresh API key (optional, hidden): "
    ).strip()
    # Read application XML as the unprivileged service identity.
    for app in ["prowlarr", "radarr", "sonarr", "lidarr", "chaptarr"]:
        path = BASE / app / "config.xml"
        if path.exists():
            xml = subprocess.check_output(
                ["cat", str(path)], user=11001, group=11001, extra_groups=[]
            )
            key = ET.fromstring(xml).findtext("ApiKey")
            require(key, "Missing API key for " + app)
            cfg["keys"][app] = key
    save(ETC / "media.json", json.dumps(cfg), 11001)
    for kind, (app, _, entity, folder) in KINDS.items():
        if app not in cfg["keys"]:
            continue
        if app in cfg["profiles"]:
            print(app, "keeping verified profile", cfg["profiles"][app])
            continue
        cfg["profiles"][app] = {}
        for key in (
            ["quality", "metadata"] if kind in ("album", "book") else ["quality"]
        ):
            profiles = api(app, key + "profile")
            print(app, key, [(p["id"], p["name"]) for p in profiles])
            choice = int(ask("Choose the reviewed " + key + " profile ID:"))
            require(choice in [p["id"] for p in profiles], "Unknown profile.")
            cfg["profiles"][app][key] = choice
    save(ETC / "media.json", json.dumps(cfg), 11001)


if __name__ == "__main__":
    os.umask(0o077)
    actions = dict(
        account=account, telegram=telegram, kindle=kindle, publish=publish, media=media
    )
    if os.geteuid() != 0 or sys.argv[1:] not in [[x] for x in actions]:
        sys.exit("Run as root with one of: " + ", ".join(actions))
    try:
        actions[sys.argv[1]]()
    except Exception as e:
        sys.exit(safe_error(e))
