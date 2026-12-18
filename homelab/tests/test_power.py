import subprocess
import unittest
from unittest.mock import patch

import control
import mcp_client


class PowerTests(unittest.TestCase):
    def test_active_and_historical(self):
        for bit, flag in enumerate(control.POWER_FLAGS):
            for offset, period in ((0, "now"), (16, "since_boot")):
                with patch.object(control, "run", return_value=f"throttled={1 << (bit + offset):#x}") as run:
                    power = control.power_status()
                    run.assert_called_once_with("/usr/bin/vcgencmd", "get_throttled", timeout=4)
                    self.assertTrue(power[period][flag])
                    self.assertEqual(sum(sum(power[k].values()) for k in ("now", "since_boot")), 1)

    def test_telegram(self):
        with patch.object(control, "run", return_value="throttled=0x50000"):
            report = control.shortcut("power", "")
            self.assertIn("Now: no power or throttling flags", report)
            self.assertIn("Since boot: undervoltage, throttled", report)
        with patch.object(control, "run", return_value="throttled=0x0"):
            self.assertFalse(any(control.power_status()["since_boot"].values()))

    def test_failures_are_unknown(self):
        for failure in (FileNotFoundError(), subprocess.TimeoutExpired("cmd", 4),
                        subprocess.CalledProcessError(1, "cmd")):
            with patch.object(control, "run", side_effect=failure):
                self.assertIn("error", control.power_status())
        with patch.object(control, "run", return_value="unexpected"):
            self.assertIn("error", control.power_status())

    def test_mcp_health_with_unavailable_services(self):
        def run(cmd, *args, **kwargs):
            if cmd == "/usr/bin/vcgencmd":
                return "throttled=0x50005"
            raise FileNotFoundError()
        with patch.object(control, "run", run), patch.object(control, "check_mount", side_effect=OSError):
            power = control.dispatch("health", {})["power"]
            self.assertTrue(power["now"]["undervoltage"])
            self.assertTrue(power["now"]["throttled"])
            self.assertIn("undervoltage", mcp_client.schema("health")["description"])
