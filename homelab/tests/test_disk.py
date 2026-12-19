import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import control
import usb_eject


class DiskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "archive.uuid").write_text("enrolled")
        self.state = root / "state"
        for obj, key, value in ((control, "ETC", root), (control, "DATA", root),
                                (usb_eject, "STATE", self.state)):
            change = patch.object(obj, key, value)
            change.start()
            self.addCleanup(change.stop)
        self.part = {"type": "part", "maj:min": "8:1", "uuid": "enrolled", "size": 15 * 2**30,
                     "mountpoints": []}
        self.disks = [{"type": "disk", "tran": "usb", "children": [self.part]}]
        self.service = "inactive"
        def run(cmd, *args, **kwargs):
            if cmd == "lsblk":
                return json.dumps({"blockdevices": self.disks})
            self.assertEqual(cmd, "systemctl")
            self.assertEqual(args[0], "show")
            return self.service
        for key, effect in (("run", run), ("check_mount", None)):
            change = patch.object(control, key, side_effect=effect)
            change.start()
            self.addCleanup(change.stop)

    def test_ejected_never_reads_unmounted_path(self):
        with patch.object(control, "usage_line", return_value="system usage") as usage:
            result = control.shortcut("disk", "")
            usage.assert_called_once_with("/")
        self.assertIn("Connected, ejected", result)
        self.assertIn("15.0 GiB partition", result)
        self.assertIn("/mount", result)

    def test_other_drive_does_not_count(self):
        self.part["uuid"] = "other"
        self.assertIn("Disconnected", control.disk_report())

    def test_missing_config(self):
        (control.ETC / "archive.uuid").unlink()
        self.assertIn("Not configured", control.disk_report())

    def test_failed_mount_is_not_ejected(self):
        self.service = "failed"
        self.assertIn("mount not ready", control.disk_report())

    def test_partial_mount_does_not_report_capacity(self):
        self.part["mountpoints"] = ["/srv/archive"]
        self.assertIn("Status unavailable", control.disk_report())

    @unittest.skipUnless(hasattr(os, "O_DIRECTORY"), "Linux directory descriptors")
    def test_mounted_and_concurrent_detach(self):
        self.part["mountpoints"] = list(usb_eject.ROOTS)
        self.state.write_text("8:1")
        with patch("usb_eject.verify_read_only") as verify, patch("control.os.open", return_value=42), \
                patch("control.os.close") as close, patch("control.os.fstat"), \
                patch("control.device_number", side_effect=["8:1", "179:2"]), \
                patch("control.usage_line", return_value="USB usage") as usage:
            self.assertIn("mounted read-only", control.archive_report())
            with self.assertRaises(usb_eject.Refuse):
                control.archive_report()
            verify.assert_called_with("8:1", 1, usb_eject.ROOTS)
            usage.assert_called_once_with(42)
            self.assertEqual(close.call_count, 2)
