# Replace the boot card and keep USB optional

Use a Pi 4B, 128 GB card, suitable power supply, trusted Wi-Fi and a Mac with Raspberry Pi Imager, OpenSSH and Python 3.10+. Run desktop commands from the checkout root. Keep the old card intact as the rollback copy. This procedure starts new accounts and databases. It does not copy passwords, tokens, chat history, queues or watch history. Have provider access and recovery methods available before shutdown.

## Before swapping cards

1. Record hostname, user, Wi-Fi country and SSID, DHCP reservation, SSH alias and public key, approved subnet and exit-node settings privately. On this Mac consult the ignored inventory.local.md and setup.local.json. On another computer follow [SSH access](ssh-access.md) and copy setup.example.json to setup.local.json. Set host to the SSH alias, user to the Pi username and storage to system. See [profile fields](first-boot.md).
2. Select movies, tv, music and books, Tailscale, Hermes, LAN and tailnet. Set Asia/Kolkata, 2160 with 1080 fallback, original audio, eng subtitles, EPUB and PDF. Select authorized indexers and enter the recorded routes and exit-node choice. Run `python3 setup.py --config setup.local.json --plan`. Stop if the plan differs. Keep deployment details out of Git.
3. In Imager choose Pi 4, Raspberry Pi OS (other), Lite 64-bit Debian 13 Trixie. Verify the removable card by model and capacity. Writing destroys everything on that card. Set the recorded hostname, timezone, local username and a new unique password. Enter Wi-Fi details privately and select the actual regulatory country. Enable SSH with public key only and select the matching .pub file. Write, wait for verification and eject. Decline macOS requests to initialize unreadable Linux partitions.
4. Schedule downtime. Stop active transfers. From the Mac run `ssh -t ALIAS sudo systemctl poweroff` with the recorded alias. Wait for shutdown before removing power. Label and retain the old card. Disconnect USB, insert the new card and restore power. Never run both installations with the same hostname or address.

## Trust and install

Verify the DHCP lease. At the Pi console run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. On the Mac check `ssh -G ALIAS` for the effective hostname and identity. Preserve known_hosts with `cp -p ~/.ssh/known_hosts ~/.ssh/known_hosts.before-pi-$(date +%s)`. Only for the confirmed replacement, use `ssh-keygen -R ADDRESS` for the old conflicting entry. Connect with `ssh ALIAS` and compare the displayed ED25519 fingerprint with the console before accepting. Stop on mismatch. Check hostname, OS and root disk with `hostname; cat /etc/os-release; lsblk -f; df -h /`. Leave USB unplugged.

On the Mac run each command separately. Review target, listeners and routes before applying. No USB erase prompt is expected.

```sh
python3 setup.py --config setup.local.json --plan
python3 setup.py --config setup.local.json
python3 setup.py status --config setup.local.json
python3 setup.py credentials --config setup.local.json
```

Follow the [Tailscale guide](../tailscale/README.md) for new device sign-in and route approvals. Verify the new node before retiring the old one. Sign in to Hermes, configure the private Telegram bot and optionally Kindle using installer prompts. Save new app credentials privately. Keep unrestricted host shell access disabled unless separately authorized after reviewing [controller privileges](../homelab/README.md). If interrupted, rerun the same profile. Never run legacy USB preparation on the archive.

## Acceptance and recovery

On the Pi run `findmnt -M /srv/media`, `df -h / /srv/media`, `systemctl is-active homelab-media homelab-control homelab-space-guard.timer` and `tailscale status`. Verify the media mount uses the card's system-media directory. Check every [app](../README.md#open-the-apps) requires login on LAN and tailnet. Test a permitted import, playback, Telegram /health and /power and an ordinary Hermes request. Verify Wi-Fi recovery and service startup after a planned reboot without USB. Keep ample headroom above the 4 GiB download guard.

Check `vcgencmd get_throttled` and `sudo journalctl -k -b | grep -Ei 'voltage|throttl|I/O error'` before and after normal playback and downloads with USB attached. Expect 0x0 and no warnings. Investigate any recurrence before trusting storage. Follow [maintenance](maintenance.md) for backups and incident response.

To roll back, stop transfers, detach USB as below, shut down, disconnect power and reinstall the old card. Its media services require the original USB drive. Verify the old SSH fingerprint separately and review route approvals. The old card may still be corrupt. Preserve both cards if it fails.

## Optional USB library

After the [Jellyfin key step](#jellyfin-scans-and-ready-alerts), follow the [one-time USB setup](../homelab/README.md#optional-usb-archive). Leave storage set to system. Later connections trigger a read-only mount and Jellyfin scan automatically. For an ejected drive that is still connected, send `/mount` to the bot in your private chat. Before unplugging, stop playback, send `/eject` in the private owner chat and tap **Eject USB**. Wait for **Safe to unplug now**. Alternatively run `ssh -t ALIAS sudo /opt/homelab/archive.sh detach` from the Mac.

## Recover from a paused Tailscale installation

If an older checkout reports `exit_node: unbound variable`, use the corrected scripts/install-tailscale.sh from this checkout. The wizard copies it on each run. Leave the saved profile unchanged and rerun the install command once the earlier process has exited. No reimaging or profile deletion is necessary. If the installer displays a Tailscale sign-in URL, leave it running and authorize the new device in your browser. Do not start a second installer. A UDP GRO warning alone does not mean sign-in failed. Verify the device with `tailscale status` on the Pi and check route approvals in the admin console.

## Private account setup after the main installation

If you skipped interactive prompts, replace ALIAS with your SSH alias and run these separately on the Mac. See [the sign-in walkthrough](#chatgpt-sign-in-and-private-telegram-setup) before starting. Complete provider sign-in and verify the selected model before adding Telegram. Enter tokens only at private prompts.

```sh
ssh -t ALIAS sudo /opt/homelab/onboarding.sh account
ssh -t ALIAS sudo /opt/homelab/onboarding.sh telegram
```

Use the numerical owner ID for a private chat. Verify /health and a normal request. For optional Kindle delivery follow the [account runbook](../homelab/README.md#private-owner-setup). Get web app logins with `python3 setup.py credentials --config setup.local.json` in a private terminal.

Check individual indexer links in each manager. A movie-only source can work in Radarr while other managers reject it with HTTP 400. Confirm a working source for each manager before troubleshooting skipped sources.

## Jellyfin scans and ready alerts

On a fresh wizard installation, use the following commands in a private SSH session on the Pi. The helper is included by the desktop installer. For an older wizard installation that lacks it, transfer just homelab/jellyfin_key.py from the same checkout to your Pi home directory with scp and run `sudo install -o root -g root -m 0644 ~/jellyfin_key.py /opt/homelab/jellyfin_key.py`.

```sh
backup=$(sudo mktemp -d /var/backups/homelab-key.XXXXXXXX)
echo "$backup"
sudo cp -p /etc/homelab/media.json "$backup/"
sudo cmp /etc/homelab/media.json "$backup/media.json" &&
  sudo python3 -B /opt/homelab/jellyfin_key.py
```

Record the backup directory privately. This authorizes the local media worker to use a Jellyfin administrator API key. The helper uses the wizard's saved admin login on loopback, creates or reuses the named Homelab media controller key, ends its login session and reads the catalog before saving. It keeps the credential in /etc/homelab/media.json with mode 0600 and UID 11001. Rerun to verify without creating another key. Never paste this file into chat. If you changed the admin password before setup, use the manual key procedure in [private owner setup](../homelab/README.md#private-owner-setup).

After Telegram setup, import a permitted movie or episode. Check that Jellyfin sees it and your private chat receives one alert after indexing. A successful catalog check alone does not test message delivery. To undo a new integration, revoke only the newly created key in Jellyfin Dashboard → API Keys. If there have been no later media changes, restore the saved file with `sudo cp -p "$backup/media.json" /etc/homelab/media.json`. Otherwise merge the two Jellyfin fields privately, preserving later changes.

## ChatGPT sign-in and private Telegram setup

1. Run the account command above in a private terminal with a TTY. Press Enter at the fallback prompt to configure only the primary provider. Select OpenAI Codex with ChatGPT sign-in. Follow the link and code shown by the picker in your own browser. Verify the account, complete authorization and choose an available model. Keep any codes and callback URLs private. The wizard recreates only Hermes. Check `python3 setup.py status --config setup.local.json` on the Mac after startup.
2. Open [BotFather](https://t.me/BotFather) in Telegram. Use /mybots for your existing dedicated bot or /newbot for a new one. Disable group joining. Keep only one polling process active. Leave native Hermes Telegram support off. Use your personal numeric Telegram ID, never the bot ID or username. One private way to check it is to export account information as JSON in Telegram Desktop and read user_id under personal_information locally. Keep the export private.
3. Run the telegram command above. Enter the BotFather token at the hidden prompt and the numeric owner ID at the next prompt. Check both the returned bot username and owner ID before typing YES. This restarts the controller. The owner can request administration and media changes, so stop on any mismatch.
4. Open a private chat with the bot and tap Start. Send /health and /power, then ask “How much disk space is free on the Pi?” The slash commands test the bridge. The ordinary message tests the provider and tools. If only the latter fails, check the selected provider and model. For polling conflicts stop any previous bot instance. To suspend access run `sudo systemctl stop homelab-control` on the Pi. If a token leaks, revoke it with BotFather and repeat enrollment. For a provider change repeat account setup and revoke unused provider sessions.

## Verify after restarting

Allow several minutes for sequential startup. Check `systemctl is-active homelab-media homelab-control homelab-space-guard.timer tailscaled docker` over SSH. If the media unit is still activating, check `systemctl status homelab-media --no-pager`. Jellyfin can briefly return HTTP 503 or reset a connection even after its health probe first passes. Wait for startup to finish and rerun the key helper. Do not regenerate credentials to fix a startup delay. From the Mac rerun the status command, check each URL and verify normal playback separately. If a service fails, inspect its local logs privately before retrying.

## When the private Telegram bot is silent

A running controller can serve Hermes without polling Telegram. On the Mac run `python3 setup.py status --config setup.local.json`. If telegram is false, rerun `ssh -t ALIAS sudo /opt/homelab/onboarding.sh telegram`. Completion requires the full word YES after checking the returned bot username and your own numeric ID. Older versions required uppercase. A cancellation leaves any previous settings untouched. Only the success message asking you to send /health confirms the enrollment step finished.

Open the bot directly, tap Start and send a new /power message from the enrolled account. Forwarded, group and old messages are ignored. A reply to /power checks the bridge. An ordinary question about the power flags checks the model and tools. If neither works, check `sudo systemctl is-active homelab-control` and inspect `sudo journalctl -u homelab-control -b -n 30` privately. Check for a conflicting webhook or another running poller before changing credentials. Never share raw logs, bot URLs or tokens.

Jellyfin alerts start only after Telegram enrollment. Wait for the silent baseline before importing a new test clip. A local movie or TV episode needs a video stream, a stable file and two catalog polls. Check the alert receipt count without exposing message contents by running the following on the Pi.

```sh
sudo python3 - <<'PY'
import sqlite3
db = sqlite3.connect("file:/var/lib/homelab/control.sqlite?mode=ro", uri=True)
print(db.execute("SELECT count(*), count(message_id) FROM jellyfin_alerts").fetchone())
PY
```

The first count includes the baseline and previously seen items. The second counts accepted Telegram sends. If the table is missing, check enrollment and the catalog key first. Confirm the message in your own chat. Remove only the test clip and rescan. Keep the receipt history.

To update just the enrollment prompt, privately back up /opt/homelab/setup.py on the Pi, verify it matches the prior checkout, install the reviewed homelab/setup.py as root with mode 0644 and check the deployed hash. The next wizard invocation uses it automatically. To roll back, restore that one file from the backup. No controller restart is needed for this prompt change.
