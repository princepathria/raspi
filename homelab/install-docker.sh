#!/bin/bash
set -euo pipefail
source /etc/os-release
[[ $EUID == 0 && $VERSION_CODENAME == trixie && $(dpkg --print-architecture) == arm64 ]]
if command -v docker >/dev/null; then docker compose version; docker info >/dev/null; exit; fi
daemon='{"ip-forward-no-drop":true,"features":{"containerd-snapshotter":false},"log-driver":"local","log-opts":{"max-size":"5m","max-file":"2"}}'
if [[ -e /etc/docker/daemon.json && $(cat /etc/docker/daemon.json) != "$daemon" ]]; then
  echo 'Review existing Docker configuration first'
  exit 1
fi
key=$(mktemp)
trap 'rm -f "$key"' EXIT
curl -fsSL https://download.docker.com/linux/debian/gpg -o "$key"
gpg --show-keys --with-colons "$key" | grep -q 'fpr:::::::::9DC858229FC7DD38854AE2D88D81803C0EBFCD88:'
install -d /etc/apt/keyrings /etc/docker
install -m 644 "$key" /etc/apt/keyrings/docker.asc
echo 'deb [arch=arm64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian trixie stable' > /etc/apt/sources.list.d/docker.list
apt-get update
# Keep Tailscale subnet forwarding and avoid duplicate compressed image storage on the small card.
printf '%s\n' "$daemon" > /etc/docker/daemon.json
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-compose-plugin
docker compose version
docker info --format '{{.Driver}}'
if systemctl is-active --quiet tailscaled; then tailscale status; fi
iptables -S FORWARD
ip6tables -S FORWARD
