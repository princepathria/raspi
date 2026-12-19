#!/bin/bash
# Optional, session-only access to a trusted previous homelab USB volume.
set -euo pipefail
cd /opt/homelab
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Run with sudo."
[[ $(cat /etc/homelab/media.fsroot) == /var/lib/homelab/system-media ]] || fail "Requires system storage."
python3 -c 'from common import check_mount; check_mount()'
exec 9>/run/homelab-archive.lock
flock -n 9 || fail "Another archive operation is running."
root=/srv/archive
uuid=${2:-}
[[ $# == 2 && $uuid =~ ^[0-9a-fA-F-]{36}$ ]] || fail "Usage: archive.sh attach|detach EXT4_UUID"
[[ ! -L $root ]] || fail "Unexpected archive symlink."
case "$1" in
  attach)
    if ! mountpoint -q "$root"; then
      dev=$(readlink -e "/dev/disk/by-uuid/$uuid") || fail "Drive missing."
      [[ $(lsblk -dnro TRAN "$dev") == usb || $(lsblk -srno TRAN "$dev" | xargs) == usb ]] || fail "Expected USB."
      [[ $(lsblk -dnro FSTYPE "$dev") == ext4 ]] || fail "Expected ext4."
      if findmnt -rn -S "$dev" >/dev/null; then fail "Already mounted elsewhere."; fi
      mkdir -p "$root"
      [[ -z $(ls -A "$root") ]] || fail "Archive directory is occupied."
      mount -t ext4 -o ro,noload,nodev,nosuid,noexec "$dev" "$root"
    fi
    ;;
  detach) mountpoint -q "$root" || fail "No archive mounted." ;;
  *) fail "Choose attach or detach." ;;
esac
[[ $(findmnt -nro UUID -M "$root") == "$uuid" ]] || fail "Unexpected archive UUID."
if [[ $1 == attach ]]; then
  findmnt -rn -M "$root" -O ro -t ext4 >/dev/null || fail "Expected read-only ext4."
  [[ -d $root/data/library && ! -L $root/data && ! -L $root/data/library ]] || fail "Missing or unsafe library. Run detach."
  ./stack -f compose.yaml -f archive.yaml up -d --no-deps jellyfin
else
  ./stack -f compose.yaml up -d --no-deps --force-recreate jellyfin
  umount "$root"
  echo "Archive unmounted."
fi
