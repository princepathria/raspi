#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
site_config="$repo_root/tailscale/site.env"
installer="$repo_root/scripts/install-tailscale.sh"

case "${1:-}" in
  -h|--help)
    printf 'Usage: %s [--local]\n' "${0##*/}"
    printf 'Run from your Mac over SSH, or use --local on the Pi. Both read tailscale/site.env.\n'
    exit 0
    ;;
  ''|--local)
    if (( $# > 1 )); then
      printf 'Pass only --local or --help.\n' >&2
      exit 2
    fi
    ;;
  *)
    printf 'Unknown option. Run with --help for usage.\n' >&2
    exit 2
    ;;
esac

if [[ ! -f "$site_config" ]]; then
  printf 'Create the ignored local settings file first: cp tailscale/site.env.example tailscale/site.env\n' >&2
  exit 1
fi

# This is a shell file. Only load settings you created or reviewed.
# shellcheck disable=SC1090
source "$site_config"
: "${TAILSCALE_HOSTNAME:?Set TAILSCALE_HOSTNAME in tailscale/site.env}"
: "${TAILSCALE_ADVERTISE_ROUTES:?Set TAILSCALE_ADVERTISE_ROUTES in tailscale/site.env}"

if [[ ! "$TAILSCALE_HOSTNAME" =~ ^[[:alnum:]][[:alnum:]-]*$ ]]; then
  printf 'Invalid TAILSCALE_HOSTNAME value.\n' >&2
  exit 1
fi
if [[ ! "$TAILSCALE_ADVERTISE_ROUTES" =~ ^[[:xdigit:]:.,/]+$ ]]; then
  printf 'Invalid TAILSCALE_ADVERTISE_ROUTES value.\n' >&2
  exit 1
fi

if [[ "${1:-}" == --local ]]; then
  exec sudo env TAILSCALE_HOSTNAME="$TAILSCALE_HOSTNAME" \
    TAILSCALE_ADVERTISE_ROUTES="$TAILSCALE_ADVERTISE_ROUTES" bash "$installer"
fi

: "${PI_SSH_TARGET:?Set PI_SSH_TARGET in tailscale/site.env}"
if [[ ! "$PI_SSH_TARGET" =~ ^[[:alnum:]_][[:alnum:]_.@:-]*$ ]]; then
  printf 'Invalid PI_SSH_TARGET value.\n' >&2
  exit 1
fi

printf -v remote_command 'sudo -n env TAILSCALE_HOSTNAME=%q TAILSCALE_ADVERTISE_ROUTES=%q bash -s' \
  "$TAILSCALE_HOSTNAME" "$TAILSCALE_ADVERTISE_ROUTES"
exec ssh -o StrictHostKeyChecking=yes "$PI_SSH_TARGET" "$remote_command" < "$installer"
