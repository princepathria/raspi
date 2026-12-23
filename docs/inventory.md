# Supported baseline

| Component | Baseline |
| --- | --- |
| Target | Raspberry Pi 4B with 8 GB RAM and 64-bit Trixie Lite |
| Networking | Native Tailscale with optional subnet routing and exit-node advertisement |
| Containers | Docker Engine and Compose, with ARM64 image digests in `homelab/images.lock` |
| Media | Jellyfin, qBittorrent, Prowlarr and the selected managers |
| Assistant | Optional Hermes container and optional private Telegram bridge |
| Storage | System disk or USB media volume mounted at `/srv/media`, with private application state outside Git |

Keep deployment records, network details and local preferences in ignored
operator notes. The [maintenance guide](maintenance.md) describes the results
to record.

## Git history

Earlier commits included a credential in the OpenClaw configuration and private
Pi-hole runtime data. Those values were removed from the current configuration.
Historical copies remain in Git. Rotate affected credentials and coordinate
any history rewrite with the repository owner.

2026-12-19 — Observed the old system running Trixie without a USB volume. Two firmware readings through 22 minutes on the replacement adapter showed no throttling flags. Full media load remains unverified. Replacement design uses system storage with optional read-only USB access in Jellyfin.

2026-12-19 — Replacement card boot verified over SSH with 64-bit Trixie, 118.6 GiB ext4 root and no USB storage. Interactive sudo authentication is required for setup. Service installation and load testing remain pending.

2026-12-19 — Fresh install reached all seven media services. Verified system-card media bind mount, active space guard, Tailscale running and protected endpoints refusing anonymous requests on LAN and tailnet listeners from the Pi. No voltage warnings during initial installation. Remote playback and optional USB use remain untested.

2026-12-19 — Installer exited successfully. All eight container probes passed including Hermes. All seven LAN web pages responded from the Mac. Controller, media service and storage guard timer active. No voltage warnings at 49 minutes. Provider, Telegram and Jellyfin alert credentials deferred.

2026-12-19 — Rebooted without USB and verified all eight service probes, the seven LAN web pages, system media mount, space guard and Tailscale routes. The Jellyfin controller key passed authenticated catalog reads after startup. Both movie and TV watchers started. Hermes reported provider login. Telegram message delivery and USB playback require separate tests.

2026-12-19 — Verified optional USB archive on system storage. The USB library disappeared from catalog results after safe detach. A Linux disk driver detach and reattach triggered a fresh device event, automatic read-only mounts and reindexing without replacing the Jellyfin container. An authenticated video range request succeeded before and after. Other containers had no archive mounts. Physical unplug and cold boot with the drive attached were not tested.

2026-12-19 — Verified the private Telegram command menu includes /eject. Simulated an owner message and confirmation with outgoing replies intercepted under the controller isolation settings. The live archive unmounted, repeated checks confirmed safe removal and the archive was remounted.

2026-12-19 — Verified the Telegram /disk handler on the host with simulated private input and captured replies. It distinguished read-only USB storage, safe ejection and driver-level disconnection. Automatic reattachment restored usage reporting. The primary filesystem appeared once. Verified /status and the registered command description.

2026-12-22 — Repaired an early boot ordering cycle by moving tailnet listeners to device activation. Verified online status, seven local tailnet HTTP responses and multiple successful timer runs after correcting numeric guard credentials and directory permissions. No failed units remained. Cold boot and external routing were not tested after repair.

2026-12-22 — Reboot verification with USB attached completed in 133 seconds. All eight application probes passed, both listener sets returned HTTP 200 on service probes from the host, USB mounted read-only, and consecutive scheduled storage checks passed. No failed units. Exit node online and forwarding enabled. IPv4 internet worked, but Wi-Fi lacked global IPv6 and an IPv6 default route. External client routing remains untested.
