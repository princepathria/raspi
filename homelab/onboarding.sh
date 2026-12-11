#!/bin/bash
# Interactive Pi setup. Each stage can be repeated separately.
set -euo pipefail
cd /opt/homelab
[[ $EUID == 0 ]]
case "${1:-}" in
  account|telegram|kindle|media|publish) exec python3 setup.py "$1" ;;
  link)
    python3 link.py downloads
    python3 link.py indexers
    python3 link.py feeds ;;
  status) ./stack ps; df -h / /srv/media ;;
  *) echo 'Choose account, telegram, kindle, media, link, publish or status.'; exit 2 ;;
esac
