import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import provision
from common import Refuse


class StorageProvisionTests(unittest.TestCase):
    def test_usb_candidates_exclude_mounted_and_unidentified_devices(self):
        def disk(transport, mount=None, uuid="1234-5678"):
            return {
                "type": "disk", "tran": transport, "mountpoints": [None],
                "children": [{"type": "part", "uuid": uuid, "fstype": "vfat",
                              "mountpoints": [mount]}],
            }

        fixture = [disk("usb", "/"), disk("mmc"), disk("usb", uuid=None), disk("usb")]
        with patch.object(provision, "output", return_value=json.dumps({"blockdevices": fixture})):
            self.assertEqual(provision.usb_devices(), [(fixture[-1], fixture[-1]["children"][0])])

    def test_selected_usb_format_survives_interruption_without_reapproval(self):
        partition = dict(name="/dev/sda1", size="32G", fstype="vfat", uuid="1234-5678")
        disk = dict(model="USB test device")
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "provision.json"
            with patch.object(os, "fchown"), patch.object(provision, "STATE", receipt), patch.object(
                provision, "usb_devices", return_value=[(disk, partition)]
            ), patch("builtins.input", side_effect=["/dev/sda1", "ERASE-1234-5678"]) as prompt:
                first = provision.storage_plan("usb", {})
                resumed = provision.storage_plan("usb", json.loads(receipt.read_text()))
            self.assertEqual(first, resumed)
            self.assertEqual(prompt.call_count, 2)
            self.assertTrue(first["format"])
            self.assertNotEqual(first["uuid"], first["original"])

    def test_wrong_confirmation_does_not_write_storage_receipt(self):
        partition = dict(name="/dev/sda1", size="32G", fstype="vfat", uuid="1234-5678")
        with patch.object(provision, "usb_devices", return_value=[({"model": "USB"}, partition)]):
            with patch("builtins.input", side_effect=["/dev/sda1", "yes"]), patch.object(
                provision, "store"
            ) as store, self.assertRaises(Refuse):
                provision.storage_plan("usb", {})
            store.assert_not_called()

    def test_low_space_stops_torrents(self):
        with patch.object(provision, "check_mount"), patch.object(provision, "qb") as client:
            with patch.object(provision.shutil, "disk_usage") as disk:
                disk.return_value.free = provision.SYSTEM_RESERVE
                client.return_value.return_value = [{"state": "downloading"}]
                provision.space_guard()
                client.return_value.assert_called_with("torrents/stop", hashes="all")

    def test_high_space_does_not_contact_downloader(self):
        with patch.object(provision, "check_mount"), patch.object(provision, "qb") as client:
            with patch.object(provision.shutil, "disk_usage") as disk:
                disk.return_value.free = provision.SYSTEM_RESERVE * 3
                provision.space_guard()
                client.assert_not_called()

    def test_tailnet_waits_for_device_outside_early_boot(self):
        unit = provision.tailnet_socket("100.64.0.1", 8096)
        self.assertIn("DefaultDependencies=no", unit)
        self.assertIn("WantedBy=sys-subsystem-net-devices-tailscale0.device", unit)
        self.assertIn("BindToDevice=tailscale0", unit)
        self.assertNotIn("sockets.target", unit)
        self.assertNotIn("network-online.target", unit)

    def test_guard_drops_numeric_ids_before_python(self):
        unit = provision.guard_service()
        self.assertNotIn("User=", unit)
        self.assertIn("setpriv --reuid=11001 --regid=11001 --clear-groups /usr/bin/python3", unit)


class HomeAssistantProvisionTests(unittest.TestCase):
    def test_install_and_repeat_preserve_configuration_and_use_separate_project(self):
        hosts = [("lan", "192.168.1.2", "eth0"), ("tailnet", "100.64.0.2", "tailscale0")]
        profile = {"access": ["lan", "tailnet"]}
        state = {"urls": {"jellyfin": ["http://example.test:8096"]}}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.object(provision, "HA_CONFIG", root / "config"),
                patch.object(provision, "INSTALL", root / "install"),
                patch.object(provision.shutil, "disk_usage") as disk,
                patch.object(provision, "addresses", return_value=hosts),
                patch.object(provision, "output", return_value=""),
                patch.object(provision, "home_assistant_ready", return_value=True),
                patch.object(provision, "confirm_home_assistant_http") as confirm_http,
                patch.object(provision, "publish") as publish,
                patch.object(provision, "store"),
                patch.object(provision, "run") as run,
                patch.object(os, "fchown"),
            ):
                disk.return_value.free = 20 * 1024**3
                provision.install_home_assistant(profile, state)
                config = root / "config" / "configuration.yaml"
                self.assertIn("server_host: 127.0.0.1", config.read_text())
                self.assertIn("      - demo.demo", config.read_text())
                config.write_text("# Owner settings\n")
                provision.install_home_assistant(profile, state)
                self.assertEqual(config.read_text(), "# Owner settings\n")
                self.assertTrue(state["home_assistant"])
                confirm_http.assert_called_once()
                publish.assert_called_with(profile, ["home-assistant"], state,
                                           {"home-assistant": 8123}, append=True)
                for call in run.call_args_list:
                    self.assertEqual(call.args[:4],
                                     ("docker", "compose", "-p", "homelab-home-assistant"))

    def test_existing_service_listener_metadata_is_preserved(self):
        state = {"urls": {"jellyfin": ["http://example.test:8096"]},
                 "listeners": ["homelab-access-lan-8096.socket"]}
        with patch.object(provision, "addresses", return_value=[]), patch.object(
            provision, "run"
        ), patch.object(provision, "store"):
            provision.publish({}, ["home-assistant"], state, {"home-assistant": 8123}, append=True)
        self.assertEqual(state["urls"]["jellyfin"], ["http://example.test:8096"])
        self.assertEqual(state["listeners"], ["homelab-access-lan-8096.socket"])

    def test_initial_http_settings_survive_home_assistant_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            storage = config / ".storage"
            storage.mkdir()
            path = storage / "http"
            pending = {"server_host": ["127.0.0.1"], "server_port": 8123, "error": None}
            settings = {"key": "http", "version": 3, "data": {
                "stable": {"server_port": 8123}, "pending": pending, "yaml_migration_done": True,
            }}
            path.write_text(json.dumps(settings))
            with patch.object(provision, "HA_CONFIG", config), patch.object(os, "fchown"), patch.object(
                provision, "run"
            ) as run, patch.object(provision, "wait_for_home_assistant"):
                provision.confirm_home_assistant_http(("docker", "compose"))
                persisted = json.loads(path.read_text())
                self.assertEqual(persisted["data"]["stable"], {**pending, "error_message": None})
                self.assertIsNone(persisted["data"]["pending"])
                self.assertEqual([call.args[-2] for call in run.call_args_list], ["stop", "start"])
