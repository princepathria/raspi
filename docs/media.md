# Using the Pi library

Use the Jellyfin client on your playback device. Use the server URL listed by
the installer. Check the Jellyfin dashboard for Direct Play or a compatible
remux. A Pi 4 has limited capacity for video transcoding. Choose formats your
clients can decode directly. Set preferred quality, languages and book formats
in the setup profile.

## Telegram

Open the owner chat menu or send /help. Shortcuts work directly through the controller even if the model is offline.

- Check /status, /health, /uptime, /temp, /disk and /services. Use /queue for progress, speed and ETA.
- Try /search movie Arrival and copy the entire /track CODE line within ten minutes. Tracking registers a title without downloading it. Browse tracked IDs with /library movie or /library movie Arrival. Choose movie, series, album or book. Use /files Arrival to find local copies.
- Use /releases movie ID with the tracked ID. For TV, run /episodes SERIES_ID first and use /releases series EPISODE_ID. Review the title, size and season scope. Send the full /grab CODE line within 15 minutes to submit immediately. Codes are single-use. Long lists show only the first results. Narrow the search or ask Hermes for a specific episode.
- Use /restart jellyfin to restart one media service. Send /restart alone for names. The full command /reboot pi schedules a reboot in one minute and interrupts all services. Tapping /reboot alone shows usage.

Ask for a specific movie, episode, album or book. Hermes can look up candidates, register the requested item without monitoring the catalogue, search interactive releases and submit a selected release. It cannot guarantee missing audio, subtitle or edition metadata. Ask explicitly for a particular season. A requested full pack or 1080p fallback can queue immediately. Check actual progress using the queue.

Only the configured owner's private chat is accepted. The Pi polls Telegram directly and passes ordinary messages to the private Hermes API. This keeps the Telegram token outside the model. The model sees requests and selected tool output. Telegram, your primary provider and the free fallback may process this information. Chaptarr sends book metadata and matching queries to its upstream service. Avoid secrets in messages.

Use /health to check the Pi. Routine service administration runs directly. Cleanup and enabled root commands execute without a second prompt. A disconnect or timeout can leave a command partially complete. Check state before retrying.

Use /kindle followed by the path inside the books library, such as Author/Title.epub. This explicitly sends a copy to Amazon. Check Kindle before using /resend. If mail size limits prevent delivery, use [Send to Kindle](https://www.amazon.com/sendtokindle) manually. Local deletion leaves personal copies on Apple Books and Kindle. Reading progress is independent.

Request cleanup by exact local file. The assistant checks matching manager records and any single-file seeding link, then proceeds directly. It refuses unmatched, changed and shared packs. Review those manually, unmonitor the relevant item and preserve other files before removing torrent data. Check free space afterwards. Nothing is deleted automatically after playback.

## Sources

Choose Prowlarr sources you are authorized to use. An indexer definition does
not establish accessibility, coverage or permission. Test searches for
representative titles from each selected library. Use only permitted material.
Direct BitTorrent exposes the client's public IP to peers.

## Future laptop

Move qBittorrent and the complete data tree together after confirming the laptop OS, filesystem, backups and permissions. Pause writers, preserve hardlinks during the copy, verify checksums and retain the original until rollback is no longer needed. Update the mount identity guard to validate the selected network export, gate startup on share availability and keep /data identical on both hosts. Change the downloader endpoint in each manager and the bridge. Test an import, a seed and a share outage before retiring the USB copy. Keep databases on the Pi. Router and laptop administration require separate onboarding.
