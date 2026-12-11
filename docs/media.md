# Using the Pi library

Use the Jellyfin client on your playback device. Use the server URL listed by
the installer. Check the Jellyfin dashboard for Direct Play or a compatible
remux. A Pi 4 has limited capacity for video transcoding. Choose formats your
clients can decode directly. Set preferred quality, languages and book formats
in the setup profile.

## Telegram

Ask for a specific movie, episode, album or book. Hermes can look up candidates, register the requested item without monitoring the catalogue, search interactive releases and submit a selected release. It cannot guarantee missing audio, subtitle or edition metadata. Ask explicitly for a particular season. A full pack or 1080p fallback produces an approval request. Check actual progress using the queue.

Only the configured owner's private chat is accepted. The Pi polls Telegram directly and passes ordinary messages to the private Hermes API. This keeps the Telegram token and approval parser outside the model. The model sees requests and selected tool output. Telegram, your primary provider and the free fallback may process this information. Chaptarr sends book metadata and matching queries to its upstream service. Avoid secrets in messages.

Use /health to check the Pi. Routine service administration runs directly. Destructive operations and proposed root commands require a separate owner approval. Reply with /approve followed by its ID or /deny followed by its ID. IDs expire after ten minutes and can be used once. Read the exact command before approving. A disconnect or timeout can leave a command partially complete. Check state before retrying.

Use /kindle followed by the path inside the books library, such as Author/Title.epub. This explicitly sends a copy to Amazon. Check Kindle before using /resend. If mail size limits prevent delivery, use [Send to Kindle](https://www.amazon.com/sendtokindle) manually. Local deletion leaves personal copies on Apple Books and Kindle. Reading progress is independent.

Request cleanup by exact local file. The assistant previews matching manager records, estimated reclaimable bytes and any single-file seeding link, then waits for approval. It refuses unmatched, changed and shared packs. Review those manually, unmonitor the relevant item and preserve other files before removing torrent data. Check free space afterwards. Nothing is deleted automatically after playback.

## Sources

Choose Prowlarr sources you are authorized to use. An indexer definition does
not establish accessibility, coverage or permission. Test searches for
representative titles from each selected library. Use only permitted material.
Direct BitTorrent exposes the client's public IP to peers.

## Future laptop

Move qBittorrent and the complete data tree together after confirming the laptop OS, filesystem, backups and permissions. Pause writers, preserve hardlinks during the copy, verify checksums and retain the original until rollback is no longer needed. Update the mount identity guard to validate the selected network export, gate startup on share availability and keep /data identical on both hosts. Change the downloader endpoint in each manager and the bridge. Test an import, a seed and a share outage before retiring the USB copy. Keep databases on the Pi. Router and laptop administration require separate onboarding.
