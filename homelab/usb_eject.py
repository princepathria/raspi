"""Mount or eject only the enrolled single-partition USB archive from the owner chat."""
import json
from pathlib import Path
import subprocess

from common import ETC, Refuse, check_mount, http, require
from media import settings

STATE = Path("/run/homelab-archive.mounts")
ROOTS = {"/srv/archive", *("/srv/homelab-archive/" + folder
                         for folder in ("movies", "tv", "music", "books"))}
SUCCESS = "USB archive unmounted. Safe to unplug now. The SD card is still online."


def output(*args, timeout=10):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=timeout).strip()


def partition(disks, uuid):
    matches = [(disk, part) for disk in disks for part in disk.get("children", [])
               if part.get("uuid") == uuid]
    require(len(matches) == 1, "Cannot identify one connected USB archive.")
    disk, part = matches[0]
    require(disk["tran"] == "usb" and disk["type"] == "disk" and part["type"] == "part"
            and len(disk["children"]) == 1 and not disk.get("mountpoints") and not part.get("children"),
            "Unexpected USB layout. Check the drive on the Pi.")
    require(set(part["mountpoints"]) <= ROOTS, "The drive is also mounted elsewhere.")
    return part


def inspect(uuid):
    devices = json.loads(output("lsblk", "-J", "-o", "NAME,TYPE,TRAN,UUID,MAJ:MIN,MOUNTPOINTS"))
    return partition(devices["blockdevices"], uuid)


def jellyfin_pid():
    pid = int(output("docker", "inspect", "-f", "{{.State.Pid}}", "homelab-jellyfin-1"))
    require(pid > 1, "Cannot verify Jellyfin mounts.")
    return pid


def verify_clear(device):
    for namespace in (1, jellyfin_pid()):
        mounts = Path(f"/proc/{namespace}/mountinfo").read_text().splitlines()
        require(mounts and all(line.split()[2] != device for line in mounts),
                "The USB archive is still mounted.")


def enrolled():
    check_mount()
    require((ETC / "media.fsroot").read_text().strip() == "/var/lib/homelab/system-media",
            "Requires SD primary storage.")
    uuid = (ETC / "archive.uuid").read_text().strip()
    require(uuid, "No USB archive enrolled.")
    return uuid, inspect(uuid)


def verify_read_only(device, namespace, expected):
    rows = [line.split() for line in Path(f"/proc/{namespace}/mountinfo").read_text().splitlines()]
    visible = [row for row in rows if row[2] == device or row[4] in expected]
    require(len(visible) == len(expected) and {row[4] for row in visible} == expected
            and all(row[2] == device and "ro" in row[5].split(",") for row in visible),
            "Cannot verify read-only USB access. Check the archive mounts.")


def mount():
    try:
        uuid, part = enrolled()
        device = part["maj:min"]
        already = bool(part["mountpoints"])
        if not already:
            require(not STATE.exists(), "Previous removal incomplete. Retry /eject first.")
            # The host service validates the UUID, mounts read-only and requests a scan.
            output("/opt/homelab/archive.sh", "attach", timeout=90)
        after = inspect(uuid)
        require(after["maj:min"] == device and set(after["mountpoints"]) == ROOTS
                and STATE.read_text().strip() == device, "Incomplete USB mount. Check the archive service.")
        verify_read_only(device, 1, ROOTS)
        verify_read_only(device, jellyfin_pid(),
                         {"/archive/" + Path(path).name for path in ROOTS if path != "/srv/archive"})
        check_mount()
        if already:
            return "USB archive is already mounted read-only in Jellyfin."
        return "USB archive mounted read-only. Jellyfin scan requested. SD storage remains primary."
    except Refuse as exc:
        return str(exc)
    except subprocess.TimeoutExpired:
        return "Mount still pending. Wait a minute and retry /mount to check."
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return "Could not verify the USB mount. Check the drive and Jellyfin, then retry /mount."


def eject():
    try:
        uuid, part = enrolled()
        device = part["maj:min"]
        if part["mountpoints"] or STATE.exists():
            require(STATE.read_text().strip() == device, "Archive device changed.")
            cfg = settings()
            sessions = http("http://127.0.0.1:8096/Sessions", headers={
                "Authorization": 'MediaBrowser Token="' + cfg["jellyfin_key"] + '"'}, timeout=5)
            require(isinstance(sessions, list) and not any(s.get("NowPlayingItem") for s in sessions),
                    "Stop Jellyfin playback, including paused streams, then retry /eject.")
            # Run the existing detach helper in the host mount namespace.
            output("systemd-run", "--quiet", "--wait", "--collect", "--unit=homelab-usb-eject",
                   "/opt/homelab/archive.sh", "detach", timeout=90)
        after = inspect(uuid)
        require(after["maj:min"] == device and not after["mountpoints"] and not STATE.exists(),
                "The USB mount changed. Retry /eject.")
        verify_clear(device)
        check_mount()
        return SUCCESS
    except Refuse as exc:
        return "Do not unplug. " + str(exc)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return "Do not unplug. Could not verify safe removal. Close files and retry /eject."
