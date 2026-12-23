"""Fresh-host installer. Invoked by the desktop launcher over a verified SSH connection."""

from base64 import b64encode
import fcntl
from hashlib import pbkdf2_hmac
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4

from common import BASE, ETC, PORTS, SYSTEM_RESERVE, check_mount, http, require, safe_error
from configure import keys, roots
from jellyfin_libraries import ensure_libraries, prepare_watch_roots
from link import downloads, indexers, torznab
from media import KINDS, api, qb, settings
from publish_lan import ensure_private_api, lan_socket
from service import STACK, ready
from setup import account, kindle, save, telegram

INSTALL = Path("/opt/homelab")
PROFILE = ETC / "profile.json"
STATE = ETC / "provision.json"
LOGINS = ETC / "app-logins.json"
MEDIA = Path("/srv/media")
APPS = {folder: (app, version) for app, version, _, folder in KINDS.values()}
SOURCE = Path(__file__).resolve().parent
HA_PORT = 8123
HA_CONFIG = Path("/var/lib/home-assistant")
HA_COMPOSE = "home-assistant.yaml"
PROXY = "/usr/lib/systemd/systemd-socket-proxyd"


def run(*args):
    subprocess.run(args, check=True)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def store(path, obj, uid=0):
    save(path, json.dumps(obj, indent=2) + "\n", uid)


def confirm(prompt):
    return input(prompt + " [y/N] ").strip().lower() in ("y", "yes")


def preflight():
    release = Path("/etc/os-release").read_text().replace('"', "").splitlines()
    require("VERSION_CODENAME=trixie" in release and output("dpkg", "--print-architecture") == "arm64",
            "Use a 64-bit Trixie Lite installation.")
    require(PROFILE.exists() or not any(p.exists() for p in (ETC, BASE, INSTALL)),
            "Existing homelab detected. Use the maintenance runbook to back up and review it before migration.")


def deploy_source(path):
    target = INSTALL / path.name
    with path.open("rb") as source:
        with tempfile.NamedTemporaryFile(dir=INSTALL, delete=False) as temporary:
            shutil.copyfileobj(source, temporary)
            os.fchmod(temporary.fileno(), 0o755 if path.suffix == ".sh" or path.name == "stack" else 0o644)
        os.replace(temporary.name, target)


def deploy_sources():
    INSTALL.mkdir(mode=0o755, exist_ok=True)
    for path in SOURCE.iterdir():
        if path.is_file() and path.name != "profile.json":
            deploy_source(path)
    bridge = INSTALL / "bridge"
    (bridge / "socket").mkdir(mode=0o755, parents=True, exist_ok=True)
    bridge.chmod(0o755)
    (bridge / "socket").chmod(0o755)
    shutil.copyfile(INSTALL / "mcp_client.py", bridge / "client.py")
    (bridge / "client.py").chmod(0o644)


def mount_source():
    result = subprocess.run(
        ["findmnt", "-n", "-o", "UUID,FSROOT", "-M", str(MEDIA)],
        text=True, capture_output=True,
    )
    return result.stdout.split()


def usb_devices():
    devices = json.loads(output("lsblk", "-J", "-p", "-o",
                                "NAME,TYPE,TRAN,SIZE,MODEL,FSTYPE,UUID,MOUNTPOINTS"))["blockdevices"]
    return [
        (disk, part) for disk in devices
        if disk["type"] == "disk" and disk["tran"] == "usb"
        and all(not any(item.get("mountpoints") or []) for item in [disk, *disk.get("children", [])])
        for part in disk.get("children", [])
        if part["type"] == "part" and not part.get("children") and part["uuid"]
        and part["fstype"] in ("ext4", "vfat")
    ]


def storage_plan(mode, state):
    if "storage" in state:
        return state["storage"]
    if mode == "system":
        source = BASE / "system-media"
        uuid = output("findmnt", "-n", "-o", "UUID", "-T", str(ETC))
        require(uuid, "System disk must have a filesystem UUID.")
        plan = dict(source=str(source), uuid=uuid, fsroot=str(source), format=False)
    else:
        candidates = usb_devices()
        require(candidates, "Attach an unmounted USB partition with ext4 or FAT and rerun setup.")
        for _, part in candidates:
            disk = next(d for d, p in candidates if p is part)
            print(part["name"], disk["model"], part["size"], part["fstype"], part["uuid"])
        selected = input("USB partition to use: ").strip()
        part = next((p for _, p in candidates if p["name"] == selected), None)
        require(part is not None, "Choose one of the listed USB partitions.")
        formatting = part["fstype"] != "ext4"
        if formatting:
            print(f"Formatting {selected} will erase its contents. Make a backup first.")
            answer = input(f"Type ERASE-{part['uuid']} to confirm: ")
            require(answer == "ERASE-" + part["uuid"], "USB formatting cancelled.")
        uuid = str(uuid4()) if formatting else part["uuid"]
        plan = dict(source="UUID=" + uuid, uuid=uuid, fsroot="/", format=formatting,
                    device=selected, original=part["uuid"])
    state["storage"] = plan
    store(STATE, state)
    return plan


def setup_storage(mode, state):
    plan = storage_plan(mode, state)
    expected = [plan["uuid"], plan["fsroot"]]
    current = mount_source()
    require(not current or current == expected, "Unexpected media mount. Review it before retrying.")
    MEDIA.mkdir(mode=0o755, exist_ok=True)
    if not current:
        require(not any(MEDIA.iterdir()), "The unmounted media directory contains files.")
    fstab = Path("/etc/fstab")
    contents = fstab.read_text()
    options = ("none bind,nofail 0 0" if mode == "system" else
               "ext4 defaults,nofail,nodev,nosuid,noexec,x-systemd.device-timeout=8s 0 2")
    entry = f"{plan['source']} {MEDIA} {options}"
    existing = [line.split() for line in contents.splitlines() if not line.lstrip().startswith("#")]
    matching = [fields for fields in existing if len(fields) > 1 and fields[1] == str(MEDIA)]
    require(not matching or matching == [entry.split()], "Conflicting /srv/media entry in fstab.")
    if mode == "system":
        source = Path(plan["source"])
        require(not source.is_symlink(), "System media directory cannot be a symbolic link.")
        source.mkdir(mode=0o755, parents=True, exist_ok=True)
        require(shutil.disk_usage(source).free >= 5 * 1024**3 or bool(state.get("media")),
                "System-disk media needs at least 5 GiB free before installation.")
    if plan["format"] and not Path("/dev/disk/by-uuid", plan["uuid"]).exists():
        part = next((p for _, p in usb_devices() if p["uuid"] == plan["original"]), None)
        require(part and part["fstype"] == "vfat", "The confirmed USB partition could not be found.")
        run("mkfs.ext4", "-U", plan["uuid"], "-m", "1", "-L", "MEDIA", part["name"])
        run("udevadm", "settle")
    if not matching:
        with tempfile.NamedTemporaryFile(mode="w", dir=fstab.parent, delete=False) as tmp:
            tmp.write(contents.rstrip("\n") + "\n" + entry + "\n")
            os.fchmod(tmp.fileno(), fstab.stat().st_mode & 0o777)
        os.replace(tmp.name, fstab)
    run("systemctl", "daemon-reload")
    if not current:
        run("systemctl", "start", "srv-media.mount")
    require(mount_source() == expected, "Media mount verification failed.")
    save(ETC / "media.fsroot", plan["fsroot"] + "\n")
    os.chmod(ETC / "media.fsroot", 0o644)


def logins(apps):
    entries = read(LOGINS, {})
    for app in apps:
        if app not in entries:
            entries[app] = dict(username="admin", password=secrets.token_urlsafe(24))
    store(LOGINS, entries)
    return entries


def start_service(app):
    run("python3", str(INSTALL / "service.py"), app)


def seed_qb_login(credentials):
    path = BASE / "qbittorrent/qBittorrent/qBittorrent.conf"
    contents = path.read_text()
    if r"WebUI\Password_PBKDF2=" in contents:
        return
    salt = secrets.token_bytes(16)
    digest = pbkdf2_hmac("sha512", credentials["password"].encode(), salt, 100_000)
    password_hash = ":".join(b64encode(value).decode("ascii") for value in (salt, digest))
    prefs = (
        "[Preferences]\n"
        r"WebUI\Username=" + credentials["username"] + "\n"
        r"WebUI\Password_PBKDF2=@ByteArray(" + password_hash + ")\n"
        r"WebUI\LocalHostAuth=true" + "\n"
        r"WebUI\AuthSubnetWhitelistEnabled=false" + "\n"
    )
    require("[Preferences]\n" in contents, "The qBittorrent configuration is incomplete.")
    save(path, contents.replace("[Preferences]\n", prefs, 1), 11001)


def qb_login(credentials):
    qb(credentials)("app/version")
    ensure_private_api("http://127.0.0.1:8080/api/v2/app/version")


def arr_login(app, version, credentials):
    from urllib.parse import urlencode
    base = f"http://127.0.0.1:{PORTS[app]}"
    host = api(app, "config/host")
    if host["authenticationMethod"].lower() != "forms" or host["authenticationRequired"].lower() != "enabled":
        host.update(authenticationMethod="forms", authenticationRequired="enabled",
                    passwordConfirmation=credentials["password"], **credentials)
        api(app, "config/host", body=host, method="PUT")
        run(STACK, "restart", app)
        for _ in range(90):
            if ready(app):
                break
            time.sleep(2)
    ensure_private_api(f"{base}/api/v{version}/system/status")
    try:
        http(base + "/login", urlencode(credentials).encode())
    except HTTPError as exc:
        # ASP.NET Forms redirects successful logins and failures differently.
        location = exc.headers.get("Location", "")
        cookie = exc.headers.get("Set-Cookie", "")
        require(exc.code in (302, 303) and "login" not in location.lower() and bool(cookie),
                f"{app} did not accept the generated login.")
    else:
        raise RuntimeError(f"{app} did not redirect after login")


def jellyfin(credentials, profile):
    base = "http://127.0.0.1:8096"
    headers = {"Authorization": 'MediaBrowser Client="Homelab Setup", Device="Pi", DeviceId="homelab-setup", Version="1.0"'}
    if not http(base + "/System/Info/Public")["StartupWizardCompleted"]:
        http(base + "/Startup/User", headers=headers)
        http(base + "/Startup/User", dict(Name=credentials["username"], Password=credentials["password"]), headers)
        http(base + "/Startup/RemoteAccess", dict(EnableRemoteAccess=True, EnableAutomaticPortMapping=False), headers)
        http(base + "/Startup/Complete", b"", headers)
    login = http(base + "/Users/AuthenticateByName",
                 dict(Username=credentials["username"], Pw=credentials["password"]), headers)
    headers["Authorization"] += ', Token="' + login["AccessToken"] + '"'
    prepare_watch_roots(profile["media"])
    ensure_libraries(base, headers, profile["media"])
    if set(profile["media"]) & {"movies", "tv"}:
        http(base + "/Library/Refresh", b"", headers)
    if profile["audio"] or profile["subtitles"]:
        user = login["User"]
        configuration = user["Configuration"]
        if profile["audio"] == "original":
            configuration["AudioLanguagePreference"] = ""
            configuration["PlayDefaultAudioTrack"] = True
        elif profile["audio"]:
            configuration["AudioLanguagePreference"] = profile["audio"]
            configuration["PlayDefaultAudioTrack"] = False
        if profile["subtitles"]:
            configuration["SubtitleLanguagePreference"] = profile["subtitles"]
        http(f"{base}/Users/{user['Id']}/Configuration", configuration, headers)
    ensure_private_api(base + "/Library/VirtualFolders")
    http(base + "/Sessions/Logout", b"", headers)


def onboard_media(profile, state):
    setup_storage(profile["storage"], state)
    run(str(INSTALL / "init.sh"), "media")
    apps = ["qbittorrent", "prowlarr", *(APPS[x][0] for x in profile["media"]), "jellyfin"]
    accounts = logins(apps)
    seed_qb_login(accounts["qbittorrent"])
    for app in apps:
        print(f"Starting {app}", flush=True)
        start_service(app)
    keys()
    qb_login(accounts["qbittorrent"])
    config = settings()
    config["qb"] = accounts["qbittorrent"]
    store(ETC / "media.json", config, 11001)
    for app, version in [("prowlarr", 1), *(APPS[x] for x in profile["media"])]:
        arr_login(app, version, accounts[app])
    # Chaptarr can replace its bootstrap API key when the first login is set.
    keys()
    roots(profile, strict=True)
    downloads(verify=True)
    indexers(profile["indexers"])
    torznab()
    jellyfin(accounts["jellyfin"], profile)
    state["media"] = apps
    store(STATE, state)


def tailscale_install(profile):
    env = dict(os.environ, TAILSCALE_HOSTNAME=output("hostname", "-s"),
               TAILSCALE_ADVERTISE_ROUTES=",".join(profile["routes"]),
               TAILSCALE_EXIT_NODE=str(profile["exit_node"]).lower())
    subprocess.run(["bash", str(INSTALL / "install-tailscale.sh")], env=env, check=True)


def addresses(profile):
    found = []
    if "lan" in profile["access"]:
        routes = json.loads(output("ip", "-j", "-4", "route", "get", "1.1.1.1"))
        addr, device = routes[0]["prefsrc"], routes[0]["dev"]
        require(ipaddress.IPv4Address(addr).is_private and device != "tailscale0",
                "Could not identify a private LAN address.")
        found.append(("lan", addr, device))
    if "tailnet" in profile["access"]:
        found.append(("tailnet", str(ipaddress.IPv4Address(output("tailscale", "ip", "-4"))), "tailscale0"))
    return found


def tailnet_socket(addr, port):
    # Start on interface appearance, including after daemon restarts. A normal
    # socket runs before sockets.target, which tailscaled itself needs.
    return (
        "[Unit]\nDefaultDependencies=no\nAfter=sysinit.target\n"
        "Conflicts=shutdown.target\nBefore=shutdown.target\n"
        f"[Socket]\nListenStream={addr}:{port}\nBindToDevice=tailscale0\n"
        "FreeBind=yes\n[Install]\nWantedBy=sys-subsystem-net-devices-tailscale0.device\n"
    )


def publish(profile, apps, state, ports=PORTS, append=False):
    hosts = addresses(profile)
    prior = state.get("listeners", [])
    names = []
    for network, addr, interface in hosts:
        for app in apps:
            port = ports[app]
            name = f"homelab-access-{network}-{port}"
            unit_dir = Path("/etc/systemd/system")
            service = (
                f"[Service]\nExecStart={PROXY} --exit-idle-time=5min 127.0.0.1:{port}\n"
                "DynamicUser=yes\nNoNewPrivileges=yes\n"
            )
            socket = lan_socket(app, addr, interface, port) if network == "lan" else tailnet_socket(addr, port)
            if network == "tailnet":
                # Remove the old early-boot link when upgrading existing installs.
                (unit_dir / "sockets.target.wants" / f"{name}.socket").unlink(missing_ok=True)
            for suffix, definition in (("service", service), ("socket", socket)):
                path = unit_dir / f"{name}.{suffix}"
                if path.exists() and path.read_text() != definition and name + ".socket" in prior:
                    run("systemctl", "stop", name + ".socket")
                    run("systemctl", "stop", name + ".service")
                save(path, definition)
                path.chmod(0o644)
            names.append(name + ".socket")
    run("systemctl", "daemon-reload")
    if names:
        run("systemctl", "enable", "--now", *names)
    urls = {app: [f"http://{addr}:{ports[app]}" for _, addr, _ in hosts] for app in apps}
    state["listeners"] = sorted(set(prior + names)) if append else names
    state["urls"] = {**state.get("urls", {}), **urls} if append else urls
    store(STATE, state)


def home_assistant_ready():
    try:
        with urlopen(f"http://127.0.0.1:{HA_PORT}/", timeout=3) as response:
            return response.status == 200
    except OSError:
        return False


def wait_for_home_assistant():
    for _ in range(90):
        if home_assistant_ready():
            return
        time.sleep(2)
    raise ValueError("Home Assistant did not answer on loopback. See the recovery runbook.")


def confirm_home_assistant_http(compose):
    # Home Assistant 2026.12 imports YAML into a five-minute trial. Confirm
    # the installer-generated settings before publishing either socket.
    path = HA_CONFIG / ".storage" / "http"
    settings = read(path, {})
    data = settings.get("data", {})
    stable = data.get("stable", {})
    if stable.get("server_host") == ["127.0.0.1"] and stable.get("server_port") == HA_PORT:
        return
    pending = data.get("pending") or {}
    require(settings.get("key") == "http" and settings.get("version") == 3
            and data.get("yaml_migration_done") and not stable.get("server_host")
            and pending.get("server_host") == ["127.0.0.1"]
            and pending.get("server_port") == HA_PORT and pending.get("error") in (None, "not_promoted"),
            "Home Assistant did not import the expected HTTP settings. Review the service runbook.")
    run(*compose, "stop", "home-assistant")
    try:
        require(read(path) == settings, "Home Assistant HTTP settings changed during shutdown.")
        data["stable"] = {**pending, "error": None, "error_message": None}
        data["pending"] = None
        save(path, json.dumps(settings, indent=2) + "\n")
    finally:
        run(*compose, "start", "home-assistant")
    wait_for_home_assistant()


def install_home_assistant(profile, state):
    # Keep Home Assistant in a separate Compose project to scope all Docker operations.
    hosts = addresses(profile)
    lan = next((addr for network, addr, _ in hosts if network == "lan"), None)
    require(lan, "Home Assistant requires LAN access for HomeKit Bridge.")
    require(shutil.disk_usage(HA_CONFIG.parent).free >= SYSTEM_RESERVE + 4 * 1024**3,
            "Home Assistant needs 4 GiB of free space above the system reserve.")
    compose_file = INSTALL / HA_COMPOSE
    compose = ("docker", "compose", "-p", "homelab-home-assistant", "-f", str(compose_file))
    if not state.get("home_assistant"):
        ports = output("ss", "-H", "-ltn", "( sport = :8123 or sport = :21063 )")
        owned = compose_file.exists() and output(*compose, "ps", "-q", "home-assistant")
        require(not ports or owned, "Home Assistant or HomeKit Bridge port already in use.")
    INSTALL.mkdir(mode=0o755, exist_ok=True)
    HA_CONFIG.mkdir(mode=0o700, exist_ok=True)
    configuration = HA_CONFIG / "configuration.yaml"
    seed = f"""default_config:
http:
  server_host: 127.0.0.1
homekit:
  name: Home Assistant Bridge
  ip_address: {lan}
  advertise_ip: {lan}
  filter:
    include_entities:
      - demo.demo
"""
    if not configuration.exists():
        save(configuration, seed)
    save(compose_file, (SOURCE / HA_COMPOSE).read_text())
    run(*compose, "config", "--quiet")
    run(*compose, "up", "-d")
    wait_for_home_assistant()
    if not state.get("home_assistant") and configuration.read_text() == seed:
        confirm_home_assistant_http(compose)
    publish(profile, ["home-assistant"], state, {"home-assistant": HA_PORT}, append=True)
    state["home_assistant"] = True
    store(STATE, state)


def add_home_assistant():
    preflight()
    require(PROFILE.is_file(), "No saved homelab profile. Use the fresh install wizard.")
    require(shutil.which("docker"), "Install Docker using the homelab runbook first.")
    profile = read(PROFILE)
    backup = Path(tempfile.mkdtemp(prefix="homelab-home-assistant.", dir="/var/backups"))
    units = Path("/etc/systemd/system")
    programs = ("provision.py", "publish_lan.py")
    paths = [PROFILE, STATE, INSTALL / HA_COMPOSE, *(INSTALL / name for name in programs)]
    paths.extend(units.glob("homelab-access-*-8123.*"))
    for path in paths:
        if path.is_file():
            destination = backup / path.relative_to("/")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            info = path.stat()
            os.chown(destination, info.st_uid, info.st_gid)
            require(destination.read_bytes() == path.read_bytes(), "Could not verify backup.")
    print(f"Verified private backup at {backup}", flush=True)
    install_home_assistant(profile, read(STATE, {}))
    for name in programs:
        deploy_source(SOURCE / name)
    store(PROFILE, {**profile, "home_assistant": True})
    os.chown(PROFILE, 0, 11001)
    PROFILE.chmod(0o640)
    status()


def install():
    preflight()
    profile = read(SOURCE / "profile.json")
    require(Path("/usr/share/zoneinfo", profile["timezone"]).is_file(), "Timezone is not installed on the Pi.")
    saved_profile = read(PROFILE, profile)
    require({"home_assistant": False, **saved_profile} == {"home_assistant": False, **profile},
            "Selections differ from the saved install. Rerun with the original choices to resume.")
    ETC.mkdir(mode=0o755, exist_ok=True)
    store(PROFILE, profile)
    os.chown(PROFILE, 0, 11001)
    PROFILE.chmod(0o640)
    state = read(STATE, {})
    deploy_sources()
    os.chdir(INSTALL)
    os.environ.setdefault("COMPOSE_PROGRESS", "plain")
    run("apt-get", "update")
    run("apt-get", "install", "-y", "--no-install-recommends",
        "ca-certificates", "curl", "gnupg", "openssl", "e2fsprogs")
    if profile["tailscale"] and (
        not state.get("tailscale") or not shutil.which("tailscale")
        or subprocess.run(["tailscale", "ip", "-4"], capture_output=True).returncode
    ):
        tailscale_install(profile)
        state["tailscale"] = True
        store(STATE, state)
    if profile["media"] or profile["hermes"] or profile.get("home_assistant"):
        run(str(INSTALL / "install-docker.sh"))
    if profile["media"]:
        save(ETC / "compose.env", "HOMELAB_TZ=" + profile["timezone"] + "\n")
        onboard_media(profile, state)
        run(str(INSTALL / "install-units.sh"), "media")
        if profile["storage"] == "system":
            install_space_guard()
        publish(profile, state["media"], state)
    if profile["hermes"]:
        soul = BASE / "hermes" / "SOUL.md"
        first_start = not soul.exists()
        run(str(INSTALL / "init.sh"))
        if first_start:
            preferences = {key: profile[key] for key in
                           ("quality", "fallback", "formats", "audio", "subtitles", "devices")
                           if profile[key] is not None}
            save(soul, soul.read_text() + "\nOwner playback preferences:\n" +
                 json.dumps(preferences, indent=2) + "\n", 11002)
        start_service("hermes")
        run(str(INSTALL / "install-units.sh"), "hermes")
        state["hermes"] = True
        store(STATE, state)
        if confirm("Open Hermes model/provider sign-in now?"):
            print("Open the provider sign-in link here on your computer if prompted.")
            account()
        if confirm("Configure a private Telegram bot now?"):
            telegram()
        if "books" in profile["media"] and (ETC / "telegram.json").exists() and confirm("Enable Send to Kindle?"):
            kindle()
    if profile.get("home_assistant"):
        install_home_assistant(profile, state)
    status()


def space_guard():
    check_mount()
    if shutil.disk_usage(MEDIA).free > SYSTEM_RESERVE * 2:
        return
    client = qb()
    if client("torrents/info", filter="running"):
        client("torrents/stop", hashes="all")
        print("Paused qBittorrent at the system media free-space threshold.", flush=True)


def guard_service():
    # Numeric container IDs have no host passwd entry. Drop privileges before Python.
    return (
        "[Unit]\nDescription=Protect the system disk from torrent growth\n"
        "After=homelab-media.service\nConditionPathIsMountPoint=/srv/media\n"
        "[Service]\nType=oneshot\nUMask=0077\nNoNewPrivileges=yes\n"
        "ExecStart=/usr/bin/setpriv --reuid=11001 --regid=11001 --clear-groups "
        "/usr/bin/python3 -B /opt/homelab/provision.py space-guard\n"
    )


def install_space_guard():
    check_mount()
    for directory in (INSTALL, MEDIA):
        # umask 077 leaves these root-only on fresh installations.
        require(not directory.is_symlink() and directory.stat().st_uid == 0,
                "Expected root-owned installer and media directories.")
        if directory.stat().st_mode & 0o777 in (0o700, 0o710):
            os.chown(directory, 0, 11001)
            directory.chmod(0o750 if directory == INSTALL else 0o710)
    units = Path("/etc/systemd/system")
    definitions = {
        "service": guard_service(),
        "timer": (
            "[Unit]\nDescription=Check system media free space\n"
            "[Timer]\nOnBootSec=30s\nOnUnitActiveSec=20s\nAccuracySec=5s\n"
            "[Install]\nWantedBy=timers.target\n"
        ),
    }
    for extension, definition in definitions.items():
        unit = units / f"homelab-space-guard.{extension}"
        save(unit, definition)
        unit.chmod(0o644)
    run("systemctl", "daemon-reload")
    run("systemctl", "enable", "--now", "homelab-space-guard.timer")


def status():
    state = read(STATE, {})
    selected = read(PROFILE, {})
    folders = selected.get("media", [])
    apps = ["jellyfin", "qbittorrent", "prowlarr", *(APPS[x][0] for x in folders)] if folders else []
    if selected.get("hermes"):
        apps.append("hermes")
    online = False
    if selected.get("tailscale") and shutil.which("tailscale"):
        online = subprocess.run(
            ["tailscale", "ip", "-4"], check=False, capture_output=True
        ).returncode == 0
    health = {app: ready(app) for app in apps}
    if selected.get("home_assistant"):
        health["home-assistant"] = home_assistant_ready()
    result = dict(services=health, urls=state.get("urls", {}),
                  tailscale=bool(online),
                  telegram=(ETC / "telegram.json").exists())
    print(json.dumps(result, indent=2), flush=True)


def main():
    os.umask(0o077)
    require(len(sys.argv) == 2, "Choose install, add-home-assistant, status or credentials.")
    action = sys.argv[1]
    if action == "space-guard":
        space_guard()
        return
    require(os.geteuid() == 0, "Pi provisioning requires sudo.")
    if action == "status":
        status()
    elif action == "credentials":
        require(sys.stdout.isatty(), "Read credentials in a private interactive terminal.")
        print(json.dumps(read(LOGINS, {}), indent=2))
    elif action in ("install", "add-home-assistant"):
        with open("/run/homelab-provision.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            (install if action == "install" else add_home_assistant)()
    else:
        raise ValueError("Unknown action.")


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        sys.exit(safe_error(exc))
