# Maintenance and verification

## Before each change

1. Check `git status` and read the service documentation and current compose file.
2. Record the current Pi OS, Docker/Compose versions, service image versions, health, and relevant logs with secrets removed.
3. Back up the service's persistent data and verify the backup. Record the restore command.
4. Review upstream release notes and compatibility requirements before changing an image or OS package.
5. Write the planned change, expected impact, maintenance window, and rollback steps before applying it.

## Repository checks

Run:

```sh
./scripts/check-repo.sh
```

The checks validate Git hygiene, shell syntax and Python tests. The script also validates Compose files when the Docker Compose plugin is present. GitHub runs the same suite on pushes and pull requests. The workflow uses sample configuration and requires no Pi access or credentials.

## Live acceptance checks

- Confirm the USB mount. Verify each manager uses its assigned qBittorrent category and has Sequential Order enabled.
- Test one permitted download of each media type. Confirm it completes, imports into the intended library and plays. Check for Direct Play on the TV and test Tailscale playback from outside the home network.
- Send `/health` in the private Telegram chat. Then ask for free disk space in ordinary language to check the model and MCP path. If host commands are enabled, verify one harmless command through the owner approval flow.
- Confirm LAN management pages prompt for sign-in and the private Hermes API stays on loopback.
- Save a verified private backup after significant changes. See the [homelab runbook](../homelab/README.md) for backup and restore.

## Deployment record

For each deployment, record the date, commit, service, old/new image version, backup location (never credentials), commands run, health check result, and any rollback. Keep private IPs and identifiers out of public notes where possible.

## Restore and incident response

- Restore application data only into the matching service/version after reviewing its documented migration path.
- If a secret is exposed, revoke it first, replace it in the Pi's ignored `.env`, restart the affected service, and verify operation.
- If a Pi-hole database or lease file was exposed, treat it as private network data; remove it from active Git tracking and address the GitHub history separately.
- If DNS or remote access breaks, use local console access and restore the last recorded network configuration before making further changes.
