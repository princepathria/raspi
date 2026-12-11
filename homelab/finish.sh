#!/bin/bash
# Run in an interactive SSH terminal after creating local logins.
set -euo pipefail
cd /opt/homelab
[[ $EUID == 0 && -t 0 ]] || { echo 'Use an interactive terminal and sudo.' >&2; exit 1; }
umask 077
choose() {
  local answer
  read -r -p "$1 [y/N] " answer
  [[ $answer == y || $answer == Y ]]
}
if choose 'Link your permanent qBittorrent login to the four managers?'; then
  python3 setup.py media
  python3 link.py downloads
fi
if choose 'Make the authenticated Jellyfin library available on the LAN and through the Tailscale subnet?'; then
  echo 'The current LAN addresses are listed below. Choose the reserved home LAN address.'
  ip -brief -4 address show scope global
  python3 setup.py publish
fi
if choose 'Sign in to Hermes with ChatGPT and configure free OpenRouter fallback? This refreshes the gateway.'; then
  python3 setup.py account
fi
if choose 'Enable your private Telegram bot?'; then
  python3 setup.py telegram
fi
if choose 'Set up on-demand Kindle delivery?'; then
  python3 setup.py kindle
fi
./onboarding.sh status
echo 'You can repeat this wizard and skip completed stages. Test Telegram /health and then ask for Pi storage in ordinary language.'
