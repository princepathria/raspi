import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import unittest
from unittest.mock import patch

import setup


class LauncherTests(unittest.TestCase):
    def test_media_stack_can_run_without_hermes_or_tailscale(self):
        config = setup.normalize(dict(media=["movies"], hermes=False, tailscale=False))
        self.assertEqual(setup.services(config), ["jellyfin", "qbittorrent", "prowlarr", "radarr"])
        self.assertEqual(config["access"], ["lan"])

    def test_home_assistant_is_optional_and_requires_lan_access(self):
        self.assertNotIn("home-assistant", setup.services(setup.normalize({})))
        config = setup.normalize(dict(media=[], hermes=False, home_assistant=True))
        self.assertEqual(setup.services(config), ["tailscale", "home-assistant"])
        with self.assertRaisesRegex(ValueError, "requires LAN"):
            setup.normalize(dict(home_assistant=True, access=["tailnet"]))

    def test_invalid_settings(self):
        for value in (
            {"media": ["photos"]}, {"hermes": "yes"}, {"timezone": "../../etc"},
            {"quality": 1080, "fallback": 2160}, {"routes": ["192.168.0.1/24"]},
            {"api_key": "example"}, {"indexers": "example"},
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                setup.normalize(value)

    def test_plan_does_not_connect(self):
        raw = subprocess.check_output(
            [sys.executable, "setup.py", "--config", "setup.example.json", "--plan"], text=True
        )
        self.assertIn("hermes", json.loads(raw)["services"])

    def test_first_trust_and_strict_reconnect(self):
        first, target = setup.ssh_command("raspberrypi.local", "pi-owner", first=True)
        strict, _ = setup.ssh_command("raspberrypi.local", "pi-owner", first=False)
        self.assertIn("StrictHostKeyChecking=ask", first)
        self.assertIn("StrictHostKeyChecking=yes", strict)
        self.assertEqual("pi-owner@raspberrypi.local", target)
        with self.assertRaises(ValueError):
            setup.ssh_command("-Fanything", "pi-owner")

    def test_failed_trust_stops_before_any_upload(self):
        argv = ["setup.py", "--config", "setup.example.json"]
        with patch.object(sys, "argv", argv), patch.object(setup.shutil, "which", return_value="ssh"):
            with patch.object(setup.subprocess, "run", side_effect=subprocess.CalledProcessError(255, "ssh")) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    setup.main()
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0][-1], "true")

    def test_failed_install_cleans_only_its_staging_directory(self):
        argv = ["setup.py", "--config", "setup.example.json"]
        stage = "/tmp/homelab-setup.ABC12345"
        failure = subprocess.CalledProcessError(1, "ssh")
        with patch.object(sys, "argv", argv), patch.object(setup.shutil, "which", return_value="ssh"):
            with patch.object(setup, "yes", return_value=True), patch.object(setup.subprocess, "check_output", return_value=stage):
                with patch.object(setup.subprocess, "run", side_effect=[None, None, failure, None]) as run:
                    with self.assertRaises(subprocess.CalledProcessError):
                        setup.main()
                    commands = [item.args[0] for item in run.call_args_list]
                    self.assertTrue(all("StrictHostKeyChecking=yes" in cmd for cmd in commands[1:]))
                    self.assertEqual(commands[-1][-1], "rm -rf -- " + stage)

    def test_bundle_excludes_operator_profile_and_private_files(self):
        archive = io.BytesIO()
        setup.bundle(setup.normalize({"host": "my-private-pi", "user": "operator"}), archive)
        with tarfile.open(fileobj=archive) as tar:
            self.assertIn("provision.py", tar.getnames())
            self.assertIn("home-assistant.yaml", tar.getnames())
            self.assertNotIn("setup.local.json", tar.getnames())
            profile = json.load(tar.extractfile("profile.json"))
            self.assertNotIn("host", profile)
            self.assertNotIn("user", profile)
            self.assertTrue(all(Path(name).name == name for name in tar.getnames()))


if __name__ == "__main__":
    unittest.main()
