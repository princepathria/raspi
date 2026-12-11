# Fresh install and first boot

This guide describes the repeatable baseline for a Raspberry Pi 4B (8 GB) running 64-bit Debian 13 Trixie Lite. Keep exact hostnames, usernames, addresses, and network prefixes in the ignored `docs/inventory.local.md` file for this checkout.

## Before imaging

- Confirm the target device, Debian 13 Trixie Lite image, hostname, primary user, timezone, and storage.
- Confirm Wi-Fi/Ethernet details, router DHCP reservation, local DNS/DHCP ownership, and recovery access.
- Keep a second management path (Raspberry Pi Connect or local console) while changing networking.
- Use the homelab runbook for private application backups.

## Image and first boot

1. Use Raspberry Pi Imager to write the chosen 64-bit Debian 13 Trixie Lite image to the target storage.
2. Set the hostname, initial user, locale/timezone, network, and SSH option in the Imager customization screen. Use a unique password stored in a password manager; do not put it in Git or chat.
3. Boot on a trusted network. Confirm the reserved address from the router and verify you can reconnect after a reboot.
4. Update the OS and reboot if required. Confirm the machine is healthy before installing services.
5. Enable key-based SSH from the Mac, test a second login using the key, then disable password SSH only after confirming key access works.
6. Install Tailscale using [the Tailscale runbook](../tailscale/README.md) and local ignored settings. Verify routing before installing Docker through the [homelab runbook](../homelab/README.md).
7. Approve the subnet route and exit-node capability in the Tailscale admin console, then verify access from a remote client.

## Remote access

The preferred route for Codex-assisted shell work is SSH from the Mac using the alias and key path recorded in local operator notes. Follow [`docs/ssh-access.md`](ssh-access.md) to create and install a dedicated key. Never send a password or private key; keep the private key on the Mac.

Raspberry Pi Connect provides browser-based remote access, but it does not automatically expose that session to Codex. If using Connect, open its terminal yourself and run reviewed commands; do not share your Connect sign-in or one-time codes.

## Recovery checkpoint

Before changing routes, firewall, Tailscale, DHCP, or SSH settings, confirm local console or Raspberry Pi Connect access. Record the previous setting and the command/config needed to restore it. Keep the previous remote path until clients have been verified on the new one.
