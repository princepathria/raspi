"""Owner-only Telegram polling and local MCP broker. Slash commands use an explicit allowlist."""

import email.message
import hashlib
import json
import os
import re
import shutil
import smtplib
import socketserver
import ssl
import subprocess
import threading
import time
from contextlib import closing
from pathlib import Path

import host_jobs
import ready_alerts
from common import (
    BASE,
    DATA,
    ETC,
    PORTS,
    check_mount,
    db,
    http,
    require,
    safe_error,
    take,
    ticket,
)
from mcp_client import TOOLS, schema
from service import LOCK, STACK

HERE = Path(__file__).resolve().parent
STATE = BASE / "control.sqlite"
SOCKET = Path("/run/homelab/control")


def conf():
    return json.loads((ETC / "telegram.json").read_text())


def telegram(method, **body):
    cfg = conf()
    return http(
        "https://api.telegram.org/bot" + cfg["token"] + "/" + method, body, timeout=55
    )["result"]


def notify_owner(text):
    return telegram("sendMessage", chat_id=conf()["owner"], text=text[:3900])


def send(text):
    notify_owner(text)


def run(*argv, timeout=90):
    return subprocess.check_output(
        argv, text=True, timeout=timeout, stderr=subprocess.DEVNULL
    ).strip()


def worker(name, args):
    p = subprocess.run(
        [
            "/usr/bin/python3",
            "-I",
            "-c",
            'import sys,runpy;sys.path.insert(0,"/opt/homelab");runpy.run_module("media",run_name="__main__")',
        ],
        input=json.dumps([name, args]),
        text=True,
        capture_output=True,
        timeout=135,
        user=11001,
        group=11001,
        extra_groups=[],
        env={"PATH": "/usr/bin:/bin", "HOME": str(BASE / "worker")},
        check=True,
    )
    return json.loads(p.stdout)


POWER_FLAGS = ("undervoltage", "frequency_capped", "throttled", "soft_temperature_limit")


def power_status():
    try:
        raw = run("/usr/bin/vcgencmd", "get_throttled", timeout=4)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return {"error": "Power status unavailable. Check vcgencmd and firmware access."}
    match = re.fullmatch(r"throttled=(0x[0-9a-fA-F]{1,8})", raw)
    if not match:
        return {"error": "Unknown power status. Unexpected vcgencmd response."}
    bits = int(match[1], 16)

    def flags(offset):
        return {name: bool(bits & (1 << (offset + n))) for n, name in enumerate(POWER_FLAGS)}

    return {"flags": hex(bits), "now": flags(0), "since_boot": flags(16),
            "sampled_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}


def power_report():
    power = power_status()
    if "error" in power:
        return power["error"]

    def summary(key):
        active = [name.replace("_", " ") for name, value in power[key].items() if value]
        return ", ".join(active) or "no power or throttling flags"

    return (f"Now: {summary('now')}\nSince boot: {summary('since_boot')}\n"
            f"Firmware: {power['flags']} · {power['sampled_at']}")


def health():
    result = {"power": power_status(), "root_free": shutil.disk_usage("/").free}
    for key, command in (
        ("memory", ("free", "-h")),
        ("tailscale", ("systemctl", "is-active", "tailscaled")),
        ("services", (STACK, "ps", "--format", "{{.Service}} {{.State}} {{.Health}}")),
    ):
        try:
            result[key] = run(*command, timeout=8)
        except (OSError, subprocess.SubprocessError):
            result[key] = "unavailable"
    try:
        check_mount()
        result["media_free"] = shutil.disk_usage(DATA).free
    except Exception:
        result["media"] = "unavailable"
    temp = Path("/sys/class/thermal/thermal_zone0/temp")
    if temp.exists():
        result["celsius"] = int(temp.read_text()) / 1000
    return result


def admin_plan(action, service=""):
    require(
        action
        in (
            "start",
            "stop",
            "restart",
            "deploy",
            "reboot",
            "upgrades",
            "tailscale_restart",
        ),
        "Action unavailable.",
    )
    plan = {"action": action}
    if action in ("start", "stop", "restart", "deploy"):
        require(service in PORTS, "Choose a named media service.")
        plan.update(service=service, image=LOCK[service.upper() + "_IMAGE"])
        plan["compose_sha256"] = hashlib.sha256(
            run(STACK, "config").encode()
        ).hexdigest()
    else:
        require(not service, "Unexpected service.")
    if action == "upgrades":
        preview = run("apt-get", "-s", "--no-remove", "upgrade")
        changes = [s for s in preview.splitlines() if s.startswith(("Inst ", "Remv "))]
        require(
            changes and len(str(changes)) < 2800,
            "No upgrades, or review the larger package list locally.",
        )
        plan["packages"] = changes
    return plan


def administer(p):
    action = p["action"]
    require(
        admin_plan(action, p.get("service", "")) == p,
        "Plan changed. Request a fresh preview.",
    )
    if action == "reboot":
        return schedule_host_job("/usr/sbin/shutdown", "-r", "+1")
    if action == "tailscale_restart":
        return schedule_host_job("/usr/bin/systemctl", "restart", "tailscaled")
    elif action == "upgrades":
        return schedule_host_job(
            "/usr/bin/env",
            "DEBIAN_FRONTEND=noninteractive",
            "/usr/bin/apt-get",
            "--no-remove",
            "-y",
            "upgrade",
        )
    else:
        if action != "stop":
            check_mount()
        if action == "deploy":
            return schedule_host_job(
                "/usr/bin/python3", str(HERE / "service.py"), p["service"]
            )
        else:
            return schedule_host_job(str(STACK), action, p["service"])


def schedule_host_job(*argv):
    folder = host_jobs.allocate()
    run(
        "systemd-run", "--quiet", "--expand-environment=no", "--unit=homelab-admin-" + folder.name,
        "--property=RuntimeMaxSec=3600", "--property=UMask=0077",
        "--", "/usr/bin/python3", "-I", str(HERE / "host_jobs.py"), folder.name, *argv,
    )
    return host_jobs.read(folder.name, wait=4)


def dispatch(name, a):
    require(name in TOOLS and isinstance(a, dict), "Unknown tool.")
    s = schema(name)["inputSchema"]
    require(
        set(s["required"]) <= a.keys() <= s["properties"].keys()
        and all(type(v) is str and 0 < len(v) <= 512 for v in a.values()),
        "Invalid tool arguments.",
    )
    if name == "health":
        return health()
    if name == "admin":
        return administer(admin_plan(**a))
    if name in ("host_command", "host_output"):
        require(
            (ETC / "host-admin.enabled").is_file(), "Host shell is disabled."
        )
        if name == "host_output":
            return host_jobs.read(**a)
        require(
            all(value.isprintable() for value in a.values()),
            "Use a single printable line.",
        )
        return schedule_host_job(
            "/bin/bash", "--noprofile", "--norc", "-c", a["command"]
        )
    result = worker(name, a)
    if isinstance(result, dict) and "approval" in result:
        plan = result["approval"]
        require(plan["action"] in ("cleanup", "grab"), "Unknown media plan.")
        return worker("approved", plan)
    return result


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.connection.settimeout(150)
            name, args = json.loads(self.rfile.readline(8192))
            require(
                name == "health" or (ETC / "telegram.json").exists(),
                "Complete owner onboarding first.",
            )
            data = dispatch(name, args)
        except Exception as e:
            data = {"error": safe_error(e)}
        self.wfile.write(json.dumps(data).encode() + b"\n")


def kindle(relative, repeat=False):
    check_mount()
    cfg = json.loads((ETC / "kindle.json").read_text())
    # Read only as the media identity. No privileged file reads from the library.
    payload = subprocess.check_output(
        ["/usr/bin/python3", str(HERE / "read_book.py"), relative],
        user=11001,
        group=11001,
        extra_groups=[],
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    suffix = Path(relative).suffix.lower()
    key = hashlib.sha256(cfg["to"].encode() + payload).hexdigest()
    with closing(db(STATE)) as con:
        return deliver(con, cfg, payload, suffix, key, relative, repeat)


def deliver(con, cfg, payload, suffix, key, relative, repeat):
    con.execute("CREATE TABLE IF NOT EXISTS sent(key TEXT PRIMARY KEY,state TEXT)")
    previous = con.execute("SELECT state FROM sent WHERE key=?", (key,)).fetchone()
    require(
        not previous or repeat,
        "Already sent or delivery uncertain. Check Kindle, then use /resend only if needed.",
    )
    msg = email.message.EmailMessage()
    msg["From"] = cfg["sender"]
    msg["To"] = cfg["to"]
    msg["Subject"] = "Personal document"
    msg.set_content("Requested personal document.")
    msg.add_attachment(
        payload,
        maintype="application",
        subtype="pdf" if suffix == ".pdf" else "epub+zip",
        filename=Path(relative).name,
    )
    require(
        len(msg.as_bytes()) <= int(cfg["max_message_mib"]) * 1048576,
        "Message too large. Use Amazon Send to Kindle manually.",
    )
    with con:
        con.execute("INSERT OR REPLACE INTO sent VALUES(?,?)", (key, "pending"))
    with smtplib.SMTP_SSL(
        cfg["host"], int(cfg["port"]), context=ssl.create_default_context(), timeout=45
    ) as smtp:
        smtp.login(cfg["login"], cfg["password"])
        smtp.send_message(msg)
    with con:
        con.execute("UPDATE sent SET state=? WHERE key=?", ("submitted", key))
    return "Submitted to the configured mail server. Check Amazon for delivery."


def allowed(msg, owner):
    return (
        msg.get("chat", {}).get("type") == "private"
        and str(msg["chat"].get("id")) == owner
        and str(msg.get("from", {}).get("id")) == owner
        and not msg.get("from", {}).get("is_bot")
        and not msg.get("forward_origin")
        and not msg.get("via_bot")
        and bool(msg.get("text"))
    )


COMMANDS = {
    "help": "Show commands and examples",
    "status": "Pi and service overview",
    "disk": "SD card space and USB archive status",
    "eject": "Safely unmount the USB archive",
    "mount": "Remount the connected USB archive read-only",
    "temp": "CPU temperature",
    "power": "Undervoltage and throttling now and since boot",
    "uptime": "Time since boot",
    "services": "Container state and health",
    "queue": "Download progress, speed and ETA",
    "search": "Search by title, e.g. /search movie Arrival",
    "library": "Browse tracked titles, e.g. /library series",
    "files": "Find or delete library files, e.g. /files Dune",
    "track": "Register a search result with /track CODE",
    "episodes": "List episode IDs with /episodes SERIES_ID",
    "releases": "Find downloads with /releases movie ID or /releases series EPISODE_ID",
    "grab": "Submit a download with /grab CODE",
    "restart": "Restart one media service with /restart NAME",
    "reboot": "Schedule a Pi reboot with /reboot pi",
    "health": "Detailed Pi diagnostics",
    "kindle": "Send a book with /kindle Author/Title.epub",
    "resend": "Send a book again after checking delivery",
}


def register_commands(owner):
    telegram(
        "setMyCommands",
        scope={"type": "chat", "chat_id": int(owner)},
        commands=[{"command": key, "description": value} for key, value in COMMANDS.items()],
    )


def usage_line(path):
    usage = shutil.disk_usage(path)
    return (f"{usage.used / 2**30:.1f} GiB used · {usage.free / 2**30:.1f} GiB free"
            f" · {usage.total / 2**30:.1f} GiB total")


def device_number(stat):
    return f"{os.major(stat.st_dev)}:{os.minor(stat.st_dev)}"


def archive_report():
    from usb_eject import ROOTS, STATE, partition, verify_read_only

    config = ETC / "archive.uuid"
    if not config.is_file():
        return "USB archive · Not configured"
    uuid = config.read_text().strip()
    require(uuid, "Missing archive UUID.")
    disks = json.loads(run("lsblk", "-bJ", "-o", "NAME,TYPE,TRAN,UUID,MAJ:MIN,MOUNTPOINTS,SIZE",
                           timeout=5))["blockdevices"]
    if not any(p.get("uuid") == uuid for disk in disks for p in disk.get("children", [])):
        require(not STATE.exists(), "Removal in progress.")
        return "USB archive · Disconnected"
    part = partition(disks, uuid)
    if not part["mountpoints"]:
        state = run("systemctl", "show", "homelab-archive.service", "-p", "ActiveState",
                    "--value", timeout=5)
        if STATE.exists() or state != "inactive":
            return "USB archive · Connected, mount not ready"
        return ("USB archive · Connected, ejected\n"
                f"{part['size'] / 2**30:.1f} GiB partition · Send /mount to reconnect")
    device = part["maj:min"]
    require(set(part["mountpoints"]) == ROOTS and STATE.read_text().strip() == device,
            "Incomplete archive mount.")
    verify_read_only(device, 1, ROOTS)
    # Pin the directory so a concurrent unplug cannot substitute the underlying SD folder.
    fd = os.open("/srv/archive", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        require(device_number(os.fstat(fd)) == device, "USB device changed.")
        return "USB archive · Connected, mounted read-only\n" + usage_line(fd)
    finally:
        os.close(fd)


def disk_report():
    root = device_number(os.stat("/"))
    name = Path("/sys/dev/block", root).resolve().name
    lines = ["SD card" if name.startswith("mmcblk") else "System disk", usage_line("/")]
    try:
        check_mount()
        if device_number(os.stat(DATA)) == root:
            lines[0] += " · Primary media"
        else:
            lines.extend(["Primary media", usage_line(DATA)])
    except Exception:
        lines.append("Primary media unavailable")
    try:
        lines.append(archive_report())
    except Exception:
        lines.append("USB archive · Status unavailable")
    return "\n".join(lines)


def format_row(row, codes=True):
    if isinstance(row, str):
        return row
    if "progress" in row:
        seconds = row.get("eta")
        eta = f"{seconds // 60}m" if isinstance(seconds, int) and 0 <= seconds < 8640000 else "unknown"
        return (f"{row['name']} — {row['state']}\n"
                f"{row['progress']:.1%} · {row['dlspeed'] / 2**20:.2f} MiB/s · ETA {eta}")
    label = " · ".join(str(row[k]) for k in ("title", "year", "artist", "author") if row.get(k))
    if row.get("id"):
        label += f" · ID {row['id']}"
    if "episodeNumber" in row:
        label = f"S{row.get('seasonNumber')}E{row['episodeNumber']} · {label}"
    if "selection" in row:
        if "seeders" in row:
            size = f"{row['size']/2**30:.2f} GiB" if row.get("size") else "unknown size"
            label += f" · {size} · seeds {row.get('seeders')} · {row.get('quality', '')}"
            if row.get("fullSeason"):
                label += " · FULL SEASON"
            if row.get("reasons"):
                return label + " · rejected"
            if codes:
                label += f"\n/grab {row['selection']}"
        elif codes:
            label += f"\n/track {row['selection']}"
    return label or "Untitled"


def format_results(rows):
    if isinstance(rows, dict):
        return rows.get("error") or json.dumps(rows, ensure_ascii=False)
    if not rows:
        return "No items found."
    lines = []
    length = 0
    for row in rows:
        line = format_row(row)
        if length + len(line) > 3800:
            lines.append(f"Showing {len(lines)} of {len(rows)} returned items.")
            break
        lines.append(line)
        length += len(line) + 2
    return "\n\n".join(lines)


def button(con, owner, label, action, *args, ttl=600):
    key = ticket(con, "inline", [action, *args], owner, ttl=ttl)
    return {"text": label, "callback_data": "pi:" + key}


def panel(owner, text, keyboard):
    telegram("sendMessage", chat_id=owner, text=text[:3900],
             reply_markup={"inline_keyboard": keyboard})


def show_rows(owner, cmd, kind, rows, page=0, snapshot=None):
    if isinstance(rows, dict):
        return send(rows.get("error", "Unable to load results."))
    with closing(db(STATE)) as con:
        def key(*args, **kwargs):
            return button(con, owner, *args, **kwargs)

        size = 5
        start = page * size
        ttl = 900 if cmd == "releases" else 600
        title = {"search": "Select a title to track", "library": "Library",
                 "episodes": "Choose an episode", "releases": "Choose a release to download",
                 "queue": "Downloads", "track": "Tracked", "files": "Library files"}[cmd]
        lines = [f"{title} · {len(rows)}" if rows else f"{title} · No items found."]
        keyboard = []
        for n, row in enumerate(rows[start:start + size], start + 1):
            label = format_row(row, codes=False)
            lines.append(f"{n}. {label[:620]}")
            if cmd == "files":
                keyboard.append([key(f"{n} · Delete… · {Path(row).name[:32]}", "file_review", row)])
                continue
            if cmd == "queue":
                identity = row["identity"]
                stopped = row["state"].startswith(("paused", "stopped"))
                name, action = ("Resume", "start") if stopped else ("Pause", "stop")
                keyboard.append([key(f"{n} · {name}", "change", action, identity),
                                 key(f"{n} · Remove…", "review", identity)])
                continue
            if cmd == "search":
                caption, action = "Track", ("track", row["selection"], kind)
            elif cmd == "releases":
                if row.get("reasons"):
                    continue
                caption, action = "Download", ("grab", row["selection"])
            elif not row.get("id"):
                continue
            elif kind == "series" and cmd != "episodes":
                caption, action = "Episodes", ("episodes", str(row["id"]))
            else:
                caption, action = "Releases", ("releases", f"{kind} {row['id']}")
            keyboard.append([key(f"{n} · {caption} · {label[:32]}", *action, ttl=ttl)])
        if len(rows) > size:
            snapshot = snapshot or ticket(con, "pages", [cmd, kind, rows], owner, ttl=ttl)
            keyboard.append([key(name, "page", snapshot, target, ttl=ttl)
                             for name, target in (("‹ Previous", page-1), ("Next ›", page+1))
                             if 0 <= target * size < len(rows)])
        keyboard.append([key("Refresh queue" if cmd == "queue" else "Downloads", "queue")])
    panel(owner, "\n\n".join(lines), keyboard)


def review_file(con, owner, path):
    # Avoid dispatch("cleanup"), which executes the model's request immediately.
    plan = worker("library_preview", {"path": path})
    if "error" in plan:
        return send(plan["error"])
    lines = ["Permanently delete this library file?", path]
    for record in plan["unmonitor"]:
        if record["monitored"]:
            lines.append(f"Also unmonitor {record['entity']}: {record['title']}")
    choices = []
    size = plan["bytes_if_unlinked"] / 2**20
    if "torrent" in plan:
        lines += ["Library only keeps the torrent and frees no space.",
                  f"Free space also removes the torrent and this link (~{size:.1f} MiB):",
                  plan["copy"], "Other files stay on disk."]
        choices.append(("Delete and free space", "both"))
    elif plan["identity"][-1] > 1:
        lines.append("Shared file. Other links stay on disk. No space will be freed.")
    else:
        lines.append(f"Estimated space freed: {size:.1f} MiB")
    choices += [("Delete library file only", "library"), ("Cancel", "cancel")]
    text = "\n".join(lines + ["Choose within two minutes. This cannot be undone."])
    require(len(text) <= 3900, "Preview too long. Review locally.")
    review = ticket(con, "library_delete", plan, owner, ttl=120)
    panel(owner, text, [[button(con, owner, label, "file_decision", mode, review, ttl=120)]
                        for label, mode in choices])


def callback(query, owner):
    chat = query.get("message", {}).get("chat", {})
    sender = query.get("from", {})
    if (chat.get("type") != "private" or str(chat.get("id")) != owner
            or str(sender.get("id")) != owner or sender.get("is_bot")):
        return
    data = query.get("data", "")
    if not re.fullmatch(r"pi:[a-f0-9]{16}", data):
        return
    telegram("answerCallbackQuery", callback_query_id=query["id"])
    with closing(db(STATE)) as con:
        action, *args = take(con, data[3:], "inline", owner, consume=False)
        if action not in ("page", "queue", "episodes", "releases"):
            take(con, data[3:], "inline", owner)
        if action == "usb_eject":
            from usb_eject import eject
            return send(eject())
        if action == "page":
            snapshot, page = args
            view = take(con, snapshot, "pages", owner, consume=False)
            return show_rows(owner, *view, page, snapshot)
        if action == "file_review":
            return review_file(con, owner, args[0])
        if action == "file_decision":
            mode, review = args
            plan = take(con, review, "library_delete", owner)
            if mode == "cancel":
                return send("Cancelled. No files changed.")
            result = worker("library_delete", {"mode": mode, "plan": plan})
            if "error" in result:
                return send(result["error"])
            return send(f"Removed {result['removed']}\n{result['refresh']}\n"
                        f"Free space change: {result['free_space_change'] / 2**20:+.1f} MiB")
        if action == "review":
            identity, = args
            review = ticket(con, "removal", identity, owner, ttl=120)
            return panel(owner, f"Remove this torrent?\n{identity[2]}\n{identity[3]}\n"
                         "Deleting download files cannot be undone. Media managers may retry.",
                         [[button(con, owner, label, "decision", mode, review, ttl=120)]
                          for label, mode in (("Remove · keep files", "remove"),
                                              ("Delete torrent and files", "delete"))]
                         + [[button(con, owner, "Cancel", "decision", "cancel", review, ttl=120)]])
        if action == "decision":
            mode, review = args
            identity = take(con, review, "removal", owner)
            action, args = ("queue", []) if mode == "cancel" else ("change", [mode, identity])
    if action == "change":
        mode, identity = args
        result = worker("download_action", {"action": mode, "identity": identity})
        if "error" in result:
            return send(result["error"])
        action, args = "queue", []
    if action == "track":
        selection, kind = args
        row = dispatch("track", {"selection": selection})
        return show_rows(owner, "track", kind, row if "error" in row else [row])
    require(action in ("queue", "episodes", "releases", "grab"), "Unknown button.")
    reply = shortcut(action, args[0] if args else "", owner)
    if reply is not None:
        if action == "grab":
            with closing(db(STATE)) as con:
                return panel(owner, reply, [[button(con, owner, "View downloads", "queue")]])
        send(reply)


def shortcut(cmd, arg, owner=None):
    def results(rows, kind=None):
        return show_rows(owner, cmd, kind, rows) if owner else format_results(rows)

    if cmd in ("help", "start") or cmd not in COMMANDS:
        return "\n".join(f"/{key} — {value}" for key, value in COMMANDS.items()) + (
            "\n\nKinds: movie, series, album, book. Add a title after the kind to filter /library."
        )
    if cmd in ("kindle", "resend"):
        return kindle(arg, cmd == "resend") if arg else f"Usage: /{cmd} Author/Title.epub"
    if cmd in ("search", "library"):
        parts = arg.split(maxsplit=1)
        if not parts or parts[0] not in ("movie", "series", "album", "book") or (cmd == "search" and len(parts) < 2):
            return f"Usage: /{cmd} movie Arrival (choose movie, series, album or book)"
        args = {"kind": parts[0]}
        if len(parts) == 2:
            args["term"] = parts[1]
        return results(dispatch("lookup" if cmd == "search" else cmd, args), args["kind"])
    if cmd in ("track", "grab"):
        if not re.fullmatch(r"[0-9a-f]{16}", arg):
            return COMMANDS[cmd]
        result = dispatch(cmd, {"selection": arg})
        if "error" in result:
            return result["error"]
        if cmd == "track":
            return "Tracked: " + format_row(result)
        return f"Submitted: {result['submitted']['title']}\nCheck /queue for progress."
    if cmd == "episodes":
        if not re.fullmatch(r"[1-9][0-9]{0,9}", arg):
            return COMMANDS[cmd]
        return results(dispatch(cmd, {"series_id": arg}), "series")
    if cmd == "releases":
        match = re.fullmatch(r"(movie|series|album|book)\s+([1-9][0-9]{0,9})", arg)
        if not match:
            return COMMANDS[cmd]
        return results(dispatch(cmd, {"kind": match[1], "item_id": match[2]}), match[1])
    if cmd == "restart":
        if arg not in PORTS:
            return "Usage: /restart NAME — choose " + ", ".join(PORTS)
        return dispatch("admin", {"action": "restart", "service": arg})
    if cmd == "reboot":
        if arg != "pi":
            return COMMANDS[cmd]
        return dispatch("admin", {"action": "reboot"})
    if cmd == "files":
        return results(dispatch(cmd, {"term": arg} if arg else {}))
    if arg:
        return f"Usage: /{cmd}"
    if cmd == "queue":
        return results(worker("telegram_queue", {}) if owner else dispatch(cmd, {}))
    if cmd in ("mount", "eject"):
        if not owner or not (ETC / "archive.uuid").is_file():
            return "No USB archive configured."
        if cmd == "mount":
            from usb_eject import mount
            return mount()
        with closing(db(STATE)) as con:
            confirm = button(con, owner, "Eject USB", "usb_eject", ttl=60)
        return panel(owner, "Stop playback first. Tap within 60 seconds and wait for the safe "
                     "removal reply before unplugging. Ignore this prompt to cancel.", [[confirm]])
    if cmd == "disk":
        return disk_report()
    if cmd == "uptime":
        return run("uptime", "-p")
    if cmd == "power":
        return power_report()
    if cmd == "temp":
        return f"CPU: {int(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000:.1f} °C"
    if cmd == "services":
        return run(STACK, "ps", "--all", "--format", "{{.Service}} {{.State}} {{.Health}}") or "No containers."
    if cmd == "status":
        return "\n".join(shortcut(key, "") for key in ("power", "uptime", "temp", "disk", "services"))
    return health()


def handle(msg, owner):
    if not allowed(msg, owner):
        return
    text = msg["text"].strip()
    if text.startswith("/"):
        parts = text.split(maxsplit=1)
        reply = shortcut(parts[0][1:].lower(), parts[1] if len(parts) > 1 else "", owner)
    else:
        data = http(
            "http://127.0.0.1:18642/v1/chat/completions",
            dict(
                model="hermes-agent",
                messages=[dict(role="user", content=text)],
                stream=False,
            ),
            {
                "Authorization": "Bearer " + (ETC / "api.key").read_text().strip(),
                "X-Hermes-Session-Id": "owner-" + owner,
            },
            timeout=560,
        )
        reply = data["choices"][0]["message"]["content"]
    if reply is None:
        return
    if isinstance(reply, dict) and "job" in reply:
        if reply["state"] == "running":
            reply = "Job running. Check /status before retrying."
        elif reply["exit_code"] != 0:
            reply = f"Command failed (exit {reply['exit_code']}). Check /status."
        else:
            reply = "Reboot scheduled in one minute." if text == "/reboot pi" else "Command completed. Check /status."
    send(reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False))


def poll():
    cfg = conf()
    owner = cfg["owner"]
    require(re.fullmatch("[1-9][0-9]+", owner), "Set a numeric Telegram owner.")
    try:
        register_commands(owner)
    except Exception as e:
        print("Telegram menu:", safe_error(e), flush=True)
    threading.Thread(target=ready_alerts.watch, args=(STATE, notify_owner), daemon=True).start()
    offset = BASE / "offset"
    while True:
        try:
            for update in telegram(
                "getUpdates",
                offset=int(offset.read_text()) if offset.exists() else 0,
                timeout=30,
                allowed_updates=["message", "callback_query"],
            ):
                # Persist before execution. Never replay a possibly successful action.
                tmp = offset.with_suffix(".tmp")
                tmp.write_text(str(update["update_id"] + 1))
                tmp.replace(offset)
                if "callback_query" in update:
                    try:
                        callback(update["callback_query"], owner)
                    except Exception as e:
                        send(safe_error(e) + " Open /queue or repeat the search.")
                    continue
                msg = update.get("message", {})
                if time.time() - msg.get("date", 0) > 600:
                    continue
                try:
                    handle(msg, owner)
                except Exception as e:
                    send(safe_error(e) + " Check status before retrying.")
        except Exception as e:
            print("Telegram polling:", safe_error(e), flush=True)
            time.sleep(8)


if __name__ == "__main__":
    os.umask(0o077)
    threading.Thread(target=host_jobs.reap, daemon=True).start()
    SOCKET.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
        os.chown(SOCKET, 0, 11002)
        os.chmod(SOCKET, 0o660)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        if (ETC / "telegram.json").exists():
            poll()
        else:
            threading.Event().wait()
