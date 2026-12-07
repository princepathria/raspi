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

The checks are intentionally local and read-only. Compose files are validated with `docker compose config` when Docker Compose is available. On hosts without Docker, the script reports that Compose validation was skipped; validate the changed service on the Pi before deployment.

## Deployment record

For each deployment, record the date, commit, service, old/new image version, backup location (never credentials), commands run, health check result, and any rollback. Keep private IPs and identifiers out of public notes where possible.

## Restore and incident response

- Restore application data only into the matching service/version after reviewing its documented migration path.
- If a secret is exposed, revoke it first, replace it in the Pi's ignored `.env`, restart the affected service, and verify operation.
- If a Pi-hole database or lease file was exposed, treat it as private network data; remove it from active Git tracking and address the GitHub history separately.
- If DNS or remote access breaks, use local console access and restore the last recorded network configuration before making further changes.
