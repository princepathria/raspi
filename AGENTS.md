# Codex instructions for this repository

**Do not assume. Ask me.** Verify discoverable facts first. Ask the owner
about unresolved preferences, permissions and consequential decisions.
Preserve confirmed choices until the owner changes them.

## Mission

Maintain the Raspberry Pi 4B (8 GB) setup so a fresh Raspberry Pi OS installation can be rebuilt from documented, reviewed steps. Keep this repository understandable to a future maintainer who has not seen the current chat.

## Before making changes

1. Read `README.md` and the relevant files in `docs/`.
2. If `docs/inventory.local.md` or `tailscale/site.env` exists, use it as private deployment context. These files are ignored by Git and must never be added to a commit.
3. Inspect the current Git status and preserve unrelated work.
4. Identify whether a change affects the live Pi, network/DNS, authentication, persistent data, or boot behavior. Prefer an offline, reviewable config change until the target and rollback path are known.
5. Ask for missing facts that cannot be safely inferred (OS release, hostname, network plan, service intent, data backup location, or maintenance window). Continue independent documentation work while waiting.

## Secrets and private data

- Never ask the user to paste passwords, private SSH keys, recovery codes, API tokens, or Tailscale auth keys into chat or Git.
- Use an ignored `.env` file on the Pi for Compose secrets. Keep `.env.example` limited to variable names and safe placeholders.
- Do not add runtime databases, leases, logs, backups, or generated configuration to Git. If encountered, keep them out of commits and explain what they contain.
- If a credential was committed, remove it from active configuration, recommend immediate revocation/rotation, and explain that removing it from the latest commit does not erase it from Git history. Do not rewrite or force-push remote history without explicit authorization.

## Changes and deployment

- Ship a runnable installer and a service README whenever a service is added or brought into the active baseline. Document the command, prerequisites, example settings, any manual sign-in or approval, verification, and rollback. The owner must be able to install the service on a fresh Pi using the repo and normal account access.
- Keep changes small and idempotent. Scripts must fail safely, explain prerequisites, and avoid embedding machine-specific addresses or credentials.
- Never run a deployment, reboot, firewall change, DNS/DHCP change, data migration, or destructive cleanup on the Pi without confirming the exact target and impact with the user.
- Before a deployment, document a backup, verification, and rollback procedure. Apply one service at a time and verify service health.
- Pin container images for production use. Treat Docker socket access and host networking as privileged access and document why they are needed.
- Record observed Pi facts separately from assumptions. Date-stamp observations and update `docs/inventory.md` when verified.
- Keep home IP ranges, hostnames, SSH fingerprints, and account names in ignored local notes unless the repository has an explicitly private remote.

## Verification and handoff

- Run `./scripts/check-repo.sh` after changes that touch configuration or repository hygiene.
- For Compose changes, validate with `docker compose config` using the intended environment on the target or a compatible local Docker installation; never substitute real secrets into logs.
- Report files changed, checks run and their results, deployment steps still requiring the user, and any unresolved risks.
- Do not claim the Pi has been configured unless a live check has confirmed it.

## Desktop setup

Start with the README and run `python3 setup.py --help` to see the installer
contract. Use `--config setup.local.json --plan` for an offline preview.
Use `status --json` for machine-readable host status with a pinned key and
noninteractive sudo. Keep device details in ignored local notes and direct
account authorization prompts to the owner.
