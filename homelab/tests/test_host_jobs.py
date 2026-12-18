import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import common
import control
import host_jobs as jobs


class HostJobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for module, key, value in ((jobs, "ROOT", self.root / "jobs"), (control, "ETC", self.root)):
            p = patch.object(module, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.folder = jobs.allocate()

    def capture(self, program):
        jobs.capture(self.folder, [sys.executable, "-c", program])
        return jobs.read(self.folder.name)

    def test_real_streams_and_failure(self):
        data = self.capture("import sys; print('hello'); print('oops',file=sys.stderr); sys.exit(9)")
        self.assertEqual((data["stdout"], data["stderr"], data["exit_code"]), ("hello\n", "oops\n", 9))
        self.assertNotIn("next_cursor", data)
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)

    def test_live_pagination(self):
        first = jobs.read(self.folder.name)
        self.assertEqual(first["state"], "running")
        with patch.object(jobs, "PAGE", 5):
            self.capture("import os; os.write(1, 'abc🙂def'.encode()); os.write(2,b'123456')")
            page = jobs.read(self.folder.name, first["next_cursor"])
            last = jobs.read(self.folder.name, page["next_cursor"])
            tail = jobs.read(self.folder.name, last["next_cursor"])
            self.assertEqual(page["stdout"] + last["stdout"] + tail["stdout"], "abc🙂def")
            self.assertEqual(page["stderr"] + last["stderr"], "123456")
            self.assertNotIn("next_cursor", tail)

    def test_limits_and_expiry(self):
        with patch.object(jobs, "LIMIT", 100):
            result = self.capture("import os; os.write(1,b'a'*200000); os.write(2,b'b'*200000)")
        for key in ("stdout", "stderr"):
            self.assertTrue(result[key + "_truncated"])
            self.assertEqual(len(result[key]), 100)
        os.utime(self.folder / "done", (0, 0))
        jobs.cleanup()
        self.assertIn("error", jobs.read(self.folder.name))

    def test_gate_and_validation(self):
        args = {"job": self.folder.name}
        with self.assertRaises(common.Refuse):
            control.dispatch("host_output", args)
        (self.root / "host-admin.enabled").touch()
        self.assertEqual(control.dispatch("host_output", args)["state"], "running")
        self.assertIn("error", control.dispatch("host_output", {"job": "../etc/shadow"}))
        self.assertIn("error", control.dispatch("host_output", dict(args, cursor="-1:0")))

    def test_telegram_restart_does_not_forward_raw_job_output(self):
        msg = {"chat": {"id": 42, "type": "private"}, "from": {"id": 42},
               "text": "/restart jellyfin"}
        result = dict(job="test", state="finished", exit_code=0,
                      stdout="private output", stderr="private error")
        with patch.object(control, "dispatch", return_value=result), patch.object(control, "send") as send:
            control.handle(msg, "42")
            send.assert_called_once_with("Command completed. Check /status.")

    def test_older_completed_output_is_evicted_before_running_jobs(self):
        self.capture("print('short job')")
        running = [jobs.allocate() for _ in range(15)]
        jobs.allocate()
        self.assertFalse(self.folder.exists())
        self.assertTrue(all(folder.exists() for folder in running))
