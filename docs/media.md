# Using the Pi library

The 43-inch OnePlus Y1S Pro is the main screen. Use Jellyfin for Android TV in place of native PS5 playback. On iPhone and iPad use Jellyfin or Swiftfin for video, Finamp for music and Apple Books for downloaded EPUB or PDF files. On Mac use Jellyfin desktop or the browser. Add the same Pi LAN address on Tailscale through the existing approved subnet route. Keep the router closed to unsolicited inbound traffic.

Prefer 2160p, original audio and English text subtitles. Ask before substituting a dub, a different edition or 1080p. Check the Jellyfin dashboard during playback for Direct Play or a compatible remux. The Pi 4 is unsuitable for demanding video transcoding. Verify the TV, Wi-Fi, browser, phone and remote uplink with actual samples. Disable video transcoding for normal viewers if a client keeps triggering it. Select a compatible file or client when codecs, HDR or subtitles require conversion.

## Telegram

Ask for a specific movie, episode, album or book. Hermes can look up candidates, register the requested item without monitoring the catalogue, search interactive releases and submit a selected release. It cannot guarantee missing audio, subtitle or edition metadata. Ask explicitly for a particular season. A full pack or 1080p fallback produces an approval request. Check actual progress using the queue.

Only the configured owner's private chat is accepted. The Pi polls Telegram directly and passes ordinary messages to the private Hermes API. This keeps the Telegram token and approval parser outside the model. The model sees requests and selected tool output. Telegram, your primary provider and the free fallback may process this information. Chaptarr sends book metadata and matching queries to its upstream service. Avoid secrets in messages.

Use /health to check the Pi. Routine service administration runs directly. Destructive operations and proposed root commands require a separate owner approval. Reply with /approve followed by its ID or /deny followed by its ID. IDs expire after ten minutes and can be used once. Read the exact command before approving. A disconnect or timeout can leave a command partially complete. Check state before retrying.

Use /kindle followed by the path inside the books library, such as Author/Title.epub. This explicitly sends a copy to Amazon. Check Kindle before using /resend. If mail size limits prevent delivery, use [Send to Kindle](https://www.amazon.com/sendtokindle) manually. Local deletion leaves personal copies on Apple Books and Kindle. Reading progress is independent.

Request cleanup by exact local file. The assistant previews matching manager records, estimated reclaimable bytes and any single-file seeding link, then waits for approval. It refuses unmatched, changed and shared packs. Review those manually, unmonitor the relevant item and preserve other files before removing torrent data. Check free space afterwards. Nothing is deleted automatically after playback.

## Sources

[Prowlarr's catalogue](https://github.com/Servarr/Wiki/blob/master/prowlarr/supported-indexers.md) lists Internet Archive, EBookBay, 1337x, Knaben, EZTV, YTS and Torrent Downloads. Run the indexer tests from the Pi. A listed definition does not prove accessibility, coverage or permission. Use authorised material only. Direct BitTorrent exposes your public IP to peers. Do not configure port forwarding or disable TLS checks to fix failing sources.

Test English, Hollywood, British, Hindi and Punjabi examples including alternate spellings. No reliable public Punjabi specialist was verified. Leave private DesiTorrents, BwTorrents, TmGHuB, DesiGaane, MyAnonamouse and Bibliotik disabled. MVGroup also requires additional access. Ask before adding memberships.

For books try the Project Gutenberg catalogue tool, [Standard Ebooks](https://standardebooks.org/), [Internet Archive](https://archive.org/) and [Open Library](https://openlibrary.org/) for discovery. Import permitted DRM-free titles manually when torrent feeds have no matching books. Preserve lending rules. Check Lidarr metadata lookup and Chaptarr edition matching before relying on unattended imports.

## Future laptop

Move qBittorrent and the complete data tree together after confirming the laptop OS, filesystem, backups and permissions. Pause writers, preserve hardlinks during the copy, verify checksums and retain the original until rollback is no longer needed. Update the mount identity guard to validate the selected network export, gate startup on share availability and keep /data identical on both hosts. Change the downloader endpoint in each manager and the bridge. Test an import, a seed and a share outage before retiring the USB copy. Keep databases on the Pi. Router and laptop administration require separate onboarding.
