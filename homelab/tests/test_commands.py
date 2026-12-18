import unittest
from unittest.mock import patch

import control


class Commands(unittest.TestCase):
    def test_owner_menu(self):
        with patch.object(control, "telegram") as api:
            control.register_commands("42")
            self.assertEqual(api.call_args.kwargs["scope"], {"type": "chat", "chat_id": 42})
            self.assertEqual([x["command"] for x in api.call_args.kwargs["commands"]], list(control.COMMANDS))

    def test_owner_only(self):
        msg = {"chat": {"type": "private", "id": 42}, "from": {"id": 42}, "text": "/reboot pi"}
        with patch.object(control, "dispatch") as call, patch.object(control, "send"):
            control.handle(msg, "7")
            control.handle(dict(msg, forward_origin={"type": "user"}), "42")
            call.assert_not_called()
            call.return_value = "scheduled"
            control.handle(msg, "42")
            call.assert_called_once_with("admin", {"action": "reboot"})

    def test_menu_taps_do_not_change_state(self):
        with patch.object(control, "dispatch") as call, patch.object(control, "kindle") as book:
            for cmd in ("track", "grab", "restart", "reboot", "kindle", "resend"):
                self.assertIn("/" + cmd, control.shortcut(cmd, ""))
            control.shortcut("restart", "jellyfin; reboot")
            control.shortcut("reboot", "now")
            call.assert_not_called()
            book.assert_not_called()
            control.shortcut("restart", "jellyfin")
            call.assert_called_once_with("admin", {"action": "restart", "service": "jellyfin"})

    def test_selection_flow(self):
        code = "0123456789abcdef"
        with patch.object(control, "dispatch") as call:
            call.return_value = [dict(title="A Film", selection=code)]
            self.assertIn("/track " + code, control.shortcut("search", "movie A Film"))
            call.assert_called_with("lookup", {"kind": "movie", "term": "A Film"})
            call.return_value = dict(title="A Film", id=10)
            self.assertIn("ID 10", control.shortcut("track", code))
            call.return_value = [dict(title="A Film", selection=code, seeders=4)]
            self.assertIn("/grab " + code, control.shortcut("releases", "movie 10"))
            call.assert_called_with("releases", {"kind": "movie", "item_id": "10"})
            call.return_value = {"submitted": {"title": "A Film"}}
            self.assertIn("/queue", control.shortcut("grab", code))
            call.assert_called_with("grab", {"selection": code})

    def test_queue_and_limits(self):
        row = dict(progress=0.5, name="Film", dlspeed=1048576, eta=120, state="downloading")
        self.assertIn("50.0% · 1.00 MiB/s · ETA 2m", control.format_row(row))
        self.assertLess(len(control.format_results(["a" * 100] * 100)), 3900)
