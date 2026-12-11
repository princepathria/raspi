# Public system inventory

This file intentionally omits private hostnames, usernames, LAN prefixes, Tailscale IPs, and SSH host fingerprints. When available, the ignored `docs/inventory.local.md` contains the values for the maintainer's checkout. Do not commit that local file to a public remote.

## Target system

| Item | Value | Status |
| --- | --- | --- |
| Hardware | Raspberry Pi 4B, 8 GB | Confirmed |
| OS | Debian GNU/Linux 13 (Trixie), Lite/headless, ARM64 | Verified over SSH |
| Network | Wi-Fi to an OpenWrt router with a DHCP reservation | Confirmed |
| Active service scope | Native Tailscale and staged container services | See dated rollout below |
| Remote access goal | Access the home subnet and offer an optional exit node | Confirmed |
| Data backups | Private configuration and state archives on the owner’s Mac. Media backups are separate | Confirmed |
| Tailscale | 1.106.4 installed; service active; subnet route and exit-node capability approved | Verified over SSH |
| Docker | Docker Engine and Compose installed | Verified over SSH |

## 2026-12-10 rollout

Verified over SSH on the Pi. The 14.5 GiB system card holds Docker and application state. The 15.2 GiB USB partition was reformatted with explicit permission and mounted as ext4 by UUID at /srv/media. The Docker installation preserved IPv4 and IPv6 forwarding policies. Tailscale reported online and exit-node capability after installation. Test actual subnet and exit-node traffic from a remote device separately.

The [homelab runbook](../homelab/README.md) covers the staged services, private account setup, storage limits and rollback. A configured service requires both a running container and completed onboarding.

## 2026-12-11 deployment checks

All eight pinned ARM64 containers started. The system card had about 3 GiB available after installation and the USB media volume had about 15 GiB available. The media mount unit and boot guard are active. The administration pages and initial Jellyfin wizard are bound to loopback. Owner-created accounts, provider authentication, download-client credentials and playback tests are separate onboarding steps.

Radarr and Sonarr have a 4K profile permitting explicit 1080p fallback. Lidarr uses album requests. Chaptarr has an ebook-only root and an EPUB/PDF profile. All four roots reported accessible. Knaben passed the interactive feed tests for each manager. YTS passed for Radarr. RSS and automatic searches are off. Keep failed or unverified sources disabled.

Telegram onboarding and Hermes model access were verified. Hermes is healthy with 13 MCP tools, including a host-command approval tool. The six management pages respond over the physical LAN and require authentication. The Mac setup tunnel was closed. The owner skipped Kindle delivery.

All four managers use qBittorrent with sequential download mode enabled. A completed 4K movie was hardlinked and registered by Radarr after the free-space precheck blocked automatic import. The Jellyfin catalog now contains a movie. TV Direct Play, remote Tailscale playback and end-to-end series, album and ebook imports still need acceptance checks. An online configuration and SQLite snapshot was verified on the owner’s Mac.

Metadata lookups returned film, series, album, ebook and Gutenberg catalogue results. Prowlarr returned English, Hindi and Punjabi search results. Coverage varies by title and date. Include the internal hostname `prowlarr` when using a custom Prowlarr hostname list.

## Repository services

| Component | Current disposition |
| --- | --- |
| Tailscale | Active; native Debian package. Exact host and route settings are kept in ignored local settings. See [`tailscale/README.md`](../tailscale/README.md). |
| Pi-hole, Homebridge, OpenClaw, Watchtower, Beaver Habits, dnscrypt-proxy | Parked legacy config; do not deploy unless the user re-enables a service. |

## Network behavior and recovery

- The router owns the DHCP reservation. Do not change router address allocation or Pi Wi-Fi config without a separate recovery path.
- The subnet router exposes the configured home prefix to authorized tailnet clients after approval.
- An exit node lets authorized tailnet devices route internet traffic through the home connection when they select it.
- Keep Tailscale admin console and Raspberry Pi Connect/local console access available during routing changes.
- The Pi reports that some tailnet peers advertise routes while route acceptance is disabled on the Pi. Leave route acceptance off unless the Pi itself needs to reach another peer's advertised subnet.
- Tailscale warned that UDP GRO forwarding is suboptimally configured on the Wi-Fi interface. This is a throughput note; no interface tuning has been applied.
- Keep verified private backups before updates and migrations.

## Repository security follow-up

The upstream OpenClaw Compose file contained a committed credential, and Pi-hole DHCP leases, databases, and a password hash were tracked. The credential has been removed from the current configuration, and runtime files are removed from this checkout's Git tracking and ignored going forward. The old values remain in GitHub history; rotate exposed credentials and coordinate a history rewrite if removing historical copies is required.
