import unittest
from unittest.mock import patch

import setup
from common import Refuse


class TelegramConfirmationTests(unittest.TestCase):
    def test_requires_complete_yes_regardless_of_case(self):
        for answer in ("YES", "Yes", "yes", "y", "no", "yesterday"):
            with self.subTest(answer=answer), \
                    patch.object(setup, "ask", side_effect=["0:dummy", "42", answer]), \
                    patch.object(setup, "telegram_bot_info", return_value={"username": "test_bot"}), \
                    patch.object(setup, "save") as save, \
                    patch.object(setup.subprocess, "run") as run:
                if answer.lower() == "yes":
                    setup.telegram()
                    save.assert_called_once()
                    run.assert_called_with(["systemctl", "restart", "homelab-control.service"], check=True)
                else:
                    with self.assertRaisesRegex(Refuse, "not saved"):
                        setup.telegram()
                    save.assert_not_called()
                    run.assert_not_called()
