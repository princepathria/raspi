#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
site_config="$repo_root/tailscale/site.env"

if [[ ! -f "$site_config" ]]; then
  printf 'Create the ignored local settings file first: cp tailscale/site.env.example tailscale/site.env\n' >&2
  exit 1
fi

# shellcheck disable=SC1090
source "$site_config"
: "${PI_SSH_TARGET:?Set PI_SSH_TARGET in tailscale/site.env}"
: "${TAILSCALE_HOSTNAME:?Set TAILSCALE_HOSTNAME in tailscale/site.env}"
: "${TAILSCALE_ADVERTISE_ROUTES:?Set TAILSCALE_ADVERTISE_ROUTES in tailscale/site.env}"

if [[ ! "$PI_SSH_TARGET" =~ ^[[:alnum:]_.@:-]+$ ]]; then
  printf 'Invalid PI_SSH_TARGET value.\n' >&2
  exit 1
fi
if [[ ! "$TAILSCALE_HOSTNAME" =~ ^[[:alnum:]][[:alnum:]-]*$ ]]; then
  printf 'Invalid TAILSCALE_HOSTNAME value.\n' >&2
  exit 1
fi
if [[ ! "$TAILSCALE_ADVERTISE_ROUTES" =~ ^[[:xdigit:]:.,/]+$ ]]; then
  printf 'Invalid TAILSCALE_ADVERTISE_ROUTES value.\n' >&2
  exit 1
fi

printf -v remote_command 'sudo -n env TAILSCALE_HOSTNAME=%q TAILSCALE_ADVERTISE_ROUTES=%q bash -s' \
  "$TAILSCALE_HOSTNAME" "$TAILSCALE_ADVERTISE_ROUTES"
ssh "$PI_SSH_TARGET" "$remote_command" < "$repo_root/scripts/install-tailscale.sh"
