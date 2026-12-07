# Public system inventory

This file intentionally omits private hostnames, usernames, LAN prefixes, Tailscale IPs, and SSH host fingerprints. When available, the ignored `docs/inventory.local.md` contains the values for the maintainer's checkout. Do not commit that local file to a public remote.

## Target system

| Item | Value | Status |
| --- | --- | --- |
| Hardware | Raspberry Pi 4B, 8 GB | Confirmed |
| OS | Debian GNU/Linux 13 (Trixie), Lite/headless, ARM64 | Verified over SSH |
| Network | Wi-Fi to an OpenWrt router with a DHCP reservation | Confirmed |
| Active service scope | Tailscale only | Confirmed |
| Remote access goal | Access the home subnet and offer an optional exit node | Confirmed |
| Data backups | No application-data backups needed currently; configuration is maintained in this repository | Confirmed |
| Tailscale | 1.106.4 installed; service active; subnet route and exit-node capability approved | Verified over SSH |
| Docker | Not installed | Verified over SSH |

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
- Revisit application-data backups before adding a stateful service.

## Repository security follow-up

The upstream OpenClaw Compose file contained a committed credential, and Pi-hole DHCP leases, databases, and a password hash were tracked. The credential has been removed from the current configuration, and runtime files are removed from this checkout's Git tracking and ignored going forward. The old values remain in GitHub history; rotate exposed credentials and coordinate a history rewrite if removing historical copies is required.
