#!/bin/bash
set -euo pipefail
umask 077
host=${1:?verified Pi SSH alias}
[[ $host =~ ^[a-zA-Z0-9_-]+$ ]]
dir="$HOME/PiBackups/$host/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$dir"
ssh -o StrictHostKeyChecking=yes "$host" 'cd /opt/homelab && sudo -n python3 snapshot.py' > "$dir/config.part"
tar -tzf "$dir/config.part" >/dev/null
mv "$dir/config.part" "$dir/config.tgz"
shasum -a 256 "$dir/config.tgz" > "$dir/SHA256"
echo "Verified online configuration archive in $dir"
