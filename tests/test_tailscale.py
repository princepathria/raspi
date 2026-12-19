"""Run installer validation without requiring root or touching networking."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("bash"), "requires bash")
class TailscaleSettings(unittest.TestCase):
    def test_exit_node(self):
        script = (Path(__file__).resolve().parents[1] / "scripts/install-tailscale.sh").read_text()
        validation = script[script.index(': "${TAILSCALE_HOSTNAME'):script.index("repo_file=")]
        for setting, routes, expected in [
            ("true", "192.0.2.0/24", "true"),
            ("false", "", "false"),
            (None, "", "true"),
            ("invalid", "", None),
        ]:
            with self.subTest(setting=setting):
                env = dict(os.environ, TAILSCALE_HOSTNAME="test-pi", TAILSCALE_ADVERTISE_ROUTES=routes)
                env.pop("TAILSCALE_EXIT_NODE", None)
                env.pop("exit_node", None)
                if setting is not None:
                    env["TAILSCALE_EXIT_NODE"] = setting
                result = subprocess.run(
                    ["bash", "-euc", validation + 'echo "$exit_node"'],
                    env=env, capture_output=True, text=True,
                )
                if expected is None:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("TAILSCALE_EXIT_NODE", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), expected)
