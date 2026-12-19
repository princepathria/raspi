#!/bin/bash
# Optional, UUID-pinned archive. No USB dependency in the primary media unit.
set -euo pipefail
cd /opt/homelab
export LC_ALL=C
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Run with sudo."
config=/etc/homelab/archive.uuid
service=homelab-archive.service
rule=/etc/udev/rules.d/99-homelab-archive.rules
root=/srv/archive
view=/srv/homelab-archive
folders=(movies tv music books)
state=/run/homelab-archive.mounts

primary() {
  [[ $(cat /etc/homelab/media.fsroot) == /var/lib/homelab/system-media ]] || fail "Requires system storage."
  python3 -B -c 'from common import check_mount; check_mount()'
}
verify() {
  [[ $uuid =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || fail "Expected ext4 UUID."
  dev=/dev/disk/by-uuid/$uuid
  [[ -b $dev && $(lsblk -dnro TYPE "$dev") == part ]] || fail "Partition missing."
  udevadm info -q property "$dev" | grep -x 'ID_BUS=usb' >/dev/null || fail "Expected USB."
  [[ $(blkid -p -s TYPE -o value "$dev") == ext4 && $(blkid -p -s UUID -o value "$dev") == "$uuid" ]] || fail "Wrong volume."
  if findmnt -rn -S "$(readlink -e "$dev")" >/dev/null; then fail "Already mounted elsewhere."; fi
  tune2fs -l "$dev" | grep -Ex 'Filesystem state: +clean' >/dev/null || fail "Check filesystem offline."
  [[ ! -L $root && ! -L $view ]] || fail "Unexpected mount path."
  [[ $(findmnt -no PROPAGATION -T /srv) == shared ]] || fail "Requires shared host mount propagation."
}
case ${1:-} in
  install)
    primary
    uuid=${2:?Specify the trusted USB partition UUID}
    [[ ! -e $config || $(cat "$config") == "$uuid" ]] || fail "Different archive already configured."
    if systemctl is-active --quiet "$service"; then
      echo "Archive already active."
      exit 0
    fi
    verify
    python3 -B archive.py check
    mkdir -p "$root" "$view"
    [[ -z $(ls -A "$root") ]] || fail "Archive mount directory occupied."
    for folder in "${folders[@]}"; do
      dir=$view/$folder
      [[ ! -L $dir ]] && ! mountpoint -q "$dir" || fail "Unsafe archive target."
      mkdir -p "$dir"
      # Keep a valid empty library when the USB mount is absent.
      if [[ ! -e $dir/homelab-library.txt ]]; then
        (set -C; : > "$dir/homelab-library.txt")
      fi
    done
    docker compose --env-file images.lock --env-file /etc/homelab/compose.env -f compose.yaml -f archive.yaml config --quiet
    device=$(systemd-escape --path --suffix=device "$dev")
    cat > "/etc/systemd/system/$service" <<UNIT
[Unit]
Description=Read-only removable Jellyfin libraries
BindsTo=$device
After=$device homelab-media.service
ConditionPathExists=$dev

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/opt/homelab/archive.sh mount
ExecStopPost=/opt/homelab/archive.sh unmount
TimeoutStartSec=4min
TimeoutStopSec=60s
UNIT
    printf '%s\n' "$uuid" > "$config"
    ./stack up -d --no-deps --pull never jellyfin
    python3 -B archive.py configure
    echo "ACTION==\"add\", SUBSYSTEM==\"block\", ENV{DEVTYPE}==\"partition\", ENV{ID_BUS}==\"usb\", ENV{ID_FS_TYPE}==\"ext4\", ENV{ID_FS_UUID}==\"$uuid\", TAG+=\"systemd\", ENV{SYSTEMD_WANTS}+=\"$service\"" > "$rule"
    systemctl daemon-reload
    udevadm control --reload-rules
    systemctl start "$service"
    ;;
  mount)
    primary
    uuid=$(cat "$config")
    verify
    [[ -z $(ls -A "$root") ]] || fail "Archive mount directory occupied."
    [[ ! -e $state ]] || fail "Previous mount cleanup incomplete."
    for folder in "${folders[@]}"; do
      [[ -d $view/$folder && ! -L $view/$folder ]] && ! mountpoint -q "$view/$folder" || fail "Archive target unavailable."
    done
    mount -t ext4 -o ro,noload,nodev,nosuid,noexec "$dev" "$root"
    findmnt -rn -M "$root" -o MAJ:MIN > "$state"
    findmnt -rn -M "$root" -O ro -t ext4 >/dev/null || fail "Expected read-only ext4."
    for folder in "${folders[@]}"; do
      src=$root/data/library/$folder
      [[ -d $src && $(realpath -e "$src") == "$src" ]] || fail "Missing or unsafe $folder."
      mount --bind "$src" "$view/$folder"
    done
    python3 -B archive.py scan
    ;;
  unmount)
    [[ -s $state ]] || exit 0
    for path in "$view"/{movies,tv,music,books} "$root"; do
      if mountpoint -q "$path"; then
        [[ $(findmnt -rn -M "$path" -o MAJ:MIN) == "$(cat "$state")" ]] || fail "Unexpected mount."
        if [[ -b /dev/disk/by-uuid/$(cat "$config") ]]; then
          umount "$path"
        else
          umount -l "$path"
        fi
      fi
    done
    unlink "$state"
    python3 -B archive.py refresh
    ;;
  attach) systemctl start "$service" ;;
  detach)
    systemctl stop "$service"
    if [[ -s $state ]]; then ./archive.sh unmount; fi
    if mountpoint -q "$root"; then fail "Still mounted. Check for busy files before unplugging."; fi
    echo "Archive unmounted."
    ;;
  *) fail "Usage: archive.sh install EXT4_UUID | attach | detach" ;;
esac
