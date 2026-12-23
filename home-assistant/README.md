# Home Assistant Container

The Raspberry Pi setup wizard can install Home Assistant on a 64-bit Trixie Pi. It runs in the separate Docker Compose project `homelab-home-assistant`. The ARM64 image is pinned in [the Compose file](../homelab/home-assistant.yaml). Docker restarts the container after crashes and when it starts at boot.

## Install

On a fresh Pi, run `python3 setup.py` and enable Home Assistant. For a config-driven installation, set `"home_assistant": true` in your private setup config. Choose LAN access for HomeKit discovery and enable Tailscale and tailnet access if you want the dashboard remotely.

On a Pi already installed by the wizard, use its existing private config to locate the host. The installer uses the saved Pi profile for access settings and asks for the Pi's sudo password in the terminal when needed.

```sh
python3 setup.py add-home-assistant --config setup.local.json --plan
python3 setup.py add-home-assistant --config setup.local.json
```

Reserve the Pi's LAN IPv4 address in the router. Keep router port forwarding disabled. Allow at least 6 GiB free on the system disk at install time. The installer checks TCP ports 8123 and 21063 and prints the location of the private deployment backup. The container uses host networking for local discovery and HomeKit. The dashboard binds to loopback and the wizard publishes it on the selected interfaces using the existing systemd socket proxy pattern. The HomeKit bridge is bound to the LAN IPv4 address.

## Verify and pair

1. Run `python3 setup.py status --config setup.local.json`. Check Home Assistant and the existing services. Open the printed Home Assistant URLs from a trusted LAN client and an authorized Tailscale client.
2. Create the Home Assistant administrator account in the dashboard. Store the password privately. The installer seeds a [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/) with an include filter that matches no devices. Leave this filter in place until you decide what to share.
3. On an iPhone connected to the same home network, open Apple Home and choose **Add Accessory**. Scan the code from the Home Assistant notification. Confirm the bridge under **Home Settings → Home Hubs & Bridges**. Keep the QR code and PIN private.
4. Restart only Home Assistant and check that the bridge stays paired.

```sh
sudo docker compose -p homelab-home-assistant -f /opt/homelab/home-assistant.yaml restart
```

If the bridge is missing, verify that TCP 21063 listens on the Pi's LAN address and that the network passes local mDNS multicast on UDP 5353. Check for guest Wi-Fi or client isolation. If the Pi's LAN address changes, update the HomeKit IPs and review the LAN listener before restarting. Inspect Home Assistant logs privately because they can contain pairing information.

## Backup and rollback

Back up `/var/lib/home-assistant` to private storage while the container is stopped for a consistent copy. Include dotfiles and `.storage`, which stores credentials and HomeKit pairing state. Verify the archive and keep it outside Git.

For a failed first addition, stop the Home Assistant container and disable the LAN and tailnet socket units created on port 8123. Stop their matching proxy services if active. Preserve `/var/lib/home-assistant` for recovery.

```sh
sudo docker compose -p homelab-home-assistant -f /opt/homelab/home-assistant.yaml stop
sudo systemctl disable --now homelab-access-lan-8123.socket homelab-access-tailnet-8123.socket
sudo systemctl stop homelab-access-lan-8123.service homelab-access-tailnet-8123.service
```

Use only the socket and service names present on the Pi. Restore affected files from the deployment backup printed by the installer, preserving ownership and permissions. Review `/etc/homelab/profile.json` and `provision.json` for changes made since that backup before restoring them. If there were later changes, revert only the Home Assistant entries. Remove the new 8123 unit files if the backup had none, run `sudo systemctl daemon-reload`, and rerun the wizard status check. Other Compose projects can stay running.
