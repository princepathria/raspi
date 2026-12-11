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
