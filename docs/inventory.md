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
