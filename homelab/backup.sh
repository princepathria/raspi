#!/bin/bash
# Run on the Mac after arranging a maintenance window. No media is copied.
set -euo pipefail
umask 077
host=${1:?verified Pi SSH alias}
[[ $host =~ ^[a-zA-Z0-9_-]+$ ]]
dir="$HOME/PiBackups/$host/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$dir"
ssh -o StrictHostKeyChecking=yes "$host" 'sudo -n bash -s' > "$dir/state.part" <<'REMOTE'
set -euo pipefail
cd /opt/homelab
mapfile -t services < <(./stack ps --services --status running)
bot=0
systemctl is-active --quiet homelab-control && bot=1
restore() {
  if ((${#services[@]})); then ./stack start "${services[@]}" >&2; fi
  if ((bot)); then systemctl start homelab-control; fi
}
trap restore EXIT
if ((bot)); then systemctl stop homelab-control; fi
if ((${#services[@]})); then ./stack stop "${services[@]}" >&2; fi
tar --exclude=var/lib/homelab/cache -C / -czf - etc/homelab etc/fstab opt/homelab var/lib/homelab
REMOTE
tar -tzf "$dir/state.part" >/dev/null
mv "$dir/state.part" "$dir/state.tgz"
shasum -a 256 "$dir/state.tgz" > "$dir/SHA256"
echo "Verified private archive in $dir"
