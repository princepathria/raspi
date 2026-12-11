# Raspberry Pi home server

Configuration and operating notes for a Raspberry Pi 4B with 8 GB RAM running a clean, headless Debian GNU/Linux 13 (Trixie) installation. The goal is to make its setup repeatable and give future maintainers a reliable record of how the Pi is configured.

This repository is being brought under active maintenance. Treat it as the source of truth for **reviewed configuration**, not as a place to commit live databases, leases, credentials, or other private runtime state.

## Start here

1. Read [the Codex maintainer instructions](AGENTS.md).
2. Read [the fresh install and first boot guide](docs/first-boot.md).
3. Follow [SSH key setup](docs/ssh-access.md) for remote shell access.
4. Review [the public inventory](docs/inventory.md). If present, read the ignored `docs/inventory.local.md` for this checkout's private host details.
5. Before applying a change, back up the service data on the Pi and follow the service's documented rollback steps.

## Current scope

The active project covers native Tailscale and the [containerised media and Hermes stack](homelab/README.md). See the [owner guide](docs/media.md) for playback, Telegram, books and indexers. The repo also contains older Pi-hole, Homebridge, OpenClaw, Watchtower, Beaver Habits, and dnscrypt-proxy files; they are parked and must not be deployed as part of the baseline. See [the Tailscale runbook](tailscale/README.md) and [verified inventory](docs/inventory.md).

## Install Tailscale

From this checkout on the Mac, run `./scripts/deploy-tailscale.sh`. On the Pi, run `./scripts/deploy-tailscale.sh --local` from a checkout there. On a fresh checkout, [create the local settings file first](tailscale/README.md#configure-local-settings).

## Safe operating rules

- Never commit passwords, API keys, Tailscale auth keys, SSH private keys, `.env` files, Pi-hole databases, DHCP leases, logs, or backups.
- Keep deployable configuration and live application state separate.
- Pin container images to a reviewed version or digest before depending on them. Do not rely on automatic upgrades for critical services.
- Make one service change at a time, record the backup and rollback plan, and verify health after deployment.
- Do not enable Pi-hole DHCP or change router DNS until the network plan and recovery path are confirmed.

## Validation

Run `./scripts/check-repo.sh` before submitting configuration changes. The script checks repository hygiene and validates Docker Compose files when the Docker Compose plugin is installed. Tests and deployment checks are described in [the maintenance guide](docs/maintenance.md).

## Repository layout

- `docs/` — install, recovery, inventory, and maintenance procedures.
- `scripts/` — local checks and Tailscale setup automation.
- Service directories — service-specific configuration and operational notes.

## Pi access

Do not put credentials in this repository or chat. For interactive administration, use SSH from your Mac with a dedicated SSH key and a regular Pi account with sudo. Raspberry Pi Connect is useful for browser-based access, but it does not automatically give this development environment a shell on the Pi. See [SSH and access](docs/first-boot.md#remote-access).
