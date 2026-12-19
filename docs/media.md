# Using the Pi library

Use the Jellyfin client on your playback device. Use the server URL listed by
the installer. Check the Jellyfin dashboard for Direct Play or a compatible
remux. A Pi 4 has limited capacity for video transcoding. Choose formats your
clients can decode directly. Set preferred quality, languages and book formats
in the setup profile.

## Telegram

The private bot sends a **Movie ready in Jellyfin** or **Episode ready in Jellyfin** alert after Jellyfin indexes the imported file and reports a video stream. The controller checks every 20 seconds and waits for two matching file checks. Allow roughly one to two minutes after import with the default library monitoring delay. Seeding can continue. A finished torrent waiting for import won't trigger a message. Manual library additions and replacement editions can also trigger alerts. Existing titles are skipped when the notifier first starts.

Open the owner chat menu or send /help. Shortcuts work directly through the controller even if the model is offline.

- Use /power for current and since-boot firmware warnings. A clear current reading can coexist with earlier voltage drops. These flags do not measure input volts or identify the failing component.
- If you ejected the archive but left it plugged in, send `/mount` in the private owner chat. The bot checks that Jellyfin sees the enrolled drive read-only. Wait for the library scan. Sending it again checks the existing mount without restarting Jellyfin. After remounting, use `/eject` again before unplugging.
- To unplug the optional USB archive, stop Jellyfin playback, including paused sessions. Send `/eject` in your private owner chat. Tap **Eject USB** within 60 seconds. Ignore the button to cancel. Wait for **Safe to unplug now** before removing the drive. If the bot is silent or reports a problem, leave the drive connected, close any open files and retry with a fresh command. Reconnect the drive to bring the USB libraries back automatically.
- Send `/disk` to see used, free and total space in GiB. The SD card appears once when it also holds primary media. `/status` includes the same report. Free space excludes filesystem reserves, so used plus free can be less than total.
- **Connected, mounted read-only** shows the archive filesystem's usage. **Connected, ejected** shows only the raw partition size and a `/mount` hint. The partition can appear larger than the usable filesystem. **Disconnected** means the enrolled archive is absent. Checking space never mounts a drive.
- **Mount not ready** or **Status unavailable** means the bot could not verify the mount. Wait and retry. Always use `/eject` and wait for the safe removal confirmation before unplugging.
- Check /status, /health, /uptime, /temp and /services. Use /queue for progress, speed and ETA.
- Try /search movie Arrival. Tap **Track** on the matching title, then **Releases**. For a series, tap **Episodes**, then **Releases** for one episode. Use Next and Previous to browse pages. For existing titles, start at /library movie or /library series. Available kinds are movie, series, album and book.
- Check the title, size, quality and season scope before tapping **Download**. This submits immediately. Rejected releases have no download button. Use **View downloads** to check progress. Search selections last ten minutes and releases last fifteen. Repeat the search if a button expires.
- Open /queue to pause or resume one torrent, including a seeding torrent. **Remove…** opens a two-minute choice to keep files, delete the torrent and its download files, or cancel. Deletion is irreversible. Library hardlinks remain and managers may retry missing downloads. Tap **Refresh queue** for current state. Use /files Arrival to find local copies.
- Use /restart jellyfin to restart one media service. Send /restart alone for names. The full command /reboot pi schedules a reboot in one minute and interrupts all services. Tapping /reboot alone shows usage.

Ask for a specific movie, episode, album or book. Hermes can look up candidates, register the requested item without monitoring the catalogue, search interactive releases and submit a selected release. It cannot guarantee missing audio, subtitle or edition metadata. Ask explicitly for a particular season. A requested full pack or 1080p fallback can queue immediately. Check actual progress using the queue.

Only the configured owner's private chat is accepted. The Pi polls Telegram directly and passes ordinary messages to the private Hermes API. This keeps the Telegram token outside the model. The model sees requests and selected tool output. Telegram, your primary provider and the free fallback may process this information. Chaptarr sends book metadata and matching queries to its upstream service. Avoid secrets in messages.

Use /health to check the Pi. Routine service administration runs directly. Cleanup and enabled root commands execute without a second prompt. A disconnect or timeout can leave a command partially complete. Check state before retrying.

Use /kindle followed by the path inside the books library, such as Author/Title.epub. This explicitly sends a copy to Amazon. Check Kindle before using /resend. If mail size limits prevent delivery, use [Send to Kindle](https://www.amazon.com/sendtokindle) manually. Local deletion leaves personal copies on Apple Books and Kindle. Reading progress is independent.

For a preview, send `/files Dune` or `/files` and tap **Delete…** beside one file. Review its path and any monitoring changes. Choose within two minutes or tap **Cancel**. Confirmations are single-use.

- **Delete library file only** removes the library entry on disk and leaves any download intact. Other hard links keep the space allocated.
- **Delete and free space** also removes the matched torrent and its link to this file. This option requires exactly two links and a matching torrent containing only that media file and optional artwork. Artwork remains. Other shared packs only allow library removal. A standalone file needs only the library button. Open files can delay space recovery. Check `/disk` afterwards.
- Both choices are irreversible. The worker checks the file and manager records again, disables monitoring where necessary and requests a Jellyfin refresh. An unmatched manager record or automatic search settings can prevent removal.

Free-form requests to Hermes can run cleanup immediately without the button preview. The assistant checks matching manager records and any single-file seeding link, then proceeds directly. It refuses unmatched, changed and shared packs. Review those manually, unmonitor the relevant item and preserve other files before removing torrent data. Check free space afterwards. Nothing is deleted automatically after playback.

## Sources

Choose Prowlarr sources you are authorized to use. An indexer definition does
not establish accessibility, coverage or permission. Test searches for
representative titles from each selected library. Use only permitted material.
Direct BitTorrent exposes the client's public IP to peers.

## Future laptop

Move qBittorrent and the complete data tree together after confirming the laptop OS, filesystem, backups and permissions. Pause writers, preserve hardlinks during the copy, verify checksums and retain the original until rollback is no longer needed. Update the mount identity guard to validate the selected network export, gate startup on share availability and keep /data identical on both hosts. Change the downloader endpoint in each manager and the bridge. Test an import, a seed and a share outage before retiring the USB copy. Keep databases on the Pi. Router and laptop administration require separate onboarding.
