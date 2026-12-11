#!/bin/bash
set -euo pipefail
dev=${1:?USB partition}
uuid=${2:?existing FAT UUID}
[[ $EUID == 0 && ${3:-} == "ERASE-$uuid" && $dev =~ ^/dev/sd[a-z]+[0-9]+$ ]]
[[ $(blkid -s UUID -o value "$dev") == "$uuid" && $(blkid -s TYPE -o value "$dev") == vfat ]]
[[ $(lsblk -dnro TRAN "/dev/$(lsblk -dnro PKNAME "$dev")") == usb ]]
[[ -z $(lsblk -dnro MOUNTPOINTS "$dev") ]]
! grep -qE "[[:space:]]/srv/media[[:space:]]|UUID=$uuid[[:space:]]" /etc/fstab || exit 1
mkdir -p /srv/media
[[ -z $(ls -A /srv/media) ]]
# No force flag. Refuse a busy partition even if its identity was correct.
mkfs.ext4 -m 1 -L MEDIA "$dev"
udevadm settle
new=$(blkid -p -s UUID -o value "$dev")
[[ $new =~ ^[a-f0-9-]{36}$ ]]
printf '\nUUID=%s /srv/media ext4 defaults,nofail,nodev,nosuid,noexec,x-systemd.device-timeout=8s 0 2\n' "$new" >> /etc/fstab
systemctl daemon-reload
mount /srv/media
[[ $(findmnt -n -o UUID -M /srv/media) == "$new" ]]
df -h /srv/media
