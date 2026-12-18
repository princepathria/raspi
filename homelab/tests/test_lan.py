import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import PORTS, Refuse
import publish_lan as lan


class LanTests(unittest.TestCase):
    def test_socket_boot_order(self):
        for app in (*lan.APPS, "qbittorrent"):
            unit = lan.lan_socket(app, "192.0.2.10", "wlan0")
            self.assertNotIn("network-online.target", unit)
            self.assertIn("BindToDevice=wlan0", unit)
            self.assertIn("FreeBind=yes", unit)
            self.assertIn("WantedBy=sockets.target", unit)
            self.assertIn(f"ListenStream=192.0.2.10:{PORTS[app]}", unit)

    def test_upgrade_only_known_units(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lan, "UNITS", Path(tmp)):
            backup = Path(tmp) / "backup"
            backup.mkdir()
            path = Path(tmp) / "homelab-lan@8080.socket"
            unit = lan.lan_socket("qbittorrent", "192.0.2.10", "eth0")
            legacy = unit.replace("qbittorrent\n", "qbittorrent\nWants=network-online.target\nAfter=network-online.target\n")
            path.write_text(legacy)
            for _ in range(2):
                lan.install_units({path.name: unit}, backup)
            self.assertEqual(path.read_text(), unit)
            self.assertEqual((backup / path.name).read_text(), legacy)
            path.write_text(legacy.replace("eth0", "eth1"))
            with self.assertRaises(Refuse):
                lan.install_units({path.name: unit}, backup)
