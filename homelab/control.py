"""Owner-only Telegram polling and local MCP broker. No generic command execution."""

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


def send(text):
    telegram("sendMessage", chat_id=conf()["owner"], text=text[:3900])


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


def health():
    result = {
        "root_free": shutil.disk_usage("/").free,
        "memory": run("free", "-h"),
        "tailscale": run("systemctl", "is-active", "tailscaled"),
        "services": run(STACK, "ps", "--format", "{{.Service}} {{.State}} {{.Health}}"),
    }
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
        run("shutdown", "-r", "+1")
        return "Pi reboot scheduled in one minute."
    if action == "tailscale_restart":
        run("systemctl", "restart", "tailscaled")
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
            run(STACK, action, p["service"])
    return "Command completed. Check health for current status."


def schedule_host_job(*argv):
    import uuid

    unit = "homelab-admin-" + uuid.uuid4().hex[:12]
    run(
        "systemd-run",
        "--quiet",
        "--unit=" + unit,
        "--property=RuntimeMaxSec=3600",
        "--property=StandardOutput=null",
        "--property=StandardError=null",
        "--",
        *argv,
    )
    return f"Pi job scheduled as {unit}. Use the Pi console for its exit status."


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
    if name == "host_command":
        require(
            (ETC / "host-admin.enabled").is_file(), "Host shell approval is disabled."
        )
        require(
            all(value.isprintable() for value in a.values()),
            "Use a single printable line.",
        )
        plan = {"action": "host_command", **a}
        result = {"approval": plan, "summary": plan}
    else:
        result = worker(name, a)
    if isinstance(result, dict) and "approval" in result:
        owner = conf()["owner"]
        preview = json.dumps(result["summary"], ensure_ascii=True, indent=2)
        require(len(preview) < 3200, "Preview too long. Review locally.")
        with closing(db(STATE)) as con:
            key = ticket(con, "approval", result["approval"], owner)
        send(
            "Owner approval required on this Pi. Review the exact operation below. It can change data, quality or availability.\n"
            + preview
            + "\nValid for ten minutes, once only.\n/approve "
            + key
            + "\n/deny "
            + key
        )
        return {
            "pending": "Owner must respond to the separate Telegram approval. No change yet."
        }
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


def approve(owner, key, yes):
    with closing(db(STATE)) as con:
        plan = take(con, key, "approval", owner)
    if not yes:
        return "Cancelled."
    if plan["action"] in ("cleanup", "grab"):
        return worker("approved", plan)
    if plan["action"] == "host_command":
        require(
            (ETC / "host-admin.enabled").is_file(), "Host shell approval is disabled."
        )
        return schedule_host_job(
            "/bin/bash", "--noprofile", "--norc", "-c", plan["command"]
        )
    return administer(plan)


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


def handle(msg, owner):
    if not allowed(msg, owner):
        return
    text = msg["text"].strip()
    cmd, _, arg = text.partition(" ")
    if cmd in ("/approve", "/deny"):
        reply = approve(owner, arg.strip(), cmd == "/approve")
    elif cmd in ("/kindle", "/resend"):
        reply = kindle(arg.strip(), cmd == "/resend")
    elif cmd == "/health":
        reply = health()
    elif cmd.startswith("/"):
        reply = "Ask for media or Pi status. Commands: /health, /kindle Author/Book.epub, /approve ID, /deny ID. Use /resend only after checking delivery."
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
    send(reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False))


def poll():
    cfg = conf()
    owner = cfg["owner"]
    require(re.fullmatch("[1-9][0-9]+", owner), "Set a numeric Telegram owner.")
    offset = BASE / "offset"
    while True:
        try:
            for update in telegram(
                "getUpdates",
                offset=int(offset.read_text()) if offset.exists() else 0,
                timeout=30,
                allowed_updates=["message"],
            ):
                # Persist before execution. Never replay a possibly successful action.
                tmp = offset.with_suffix(".tmp")
                tmp.write_text(str(update["update_id"] + 1))
                tmp.replace(offset)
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
    SOCKET.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
        os.chown(SOCKET, 0, 11002)
        os.chmod(SOCKET, 0o660)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        if (ETC / "telegram.json").exists():
            poll()
        else:
            threading.Event().wait()
