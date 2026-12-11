#!/bin/bash
set -euo pipefail
cd /opt/homelab
install -m 644 homelab-*.service /etc/systemd/system/
printf 'd /run/homelab 0755 root root -\n' > /etc/tmpfiles.d/homelab.conf
systemd-tmpfiles --create /etc/tmpfiles.d/homelab.conf
systemctl daemon-reload
systemctl enable --now homelab-control.service
systemctl enable homelab-media.service
if [[ -s /etc/homelab/enabled ]]; then systemctl start homelab-media.service; fi
