# Raspberry Pi homelab

[Replace a boot card and use removable USB media](docs/rebuild.md)

Install Jellyfin, qBittorrent, Prowlarr, Radarr, Sonarr, Lidarr, Chaptarr, Tailscale and Hermes on a fresh Pi. The setup wizard runs on your computer. It uses SSH to perform setup on the Pi and requires no AI agent.

## Start here

1. **Prepare the Pi.** Use a Raspberry Pi 4B with 8 GB RAM and Raspberry Pi OS Lite (64-bit, Debian 13 Trixie). Start with a 32 GB or larger system card. Use a larger card or an external USB drive for media. Connect the Pi and setup computer to the same trusted LAN. [Raspberry Pi Imager guide](https://www.raspberrypi.com/documentation/computers/imager.html)
2. **Set up SSH in Imager.** On your computer, use `ssh-keygen -t ed25519` in Terminal on macOS/Linux or PowerShell on Windows if you need a key. Use a passphrase and choose a new filename if you already have a key there. In Imager, choose the Pi's hostname and username. Enable SSH with public-key authentication and select the `.pub` file from your `.ssh` directory. Boot the Pi.
3. **Open the setup wizard.** Download and extract this repository from GitHub or clone it. Open a terminal in the extracted folder. Use Python 3.10 or newer and a working OpenSSH client. On Windows, install Python with the `py` launcher and enable the OpenSSH Client optional feature.

   | Computer | Command |
   | --- | --- |
   | macOS or Linux | `python3 setup.py` |
   | Windows PowerShell | `py -3 setup.py` |

4. **Review and apply.** Enter the hostname or LAN IP and username set in Imager. Check OpenSSH's first-use fingerprint prompt while on the trusted LAN. Verify it independently if you have a console. An unexpected key change stops setup. Use `--identity PATH` for a key outside the standard OpenSSH paths. Confirm the selected services, storage, and network access. If prompted for sudo, use the Pi account password. The wizard prompts separately before formatting an eligible USB partition.
5. **Sign in where needed.** Open any Tailscale or Hermes device authorization link printed in the terminal on your computer. Approve routes and exit-node access in Tailscale only if selected. Telegram and Send to Kindle are optional. A media-only install uses the same wizard.

The wizard also offers [Home Assistant in Docker](home-assistant/README.md), with an upgrade path for an existing Pi and instructions for pairing the bridge with Apple Home.

## Open the apps

The wizard prints URLs for the enabled LAN and Tailscale listeners. The LAN URLs use HTTP. Use them only on a trusted LAN, reserve the Pi's LAN address in your router, and keep router port forwarding disabled. Tailnet traffic is encrypted between Tailscale clients. The Hermes gateway stays private.

Run `python3 setup.py credentials --host PI --user USER` to read the generated app logins in a private terminal. On Windows, substitute `py -3` for `python3` in these examples. Save the credentials in your password manager. For loopback-only access, run `python3 setup.py tunnel --host PI --user USER` and leave the session open.

| App | Port |
| --- | --- |
| Jellyfin | 8096 |
| qBittorrent | 8080 |
| Prowlarr | 9696 |
| Radarr | 7878 |
| Sonarr | 8989 |
| Lidarr | 8686 |
| Chaptarr | 8789 |

## Verify and recover

- Run `python3 setup.py status --host PI --user USER` for host-side service probes and URLs. For machine-readable output use `status --json` after trusting the SSH key and configuring a noninteractive sudo path. From another device, open the chosen URLs, verify that the apps require authentication, and import permitted test media. [Verification and maintenance guide](docs/maintenance.md)
- If setup pauses, rerun the same command with the same selections. Use the Pi account and key used for the original install. For an existing deployment or a failed login after changing an app password, use the service runbook to review and back up state. [Media and Hermes runbook](homelab/README.md)
- For removable media alongside system storage, [enroll a trusted USB archive once](homelab/README.md#optional-usb-archive). It reconnects read-only in Jellyfin. Downloads and imports stay on the card.
- If a primary USB drive disappears, reconnect the original drive before resuming. Use a separate media disk for regular large downloads. The wizard checks system capacity. In system-disk mode, it periodically pauses qBittorrent when free space drops below 4 GiB. Free space before resuming downloads. [Storage and restore procedures](homelab/README.md)
- For an account deferred during setup, rerun the wizard with the original selections and accept the relevant prompts. For Tailscale route approvals and recovery, use the Tailscale runbook. [Tailscale runbook](tailscale/README.md)

## Repeatable setup and development

Copy [setup.example.json](setup.example.json) to `setup.local.json`, then run `python3 setup.py --config setup.local.json --plan` for a preview without connecting to the Pi. Omit `--plan` to apply after reviewing the target and choices. The profile contains preferences only. App logins and tokens belong on the host and should never appear in the config, Git or chat. Topics and selection keys are described in the [first boot guide](docs/first-boot.md).

Humans and agents use the same entry point and runbooks. See [AGENTS.md](AGENTS.md) for repository checks and deployment rules. Pi-hole, Homebridge, OpenClaw, Watchtower, Beaver Habits and dnscrypt-proxy are parked configurations.
