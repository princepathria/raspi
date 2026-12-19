import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import usb_eject as usb
from common import Refuse


class UsbEjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "media.fsroot").write_text("/var/lib/homelab/system-media")
        (root / "archive.uuid").write_text("trusted")
        self.state = root / "state"
        self.state.write_text("8:1")
        self.part = {"type": "part", "maj:min": "8:1", "uuid": "trusted", "mountpoints": ["/srv/archive"]}
        self.disk = {"type": "disk", "tran": "usb", "children": [self.part]}
        for name, value in (("ETC", root), ("STATE", self.state)):
            p = patch.object(usb, name, value)
            p.start()
            self.addCleanup(p.stop)
        for name in ("check_mount", "settings", "http", "inspect", "output", "verify_clear"):
            p = patch.object(usb, name)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        self.settings.return_value = {"jellyfin_key": "example"}
        self.inspect.return_value = self.part
        self.http.return_value = []

    def test_only_enrolled_single_usb_partition(self):
        self.assertIs(usb.partition([self.disk], "trusted"), self.part)
        for disks in ([], [self.disk, self.disk], [dict(self.disk, tran="mmc")],
                      [dict(self.disk, children=[self.part, {}])]):
            with self.assertRaises(Refuse):
                usb.partition(disks, "trusted")
        self.part["mountpoints"] = ["/srv/media"]
        with self.assertRaises(Refuse):
            usb.partition([self.disk], "trusted")

    def test_playback_blocks(self):
        self.http.return_value = [{"NowPlayingItem": {"Id": "1"}}]
        self.assertIn("Do not unplug", usb.eject())
        self.output.assert_not_called()

    def test_still_mounted(self):
        self.assertIn("Do not unplug", usb.eject())

    def test_busy(self):
        self.output.side_effect = usb.subprocess.CalledProcessError(1, "detach")
        self.assertIn("Do not unplug", usb.eject())

    def test_success_and_repeat(self):
        def detach(*args, **kwargs):
            self.assertEqual(args[-2:], ("/opt/homelab/archive.sh", "detach"))
            self.part["mountpoints"] = []
            self.state.unlink()
        self.output.side_effect = detach
        self.assertEqual(usb.eject(), usb.SUCCESS)
        self.assertEqual(usb.eject(), usb.SUCCESS)
        self.output.assert_called_once()
        self.verify_clear.assert_called_with("8:1")
        self.verify_clear.side_effect = Refuse("Mount remains")
        self.assertIn("Do not unplug", usb.eject())

    @patch.object(usb, "jellyfin_pid", return_value=123)
    @patch.object(usb, "verify_read_only")
    def test_mount_then_repeat(self, verify, pid):
        self.part["mountpoints"] = []
        self.state.unlink()

        def attach(*args, **kwargs):
            self.assertEqual(args, ("/opt/homelab/archive.sh", "attach"))
            self.part["mountpoints"] = list(usb.ROOTS)
            self.state.write_text("8:1")

        self.output.side_effect = attach
        self.assertIn("scan requested", usb.mount())
        self.assertIn("already mounted", usb.mount())
        self.output.assert_called_once()
        self.assertEqual(verify.call_count, 4)
        verify.assert_called_with("8:1", 123, {"/archive/movies", "/archive/music",
                                               "/archive/books", "/archive/tv"})

    def test_partial_or_stale_mount(self):
        self.assertIn("Incomplete", usb.mount())
        self.part["mountpoints"] = []
        self.assertIn("/eject", usb.mount())
        self.output.assert_not_called()

    def test_unavailable_drive(self):
        self.inspect.side_effect = Refuse("Cannot identify one connected USB archive.")
        self.assertIn("Cannot identify", usb.mount())
        self.output.assert_not_called()

    def test_mount_failure(self):
        self.part["mountpoints"] = []
        self.state.unlink()
        self.output.side_effect = usb.subprocess.CalledProcessError(1, "attach")
        self.assertIn("Could not verify", usb.mount())

    @patch.object(Path, "read_text")
    def test_require_correct_device_and_ro(self, read):
        for dev, option in (("8:1", "rw"), ("8:2", "ro"), ("8:1", "ro")):
            read.return_value = f"12 3 {dev} / /archive/tv {option},noexec - ext4 /dev/test ro"
            if (dev, option) == ("8:1", "ro"):
                usb.verify_read_only("8:1", 1, {"/archive/tv"})
            else:
                with self.assertRaises(Refuse):
                    usb.verify_read_only("8:1", 1, {"/archive/tv"})
