# Pi media and Hermes runbook

For new installations start with the [desktop wizard](../README.md). This
runbook covers maintenance, backup and recovery, including systems installed
with the original scripts. Keep private settings on the host and retain
independent console access for recovery.

## Recovery before installation

On the Mac use umask 077 and a dated directory under ~/PiBackups. Stream a root tar archive over verified SSH containing /etc/fstab, /etc/apt, /etc/sysctl.d, /etc/systemd/system and /var/lib/tailscale/tailscaled.state. Verify with tar -tzf and record a SHA-256. Protect this archive like a login credential. Record forwarding policies and Tailscale status. Back up any wanted USB contents separately before authorising erasure.

To roll back, stop the new services first. Preserve the state directory and media. Unmount /srv/media only after all writers have stopped, restore the previous fstab entry and reload systemd. Formatting cannot be undone by the configuration backup. Disable Docker and its socket if newly installed and no other workloads need them. Remove only newly installed packages and Docker repository settings after review. Check both forwarding policies, SSH, Tailscale routes and exit-node access against the baseline. Restore individual files from a private extracted backup only when needed. Never start two machines with the same Tailscale identity.

## Manual recovery and legacy host setup

Run as root from this directory on the Pi. Run ./install-docker.sh for a clean host. It verifies the Docker signing fingerprint and keeps forwarding enabled. For a disposable, unmounted FAT USB partition, ./prepare-usb.sh DEVICE CURRENT_UUID ERASE-CURRENT_UUID explicitly destroys that partition. Check lsblk and back up first. For an existing ext4 drive, mount by UUID at /srv/media and preserve its contents.

## Deploy and verify

From this folder on the Mac, run `./sync.sh YOUR_SSH_ALIAS` to copy reviewed files to /opt/homelab on the Pi. It excludes private state. Use a trusted checkout because the host runs root-owned code. Review changes before syncing updates. For a new install run the following in a root shell on the Pi, one stage at a time.

```sh
cd /opt/homelab
./install-docker.sh
./init.sh
python3 service.py hermes
# After the USB is mounted and verified
./init.sh media
./install-units.sh
python3 service.py jellyfin qbittorrent prowlarr radarr sonarr lidarr chaptarr
./install-units.sh
python3 configure.py keys roots indexers feeds
./stack ps
```

The deployer checks the expected UUID, pulls one pinned ARM64 image at a time and probes its HTTP endpoint. It records only healthy media services in /etc/homelab/enabled. If a service fails, inspect its local logs, resolve the cause and resume with that name. The final unit installation activates the mount dependency for the deployed subset. Docker handles crash retries. The boot unit validates the mounted drive before starting media after reboot. Hermes can start independently. Check forwarding and Tailscale after Docker updates.

A 2 GiB system reserve and per-image headroom protect the small system card during installation. If blocked, take a verified backup, confirm a larger system card and migration window, then reinstall on the larger card or migrate the stopped system. Preserve the media UUID and never boot duplicate Tailscale identities. Recheck storage after updates. Runtime data can still grow. Disable large preview generation, automatic upgrades and unnecessary scans. Keep the cache under observation.

Docker images are pinned in images.lock. Review release notes and the output of `python3 images.py` before updating pins. Never redirect it over the current lock during resolution. Save the prior lock and matching state before upgrades. Use `python3 service.py NAME` to redeploy one reviewed image. Verify the HTTP response and a real operation.

## Private owner setup

For wizard installs, follow [Jellyfin key provisioning and account sign-in](../docs/rebuild.md#jellyfin-scans-and-ready-alerts). The manual media prompts below are for legacy or changed credentials.

Use a private interactive SSH terminal on the Pi. Never send tokens, device codes or passwords through chat. Each command below runs from /opt/homelab. Credentials remain outside the checkout. The Mac can be switched off after onboarding.

1. Run `sudo ./onboarding.sh account` to select a Hermes provider and model. Configure a fallback only if wanted. Verify the selected model with a harmless request.
2. Create a dedicated Telegram bot with BotFather. Disable group joining. Obtain your numeric user ID privately. Run `sudo ./onboarding.sh telegram`. Verify the displayed bot and owner before enabling polling. Only this bridge may poll that bot. Leave Hermes native Telegram disabled. Send /health and then ask Hermes for disk usage. The first checks the bridge and the second checks model and MCP access.
3. For Kindle, approve your sender in Amazon Personal Document Settings. Run `sudo ./onboarding.sh kindle` with the implicit-TLS SMTP details, app password, destination and provider size limit. Keep a local original. Send a permitted test book explicitly.
4. On the Mac run `./tunnel.sh YOUR_SSH_ALIAS` from the homelab folder. Keep that terminal open. Open the links below for installed services. Choose your own unique local passwords. Disable anonymous and external access. Leave administrative ports bound to loopback.
5. Finish the library and download settings below. Run `sudo ./onboarding.sh media` to enter your qBittorrent credentials, optionally supply a Jellyfin refresh API key and retain configured profiles or select missing profile IDs. It reads manager keys locally. Repeat after installing additional managers.
6. Run `sudo ./onboarding.sh link` to set download folders and categories, test known public sources and link working feeds. Only interactive searches are enabled. Re-run after adding sources or managers. Review skipped tests in the web UIs. Keep RSS and automatic searches disabled to preserve the storage limits.
7. Once Jellyfin authentication is complete run `sudo ./onboarding.sh publish` with the Pi's reserved LAN address. This recreates Jellyfin, briefly interrupting playback. Use http://PI-LAN-ADDRESS:8096 on the TV and through Tailscale's existing subnet route. Use only trusted LANs for this HTTP endpoint. Do not forward ports. The Jellyfin tunnel URL stops working after rebinding.

| Setup page on the Mac | Required settings |
| --- | --- |
| [Jellyfin](http://127.0.0.1:18096) | Create the administrator and normal viewer. Add Movies, Shows, Music and Books at /library/movies, /library/tv, /library/music and /library/books. Set original audio and English subtitles. Test Direct Play. |
| [qBittorrent](http://127.0.0.1:8080) | Read the temporary password privately with `sudo ./stack logs qbittorrent`. Change the admin login immediately. Leave authentication enabled and disable UPnP. Use /data/downloads and /data/downloads/incomplete. Never use the default /downloads directory. |
| [Prowlarr](http://127.0.0.1:19696) | Set authentication, including for local requests. Inspect public indexers after linking. Test searches by language and category. |
| [Radarr](http://127.0.0.1:17878) | Set authentication. Verify /data/library/movies. Allow 2160p and 1080p, prefer 2160p and disable upgrades. |
| [Sonarr](http://127.0.0.1:18989) | Set authentication. Verify /data/library/tv and the same quality policy. |
| [Lidarr](http://127.0.0.1:18686) | Set authentication. Verify /data/library/music and select album metadata and quality profiles. Disable catalogue monitoring. |
| [Chaptarr](http://127.0.0.1:18789) | Set authentication. Configure ebooks only at /data/library/books with EPUB and PDF enabled. Disable author-wide monitoring. |

Enable completed download handling and hardlinks in all managers. Keep seeding copies until deliberate cleanup. Test each root, client and feed. Avoid automatic searches, manual Web UI downloads and unmanaged writes that bypass the bridge's space checks. The 512 MiB media reserve accounts for reported outstanding torrent bytes and recent submissions. Unknown sizes are refused. A reported size is an estimate. Monitor actual space during downloads.

If you set a custom Allowed Hosts list in Prowlarr, include the exact hostname `prowlarr` so the managers can reach it over the Compose network. A feed test showing HTTP 400 “Invalid Hostname” while Prowlarr search works directly indicates a hostname mismatch. Keep the other entries and retest the feeds after saving.

The downloader-link step enables sequential mode in all four managers, including previously linked clients. It applies to new downloads they send. Early playback requires a player that can read the incomplete file and enough downloaded data to stay ahead. Jellyfin reads the finished library media.

If Radarr reports **Not enough free space**, verify the download is complete and that the source and library share the same filesystem. Radarr can require space for a full copy during its precheck. Keep that check enabled. For a verified single-file download, the media user can create a hardlink in the matching movie folder without consuming space for a second copy. Preserve the source, rescan the movie in Radarr, then run a Jellyfin library scan. Confirm Jellyfin has a Movies library at `/library/movies`. Movie cleanup removes the direct title folder only if empty. Jellyfin skips empty roots. When the last movie leaves the Movies root empty, the worker holds a temporary empty text file there during the scan and removes it afterward. Cleanup requests a scan with the configured API key in the MediaBrowser Authorization header. If HTTP 401 persists, verify the key and configured listener through media onboarding. A failed scan does not undo file deletion. Retry the scan only.

Before updating the worker, back up /opt/homelab/media.py with its permissions in a root-only backup directory. Install the updated file. Workers start per request. From /opt/homelab run `sudo setpriv --reuid=11001 --regid=11001 --clear-groups python3 -B -c 'import media; print(media.refresh_jellyfin())'`. Check the library scan finishes successfully and search Jellyfin for the removed title. To roll back, restore the backed-up worker.

## Operations and recovery

The host controller exposes a Unix socket to Hermes and a fixed set of operations. Media work runs as UID 11001. Hermes uses UID 11002 with its own Docker network, a private API key, no Docker socket and no media mount. Keep those IDs dedicated. Hermes uses its general tools inside the container. Routine Telegram administration uses the host controller, including service operations, non-removing package upgrades and reboot. Deployment uses the reviewed Compose configuration and pinned images. Hermes command approvals are off. Requested cleanup and release changes execute immediately. With the root-owned /etc/homelab/host-admin.enabled marker present, any client with access to the bridge can schedule arbitrary root commands without Telegram confirmation. This includes commands resulting from malicious tool output or a compromised agent. Remove the marker to block new shell jobs. Existing jobs continue.

Before upgrading, save a root-only copy of control.py, mcp_client.py, bridge/client.py and the active Hermes config.yaml and SOUL.md under /var/backups. Update both client copies and the controller together. For existing installations set approvals.mode to the quoted string "off" in /var/lib/homelab/hermes/config.yaml and remove obsolete Telegram confirmation instructions from SOUL.md. Restart homelab-control and the Hermes container. Verify the controller is active, the container is healthy and a harmless host command completes. To roll back, restore all five files with original ownership and permissions and restart both services. Discard stale approval tickets before returning to an older controller.

Use `sudo ./onboarding.sh status`, `sudo systemctl status homelab-control homelab-media` and local logs. Do not share raw logs. Before Telegram onboarding the control service accepts only MCP health checks. For an emergency stop use `sudo systemctl disable --now homelab-control`. Rotate exposed credentials. To pause media across boots, disable and stop homelab-media and stop any individually started media containers. Never delete volumes as part of ordinary rollback.

For an online snapshot run `./snapshot.sh YOUR_SSH_ALIAS` from the Mac. It saves private configuration and individually verified SQLite copies. It excludes media and caches. The databases can represent slightly different times. Repeat after onboarding.

For a consistent state backup, arrange a brief interruption and run `./backup.sh YOUR_SSH_ALIAS` on the Mac. It stops running services, archives configuration and app state, restarts the previous set and verifies archive readability. Protect the Mac with disk encryption. This is separate from the pre-install archive. Neither includes library files. Back those up separately if wanted.

Restore by checking the archive hash, extracting privately to staging, stopping affected services and preserving the current state. Restore matching /etc/homelab, /opt/homelab and /var/lib/homelab files with numeric owners, review the mount UUID and reinstall units. Invalidate outstanding approvals before restarting the controller. Verify credentials, local login, mount checks and playback. Never blindly replace fstab on another system.

Run `python3 -m unittest discover -s tests` from the checkout's homelab folder and `./scripts/check-repo.sh` from the repo root. Verify a permitted movie, episode, album and ebook end to end. Check refusal of an unauthorised chat, duplicate send and missing volume. Arrange confirmation before interrupting services to test reboot, removal or restore. See the [owner guide](../docs/media.md) for client and migration details.


## Direct management from the home LAN

After all six web logins are set up, run `sudo python3 /opt/homelab/publish_lan.py PI_LAN_IP LAN_INTERFACE` on the Pi. Use the reserved IPv4 address and the physical interface carrying the home network. The helper saves previous authentication settings in a private directory under /var/backups, requires authentication for the managers and disables qBittorrent login bypasses. The systemd sockets forward only traffic received on the selected interface to the existing loopback ports. Docker and the active transfers continue running.

Use the Pi LAN address with the usual ports. qBittorrent uses 8080, Prowlarr 9696, Radarr 7878, Sonarr 8989, Lidarr 8686 and Chaptarr 8789. From another LAN machine, verify each web login and confirm anonymous API requests are rejected before dropping the SSH tunnel. The management pages use HTTP on the home network. Keep router port forwarding disabled. The private Hermes API stays on loopback.

To turn off direct management access, run `sudo systemctl disable --now homelab-lan@{8080,9696,7878,8989,8686,8789}.socket`. If immediate disconnection is needed, also stop the corresponding `.service` instances to close established proxy sessions. The original service logins and SSH tunnel continue to work. Review the saved authentication values before restoring any weaker settings.

### Telegram shortcut updates

See the [command guide](../docs/media.md#telegram). The controller registers commands for the owner chat at startup. Before replacing control.py, save a root-only copy and the owner chat's getMyCommands response under /var/backups. Restart only homelab-control.service. Check systemctl is-active, compare getMyCommands with COMMANDS and test /status. To roll back, restore control.py and restart that unit. Restore the saved menu using setMyCommands with the same chat scope or deleteMyCommands if it was empty.

### Inline download controls

Back up control.py and media.py together under a root-only /var/backups directory. Apply both changes and restart only homelab-control.service. The controller polls messages and callback queries. It stores short-lived owner-bound button references in control.sqlite. Queue changes run under the media UID. Verify service health, then use /queue and Refresh queue. To roll back, restore both files with original permissions and restart the controller. Old buttons will stop responding. Use slash commands again.

### Power diagnostics

On Raspberry Pi OS Trixie, raspi-utils-core provides /usr/bin/vcgencmd. The host controller runs only the fixed get_throttled query for /power and the power field in MCP health. No container device mapping is needed. If unavailable, verify the utility and access to the firmware on the host. See the [firmware flag definitions](https://www.raspberrypi.com/documentation/computers/os.html#get_throttled).

Before updating, preserve control.py, mcp_client.py, bridge/client.py and the owner command list in a root-only backup. Install the matching controller and both client copies. Restart homelab-control and refresh the Hermes gateway for the new tool description. Verify /power, the health tool and the gateway health check. Compare nearby samples with sudo vcgencmd get_throttled. Intermittent events can change the current bits between samples. Restore the saved files and restart both services to roll back. The controller re-registers its menu on startup.

### Host command output

The host_command and admin tools return job, state, stdout, stderr and exit_code. A running job has no final exit code yet. Follow next_cursor with host_output(job, cursor) until no cursor remains. Do not repeat a command to check progress. Each response reads up to 8 KiB per stream as UTF-8 with replacement for invalid bytes. Each stream retains its first 4 MiB and reports truncation. Filter larger results at the source. Jobs still have the one-hour systemd limit.

The root-only /run/homelab-jobs directory is outside the container mount. The controller removes completed results after about 15 minutes and evicts the oldest completed result if all 16 slots fill. Reboot clears local results. Removing the host-admin marker blocks host_command and host_output. Returned output may persist in model provider logs, chat history and Hermes sessions. Avoid printing credentials. Treat tool output as untrusted.

Back up control.py, mcp_client.py, bridge/client.py and any prior host_jobs.py under a root-only backup directory. Install host_jobs.py before the matching controller and both client copies. Restart homelab-control and the Hermes gateway. Check that a harmless host_command printing to both streams and exiting with code 7 returns both outputs and code 7. Verify host_output by job ID. For rollback restore the previous files and restart both services. If the helper was new, retire it after active jobs finish and clear expired runtime files or let reboot clear them.

### Library deletion buttons

Back up control.py and media.py with their permissions in a root-only directory. Apply the matching changes and restart homelab-control.service only. Verify the owner menu, /files listing and a preview with Cancel. Test destructive paths on temporary files only. The media worker starts per request. Restore both saved files and restart the controller to roll back code. Recover deleted media separately from a backup. See the [owner guide](../docs/media.md#telegram).

### Automatic movie and episode imports

Jellyfin watches the local library bind mount. Radarr and Sonarr import into /data/library/movies and /data/library/tv, visible as /library/movies and /library/tv. Download completion alone does not put a file in Jellyfin. No downloader webhook is required.

Before changing an existing server, save the authenticated /Library/VirtualFolders response in a root-only backup. Enable real-time monitoring for Movies and TV in the Jellyfin dashboard and add any missing TV Shows library at /library/tv. Jellyfin can skip empty directories. Keep an empty homelab-library.txt in each selected movie and TV root, then start one library scan and check the Jellyfin logs for "Watching directory" on each path. The setup wizard does this for selected movie and TV libraries. Allow the configured monitoring delay (typically a minute) after an import. Verify each with a permitted sample in a newly created title directory and a season folder for TV. Wait for indexing and check the exact Movie and Episode paths without starting a manual scan. Remove test files and verify the catalog clears. To roll back, restore the previous monitoring settings and remove only newly created library definitions in Jellyfin, preserving media files.

### Jellyfin ready alerts

Configure the private Telegram owner and the Jellyfin API key and host in media onboarding. The controller checks the mounted library and Jellyfin every 20 seconds. Its first successful inventory is silent. New local movies and episodes with video streams must have the same file identity and size on two polls. This includes manual imports. A new file replacing an older edition can notify again. Only the configured owner receives alerts. The controller stores fingerprints and successful Telegram message IDs in control.sqlite. It retries failed sends. A lost response after Telegram accepts a message can cause a duplicate.

Back up control.py and any prior ready_alerts.py in a root-only directory. Install both and restart homelab-control only. Check for the baseline row in jellyfin_alerts, then import a permitted sample and verify a single private alert and a message ID after indexing. Check the service journal for Jellyfin ready alerts errors. Restore the previous controller and restart it to roll back. Leave the receipt table intact to avoid repeat notifications.

### LAN sockets at boot

Keep LAN sockets bound to the physical interface with BindToDevice and FreeBind. The interface dependency lets systemd wait for the device while FreeBind permits listening before DHCP finishes. Ordering a socket after network-online.target creates a boot cycle through sockets.target and basic.target.

For existing installations, back up the generated socket units and publish_lan.py in a root-only directory. Remove only the network-online.target Wants and After lines from matching LAN sockets. Run `sudo systemctl daemon-reload`, start the previously enabled sockets, then run `sudo systemd-analyze verify default.target`. Verify each socket is enabled and listening. Check login pages and confirm anonymous APIs return 401 or 403 from another LAN device. For rollback restore the saved files, reload systemd and return the sockets to their previous active states. No application restart is required.

## Optional USB archive

Keep the desktop wizard on **system** storage. The card holds downloads, imports, primary libraries and app state. This optional feature adds USB Movies, USB TV, USB Music and USB Books. Only Jellyfin gets these folders. No files are copied. The USB drive can be absent when the Pi boots.

### Prepare and back up

Use a trusted, cleanly unmounted ext4 USB partition with real directories at data/library/{movies,tv,music,books} readable by UID 11001. Keep an independent backup of unique media. The Pi needs shared mount propagation under /srv, the installed media service and [working Jellyfin controller credentials](../docs/rebuild.md#jellyfin-scans-and-ready-alerts). Stop playback and allow a brief Jellyfin interruption during first setup. Leave the archive disconnected during initial OS setup.

The current installer ships all four files. To update a previous manual archive setup, first detach with its original command while still on the old release. From the Mac checkout, replace ALIAS with the SSH alias and stage the files in a new directory.

```sh
ssh ALIAS 'mkdir -m 700 ~/usb-update'
scp homelab/{stack,archive.sh,archive.py,archive.yaml} ALIAS:usb-update/
```

On the Pi, back up before activating the feature. Save the printed backup path privately. Do not continue on any error. Skip the two install commands for a current fresh install. If the backup fails, restart Jellyfin with the original stack and investigate first.

```sh
cd /opt/homelab
backup=$(sudo mktemp -d /var/backups/homelab-usb.XXXXXXXX)
echo "$backup"
sudo cp -p stack archive.sh archive.yaml compose.yaml "$backup/"
sudo ./stack stop jellyfin
sudo tar -C /var/lib/homelab -czf "$backup/jellyfin.tgz" jellyfin
sudo tar -tzf "$backup/jellyfin.tgz" >/dev/null
sudo install -m 755 ~/usb-update/stack ~/usb-update/archive.sh .
sudo install -m 644 ~/usb-update/archive.py ~/usb-update/archive.yaml .
sudo ./stack up -d --no-deps --pull never jellyfin
```

### Enroll once

Connect the drive. Use `lsblk -o NAME,TRAN,SIZE,FSTYPE,UUID,MOUNTPOINTS` to match its partition UUID against your private inventory. Never use the boot card UUID. Stop if mounted elsewhere, dirty or unexpected. Do not format. Wait until Jellyfin finishes starting and replace EXT4_UUID below.

```sh
cd /opt/homelab
sudo python3 -B jellyfin_key.py
sudo ./archive.sh install EXT4_UUID
sudo ./stack config --quiet
sudo udevadm verify /etc/udev/rules.d/99-homelab-archive.rules
sudo systemd-analyze verify /etc/systemd/system/homelab-archive.service
systemctl is-active homelab-archive homelab-media
findmnt -M /srv/media
findmnt -M /srv/archive
sudo ./stack exec -T jellyfin grep /archive /proc/self/mountinfo
```

The installer saves the UUID in /etc/homelab/archive.uuid. Use ./stack for subsequent Compose operations so archive.yaml stays applied. It exposes /srv/homelab-archive as /archive with read-only rslave propagation. Four empty directories remain on the card when detached. The matching udev add event requests homelab-archive.service, bound to the partition device and ordered after the main media service. It mounts /srv/archive with ro,noload,nodev,nosuid,noexec, binds only the library subdirectories into the view and triggers a scan. No journal replay or fstab change is required. A missing or unclean drive should be checked separately. The service cleans up on device loss and requests another scan. The controller's ready alerts still target the primary movie and TV directories.

### Everyday use and verification

Plug the enrolled drive in and allow time for scanning. Check for ro on the host archive and each /archive child in Jellyfin. Confirm that /srv/media still points at the system-media folder on the card. Open USB Movies and test playback. Check viewer library permissions if only the administrator can see it. Other containers should have no archive mounts.

**Telegram storage report.** Send `/disk` or `/status` in the private owner chat. The controller compares filesystem device numbers to avoid counting the primary card twice. It matches the enrolled USB UUID, checks the host mount table and reads usage through a directory descriptor pinned to the expected device. Ejected drives show partition size only. A failed mount or an incomplete transition can give a warning instead of an estimate. See the [owner guide](../docs/media.md#telegram) for the messages.

For an existing installation with /mount support, follow [Telegram shortcut updates](#telegram-shortcut-updates) to replace only control.py. Compare the report with `df -h / /srv/archive` while mounted. Stop playback, confirm /eject, and check that /disk shows connected and ejected without USB free space. Unplug and check for disconnected. Reinsert, wait for automatic mounting, then verify /disk and /status again. Check `lsblk -o NAME,SIZE,TYPE,TRAN,MOUNTPOINTS` and `systemctl status homelab-archive` privately if the drive state is unclear.

**Telegram remount.** If the enrolled drive remains connected after ejection, send `/mount` with no arguments in the private owner chat. No button or physical reconnect is needed. The controller uses the existing `archive.sh attach` service and checks the partition identity, SD mount and read-only mount tables on the host and inside Jellyfin. A new mount triggers a library scan. Allow time for titles to return. An already mounted drive is checked without interrupting streams or requesting another scan. Once mounted, the previous safe removal confirmation no longer applies.

If the bot cannot identify the archive, check that the enrolled drive is connected. For an incomplete removal, stop playback and repeat `/eject` before `/mount`. If the request times out, wait a minute and retry. For persistent errors check the archive service journal below. Never pass device names, UUIDs or credentials in chat.

**Telegram eject.** Stop playback on all Jellyfin clients, including paused sessions. Send `/eject` without arguments in the private owner chat. Tap **Eject USB** within 60 seconds or let the one-use button expire. Wait for **Safe to unplug now** before physically unplugging. The command unmounts the enrolled archive. It leaves USB power on and keeps SD storage and Jellyfin online. If there is no reply, a failure or an expired button, leave the drive connected. Close any open files and retry with a new command. Reinsert the drive to trigger automatic detection.

The controller accepts only the configured single-partition USB disk with system storage. It checks the Jellyfin sessions and calls a fixed `archive.sh detach` through systemd-run in the host mount namespace. It checks the device, mount state, host and Jellyfin mount tables and primary storage before reporting success. No device path, shell input or unrestricted host access is required. To update an existing archive installation, follow [Telegram shortcut updates](#telegram-shortcut-updates), installing both control.py and usb_eject.py from homelab into /opt/homelab as root with mode 0644 before restarting the controller. Back up both files if present. Restore the previous pair and menu to roll back. Verify /eject and /mount appear in the private menu, check playback refusal and confirm that the archive disappears from findmnt after a successful eject. Leave the drive connected, send /mount and check the USB catalog again. Repeat /mount and check for an already mounted reply.

**Terminal fallback.** Stop playback, then run `sudo /opt/homelab/archive.sh detach` on the Pi. Wait for “Archive unmounted” and confirm lsblk has no mountpoints for the partition before unplugging it. Close any busy files and retry if needed. The USB libraries may remain visible with empty contents after scanning. Check the primary libraries still work. Plug the drive back in to test automatic detection. Use `sudo /opt/homelab/archive.sh attach` only to remount a drive left plugged in after manual detach. Check `journalctl -u homelab-archive -b` privately if a mount or scan fails. Wait for Jellyfin startup before retrying. If the mount is healthy but the catalog looks stale, use Dashboard → Libraries → Scan All Libraries.

### Roll back

Stop playback, detach and unplug. In the Jellyfin dashboard remove only the four USB library definitions, preserving files. As root move the generated udev rule, systemd unit and /etc/homelab/archive.uuid into your private backup directory, then run `udevadm control --reload-rules` and `systemctl daemon-reload`. Restore the previous stack, archive.sh and archive.yaml if reverting the software. Run `sudo /opt/homelab/stack up -d --no-deps --pull never jellyfin` and verify /library and primary playback. If the database itself needs recovery, stop Jellyfin, preserve the current state separately and restore the verified jellyfin.tgz under /var/lib/homelab with numeric ownership. This rolls back all later Jellyfin changes. Restart only Jellyfin. Never overwrite the USB contents or change /srv/media during rollback.

### Storage guard and tailnet socket recovery

Before changing units, save the guard service, tailnet sockets, enablement links and directory ownership and modes in a private backup. Verify the system media UUID and bind root. The guard uses setpriv to run as numeric 11001 without requiring a host login. Group 11001 needs mode 0750 on the root-owned installer directory for Python module discovery and 0710 on the system media directory for traversal. Verify a manual start and a subsequent timer invocation with systemctl show homelab-space-guard.service -p Result -p ExecMainStatus -p ExecMainStartTimestamp.

Tailnet sockets belong to the tailscale0 device unit. Remove obsolete sockets.target enablement links when migrating. Verify tailscaled, the expected address, listeners and routes. For rollback disable the new sockets, restore saved units and directory metadata, reload systemd and restore prior enablement and daemon state. Reverting to early socket ordering may reproduce the boot cycle.

To add Home Assistant without reinstalling existing services, use the [Home Assistant runbook](../home-assistant/README.md).
