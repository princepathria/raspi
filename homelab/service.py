"""Start only reviewed services, checking the mount, card budget and readiness."""

import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from shutil import disk_usage

from common import ETC, PORTS, Refuse, check_mount, require

STACK = str(Path(__file__).resolve().with_name("stack"))
LOCK = dict(
    line.split("=", 1)
    for line in Path(STACK).with_name("images.lock").read_text().splitlines()
)
# Conservative per-pull headroom, including temporary layers. Stop before filling root.
BUDGET = dict(
    hermes=4800,
    jellyfin=1700,
    chaptarr=1400,
    qbittorrent=450,
    prowlarr=400,
    radarr=440,
    sonarr=440,
    lidarr=550,
)


def run(*args):
    return subprocess.check_output(args, text=True, timeout=1800).strip()


def ready(name):
    if name == "hermes":
        url = "http://127.0.0.1:18642/health"
    else:
        bind = "127.0.0.1"
        if name == "jellyfin" and (ETC / "compose.env").exists():
            bind = (ETC / "compose.env").read_text().strip().split("=", 1)[1]
        url = f"http://{bind}:{PORTS[name]}/" + (
            "health" if name == "jellyfin" else "" if name == "qbittorrent" else "ping"
        )
    try:
        with urllib.request.urlopen(url, timeout=4) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        return e.code in (401, 403) and name in ("hermes", "qbittorrent")
    except OSError:
        return False


def start(name, pull=True):
    require(name in BUDGET, "Unknown service")
    if name != "hermes":
        check_mount()
    image = LOCK[name.upper() + "_IMAGE"]
    present = (
        subprocess.run(
            ["docker", "image", "inspect", image],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )
    free = disk_usage("/").free // 1048576
    needed = (1024 if present and not pull else 2048) + (0 if present else BUDGET[name])
    require(
        free >= needed,
        f"{name} paused. Root has {free} MiB, needs {needed} MiB including a 2 GiB reserve.",
    )
    if not present:
        require(pull, "Image missing. Restore the pinned image before boot.")
        subprocess.run(
            ["docker", "pull", "--quiet", "--platform", "linux/arm64", image],
            check=True,
            timeout=2700,
        )
    require(
        disk_usage("/").free > (2048 if pull else 1024) * 1048576,
        "System storage reserve reached. Upgrade card.",
    )
    run(STACK, "up", "-d", "--no-deps", "--pull", "never", name)
    for _ in range(90):
        if ready(name):
            print(
                name,
                "ready, root MiB free",
                disk_usage("/").free // 1048576,
                flush=True,
            )
            return
        time.sleep(2)
    raise Refuse(name + " failed its readiness probe. Inspect local logs.")


if __name__ == "__main__":
    import fcntl

    with open("/run/homelab.deploy.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name in sys.argv[1:]:
            try:
                start(name, os.getenv("BOOT") != "1")
                if name != "hermes" and os.getenv("BOOT") != "1":
                    with (ETC / "enabled").open("a+") as f:
                        f.seek(0)
                        if name not in f.read().split():
                            print(name, file=f)
            except Refuse as e:
                sys.exit(str(e))
