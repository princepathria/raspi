#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  printf 'Run this installer as root (for example: sudo bash install-tailscale.sh).\n' >&2
  exit 1
fi

if [[ ! -r /etc/os-release ]]; then
  printf 'Cannot identify the operating system (/etc/os-release missing).\n' >&2
  exit 1
fi
# shellcheck disable=SC1091
. /etc/os-release
if [[ "${ID:-}" != debian || "${VERSION_CODENAME:-}" != trixie ]]; then
  printf 'This installer targets Debian 13 Trixie; found %s %s.\n' "${ID:-unknown}" "${VERSION_CODENAME:-unknown}" >&2
  exit 1
fi

: "${TAILSCALE_HOSTNAME:?Set TAILSCALE_HOSTNAME in the ignored tailscale/site.env file}"
: "${TAILSCALE_ADVERTISE_ROUTES?Set TAILSCALE_ADVERTISE_ROUTES (empty for node-only access)}"
exit_node=${TAILSCALE_EXIT_NODE:-true}
if [[ $exit_node != true && $exit_node != false ]]; then
  echo 'TAILSCALE_EXIT_NODE must be true or false.' >&2
  exit 1
fi
if [[ ! "$TAILSCALE_HOSTNAME" =~ ^[[:alnum:]][[:alnum:]-]*$ ]]; then
  printf 'Invalid TAILSCALE_HOSTNAME value.\n' >&2
  exit 1
fi
if [[ -n "$TAILSCALE_ADVERTISE_ROUTES" && ! "$TAILSCALE_ADVERTISE_ROUTES" =~ ^[[:xdigit:]:.,/]+$ ]]; then
  printf 'Invalid TAILSCALE_ADVERTISE_ROUTES value.\n' >&2
  exit 1
fi

repo_file=/etc/apt/sources.list.d/tailscale.list
key_file=/usr/share/keyrings/tailscale-archive-keyring.gpg
sysctl_file=/etc/sysctl.d/99-tailscale.conf
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

cat > "$tmpdir/99-tailscale.conf" <<'EOF'
# Required for the configured subnet route and exit node.
net.ipv4.ip_forward = 1
net.ipv6.conf.all.forwarding = 1
EOF

curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg -o "$tmpdir/tailscale.gpg"
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list -o "$tmpdir/tailscale.list"

for pair in "$key_file:$tmpdir/tailscale.gpg" "$repo_file:$tmpdir/tailscale.list"; do
  target="${pair%%:*}"
  source="${pair#*:}"
  if [[ -e "$target" ]] && ! cmp -s "$target" "$source"; then
    printf 'Existing file differs from the official Tailscale version; inspect before replacing: %s\n' "$target" >&2
    exit 1
  fi
done

if [[ -n "$TAILSCALE_ADVERTISE_ROUTES" || "$exit_node" == true ]] && [[ -e "$sysctl_file" ]] && ! cmp -s "$sysctl_file" "$tmpdir/99-tailscale.conf"; then
  printf 'Existing sysctl config differs; inspect before replacing: %s\n' "$sysctl_file" >&2
  exit 1
fi

install -d -m 0755 /usr/share/keyrings
install -m 0644 "$tmpdir/tailscale.gpg" "$key_file"
install -m 0644 "$tmpdir/tailscale.list" "$repo_file"
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y tailscale

if [[ -n "$TAILSCALE_ADVERTISE_ROUTES" || "$exit_node" == true ]]; then
  install -m 0644 "$tmpdir/99-tailscale.conf" "$sysctl_file"
  sysctl -p "$sysctl_file"
fi
systemctl enable --now tailscaled

printf '\nTailscale is installed. Follow the sign-in link on this computer if Tailscale requests authentication. Approve any requested routing capabilities in the admin console.\n'
tailscale up \
  --hostname="$TAILSCALE_HOSTNAME" \
  --advertise-routes="$TAILSCALE_ADVERTISE_ROUTES" \
  --advertise-exit-node="$exit_node"
