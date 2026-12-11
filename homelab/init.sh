#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 && $(pwd -P) == /opt/homelab ]]
umask 077
install -d -m 755 /etc/homelab /var/lib/homelab /run/homelab
install -d -m 700 -o 11002 -g 11002 /var/lib/homelab/hermes
install -d -m 700 -o 11001 -g 11001 /var/lib/homelab/worker
h=/var/lib/homelab/hermes
for f in hermes.yaml SOUL.md; do
  dest=$f; [[ $f == hermes.yaml ]] && dest=config.yaml
  [[ -e "$h/$dest" ]] || install -o 11002 -g 11002 -m 600 "$f" "$h/$dest"
done
if [[ ! -e /etc/homelab/api.key ]]; then openssl rand -hex 32 > /etc/homelab/api.key; fi
if [[ ! -e "$h/.env" ]]; then
  printf 'API_SERVER_KEY=%s\n' "$(cat /etc/homelab/api.key)" > "$h/.env"
  chown 11002:11002 "$h/.env"
fi
./stack config -q
if [[ ${1:-} == media ]]; then
  uuid=$(findmnt -n -o UUID -M /srv/media)
  [[ -n $uuid && $(findmnt -n -o FSTYPE -M /srv/media) == ext4 ]]
  if [[ -e /etc/homelab/media.uuid ]]; then
    [[ $(cat /etc/homelab/media.uuid) == "$uuid" ]]
  else
    echo "$uuid" > /etc/homelab/media.uuid
    chmod 644 /etc/homelab/media.uuid
  fi
  for p in /srv/media/data{,/downloads,/library,/downloads/{incomplete,movies,tv,music,books},/library/{movies,tv,music,books}} /var/lib/homelab/{jellyfin,cache,qbittorrent,prowlarr,radarr,sonarr,lidarr,chaptarr}; do
    [[ ! -L "$p" ]]
    [[ -d "$p" ]] || install -d -m 750 -o 11001 -g 11001 "$p"
  done
  q=/var/lib/homelab/qbittorrent/qBittorrent
  if [[ ! -e "$q/qBittorrent.conf" ]]; then
    install -d -m 750 -o 11001 -g 11001 "$q"
    install -m 600 -o 11001 -g 11001 /dev/stdin "$q/qBittorrent.conf" <<'CONF'
[Network]
PortForwardingEnabled=false

[Preferences]
Connection\UPnP=false
WebUI\Address=*
WebUI\Port=8080

[BitTorrent]
Session\DefaultSavePath=/data/downloads/
Session\TempPath=/data/downloads/incomplete/
Session\TempPathEnabled=true
Session\MaxActiveDownloads=1
Session\QueueingSystemEnabled=true
Session\Preallocation=true
CONF
  fi
fi
