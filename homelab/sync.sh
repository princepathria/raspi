#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
target=${1:?verified Pi SSH alias}
COPYFILE_DISABLE=1 tar --no-xattrs -cf - README.md tests/test_stack.py *.py *.sh *.service *.yaml images.lock SOUL.md stack | ssh -o StrictHostKeyChecking=yes "$target" 'sudo -n install -d -m 755 /opt/homelab && sudo -n tar --no-same-owner -xf - -C /opt/homelab && sudo -n install -d -m 755 /opt/homelab/bridge/socket && sudo -n install -m 644 /opt/homelab/mcp_client.py /opt/homelab/bridge/client.py'
