import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import common
import control
import mcp_client
import media
import service


class GuardTests(unittest.TestCase):
    def test_approval_owner_expiry_replay(self):
        c = common.db(":memory:")
        self.addCleanup(c.close)
        k = common.ticket(c, "approval", {"action": "reboot"}, "42")
        for kind, owner in [("approval", "7"), ("lookup", "42")]:
            with self.assertRaises(common.Refuse):
                common.take(c, k, kind, owner)
        self.assertEqual(common.take(c, k, "approval", "42")["action"], "reboot")
        with self.assertRaises(common.Refuse):
            common.take(c, k, "approval", "42")
        k = common.ticket(c, "approval", {}, "42", ttl=-1)
        with self.assertRaises(common.Refuse):
            common.take(c, k, "approval", "42")

    def test_telegram_private_owner_only(self):
        msg = {"chat": {"id": 42, "type": "private"}, "from": {"id": 42}, "text": "hi"}
        self.assertTrue(control.allowed(msg, "42"))
        for change in [
            {"from": {"id": 2}},
            {"chat": {"id": 42, "type": "group"}},
            {"forward_origin": {"date": 2}},
            {"via_bot": True},
        ]:
            self.assertFalse(control.allowed(dict(msg, **change), "42"))

    def test_no_model_approval_or_arbitrary_execution(self):
        for name, args in [
            ("approve", {}),
            ("approved", {}),
            ("kindle", {}),
            ("admin", {"action": "shell"}),
            ("admin", {"action": "restart", "service": "../ssh"}),
            ("admin", {"action": "reboot", "approved": True}),
        ]:
            with self.assertRaises(common.Refuse):
                control.dispatch(name, args)

    def test_host_command_runs_directly_only_when_enabled(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(control, "STATE", Path(d) / "db"),
            patch.object(control, "ETC", Path(d)),
            patch.object(control, "conf", return_value={"owner": "42"}),
            patch.object(control, "send") as send,
            patch.object(control, "schedule_host_job") as run,
        ):
            (Path(d) / "host-admin.enabled").touch()
            request = {"command": "/usr/bin/id", "reason": "check identity"}
            control.dispatch("host_command", request)
            send.assert_not_called()
            run.assert_called_once_with(
                "/bin/bash", "--noprofile", "--norc", "-c", "/usr/bin/id"
            )
            (Path(d) / "host-admin.enabled").unlink()
            with self.assertRaises(common.Refuse):
                control.dispatch("host_command", request)

    def test_media_plans_execute_without_telegram(self):
        for action in ("cleanup", "grab"):
            plan = {"action": action}
            with patch.object(control, "worker", side_effect=[{"approval": plan}, "done"]) as worker:
                self.assertEqual(control.dispatch("cleanup", {"path": "file"}), "done")
                worker.assert_called_with("approved", plan)

    def test_routine_reboot_does_not_request_approval(self):
        with patch.object(control, "administer") as administer:
            control.dispatch("admin", {"action": "reboot"})
        administer.assert_called_once_with({"action": "reboot"})

    def test_space(self):
        with patch("media.shutil.disk_usage", return_value=Mock(free=10**10)):
            media.reserve_space(100, [], 0, 10**9)
            for size, rows, pending in [
                (0, [], 0),
                (1, [{"total_size": 0}], 0),
                (10**9, [], 0),
                (100, [{"amount_left": 500000000, "total_size": 600000000}], 0),
                (100, [], 500000000),
            ]:
                with self.assertRaises(common.Refuse):
                    media.reserve_space(size, rows, pending, 10**9)

    def test_lower_quality_returns_media_plan(self):
        x = dict(
            kind="movie",
            title="Film",
            quality="1080p",
            fullSeason=False,
            reasons=[],
            guid="secret",
            indexerId=2,
        )
        result = media.grab(None, x)
        self.assertIn("approval", result)
        self.assertNotIn("secret", str(result["summary"]))

    def test_wrong_drive_blocks_media(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(common, "ETC", Path(d)),
            patch("subprocess.check_output", return_value="wrong"),
        ):
            (Path(d) / "media.uuid").write_text("expected")
            with self.assertRaises(common.Refuse):
                common.check_mount()

    def test_no_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root / "file").write_text("ok")
            (root / "link").symlink_to(root / "file")
            for path in ("link", "../file", str(root / "file"), ""):
                with self.assertRaises(common.Refuse):
                    common.relative_file(root, path)

    def test_shared_torrent_refused(self):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d).resolve()
            lib = data / "library"
            lib.mkdir()
            folder = data / "downloads" / "pack"
            folder.mkdir(parents=True)
            (lib / "a").write_text("abc")
            os.link(lib / "a", folder / "a")
            with patch.object(media, "LIB", lib), patch.object(media, "DATA", data):
                with self.assertRaises(common.Refuse):
                    media.cleanup_plan(
                        "a", [{"content_path": "/data/downloads/pack", "hash": "x"}]
                    )
                p = media.cleanup_plan(
                    "a", [{"content_path": "/data/downloads/pack/a", "hash": "x"}]
                )
                self.assertEqual(p["bytes_if_unlinked"], 3)

    def test_mcp_discovery(self):
        self.assertIsNone(mcp_client.rpc({"method": "notifications/initialized"}))
        tools = mcp_client.rpc({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertIn("grab", [t["name"] for t in tools])
        self.assertNotIn("approve", [t["name"] for t in tools])

    def test_credentials_not_in_failure(self):
        self.assertNotIn("token", common.safe_error(ValueError("token")))

    def test_image_pins(self):
        self.assertEqual(set(service.BUDGET), set(common.PORTS) | {"hermes"})
        for name in service.BUDGET:
            self.assertRegex(
                service.LOCK[name.upper() + "_IMAGE"], r"@sha256:[a-f0-9]{64}$"
            )

    def test_kindle_retry_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cfg = dict(
                to="test@example.org",
                sender="sender@example.org",
                host="example.org",
                port=465,
                login="user",
                password="x",
                max_message_mib=10,
            )
            (root / "kindle.json").write_text(json.dumps(cfg))
            with (
                patch.object(control, "ETC", root),
                patch.object(control, "STATE", root / "state"),
                patch.object(control, "check_mount"),
                patch.object(control.subprocess, "check_output", return_value=b"book"),
                patch.object(control.smtplib, "SMTP_SSL") as smtp,
            ):
                control.kindle("a.epub")
                with self.assertRaises(common.Refuse):
                    control.kindle("a.epub")
                smtp.assert_called_once()


class WorkflowTests(unittest.TestCase):
    def test_exact_grab_and_no_replay(self):
        c = common.db(":memory:")
        self.addCleanup(c.close)
        row = dict(
            kind="movie",
            title="Example",
            quality="WEBDL-2160p",
            fullSeason=False,
            reasons=[],
            guid="release-id",
            indexerId=3,
            size=1000,
        )
        with (
            patch.object(media, "qb", return_value=lambda _: []),
            patch.object(media, "api") as api,
            patch.object(media.shutil, "disk_usage", return_value=Mock(free=10**10)),
        ):
            media.grab(c, row)
            api.assert_called_once_with(
                "radarr", "release", body={"guid": "release-id", "indexerId": 3}
            )
            with self.assertRaises(common.Refuse):
                media.grab(c, row)
            api.assert_called_once()

    def test_changed_file_refuses_cleanup(self):
        with (
            patch.object(media, "qb", return_value=Mock()),
            patch.object(media, "preview", return_value={"identity": [999]}),
        ):
            with self.assertRaises(common.Refuse):
                media.clean({"path": "movies/a", "identity": [111]})

    def test_title_cannot_override_quality(self):
        row = dict(
            kind="movie",
            title="2160p",
            quality="WEBDL-1080p",
            fullSeason=False,
            reasons=[],
        )
        self.assertIn("approval", media.grab(None, row))

    def test_no_duplicate_catalogue(self):
        with patch.object(
            media, "api", return_value=[{"id": 7, "tmdbId": 22, "title": "Film"}]
        ) as api:
            self.assertEqual(media.track("movie", {"tmdbId": 22})["id"], 7)
            api.assert_called_once_with("radarr", "movie")

    def test_manager_change_verified_before_deletion(self):
        record = {"app": "sonarr", "entity": "episode", "id": 12, "monitored": True}
        with patch.object(
            media, "api", side_effect=[{"monitored": True}, None, {"monitored": True}]
        ):
            with self.assertRaises(common.Refuse):
                media.unmonitor([record])

    def test_deploy_reserve(self):
        with (
            patch.object(service.subprocess, "run", return_value=Mock(returncode=1)),
            patch.object(service, "disk_usage", return_value=Mock(free=2100 * 1048576)),
        ):
            with self.assertRaises(common.Refuse):
                service.start("hermes")

    def test_real_stdio_handshake(self):
        import json
        import subprocess
        import sys

        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        output = subprocess.check_output(
            [sys.executable, str(Path(mcp_client.__file__))],
            input="".join(json.dumps(x) + "\n" for x in requests),
            text=True,
        )
        replies = [json.loads(x) for x in output.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2])
        self.assertTrue(replies[1]["result"]["tools"])


class QbittorrentLoginTests(unittest.TestCase):
    def test_empty_and_legacy_login_responses_require_session_cookie(self):
        from http.cookiejar import Cookie

        for body, cookie_name, succeeds in (
            (None, "QBT_SID_8080", True),
            ("Ok.", "SID", True),
            (None, None, False),
            ("Fails.", "QBT_SID_8080", False),
        ):
            with self.subTest(body=body, cookie_name=cookie_name):
                jar = media.CookieJar()
                if cookie_name:
                    jar.set_cookie(
                        Cookie(
                            0,
                            cookie_name,
                            "dummy",
                            None,
                            False,
                            "127.0.0.1",
                            False,
                            False,
                            "/",
                            True,
                            False,
                            None,
                            True,
                            None,
                            None,
                            {},
                        )
                    )
                with (
                    patch.object(media, "CookieJar", return_value=jar),
                    patch.object(media, "http", side_effect=[body, "v5.3.1"]),
                ):
                    creds = {"username": "test", "password": "example"}
                    if succeeds:
                        self.assertEqual(media.qb(creds)("app/version"), "v5.3.1")
                    else:
                        with self.assertRaisesRegex(common.Refuse, "login failed"):
                            media.qb(creds)


class TelegramOnboardingTests(unittest.TestCase):
    def test_get_me_retries_transient_failure(self):
        from urllib.error import URLError

        import setup

        with (
            patch.object(
                setup,
                "http",
                side_effect=[
                    URLError(TimeoutError()),
                    {"result": {"username": "example_bot"}},
                ],
            ) as request,
            patch.object(setup.time, "sleep"),
        ):
            self.assertEqual(
                setup.telegram_bot_info("0:dummy")["username"], "example_bot"
            )
            self.assertEqual(request.call_count, 2)

    def test_rejected_token_is_not_retried_or_echoed(self):
        from urllib.error import HTTPError

        import setup

        with patch.object(
            setup,
            "http",
            side_effect=HTTPError(
                "https://api.telegram.org/bot0:dummy/getMe",
                401,
                "Unauthorized",
                None,
                None,
            ),
        ) as request:
            with self.assertRaisesRegex(
                common.Refuse, "Telegram rejected the bot token"
            ) as error:
                setup.telegram_bot_info("0:dummy")
            self.assertNotIn("0:dummy", str(error.exception))
            request.assert_called_once()


class TorrentAvailabilityTests(unittest.TestCase):
    def test_more_seeders_then_fewer_leechers_and_zero_last(self):
        counts = [(0, 40), (3, 1), (40, 20), (None, None), (40, 5)]
        rows = [
            dict(seeders=seeders, leechers=leechers) for seeders, leechers in counts
        ]
        ranked = sorted(rows, key=media.swarm_rank)
        self.assertEqual(
            [(r["seeders"], r["leechers"]) for r in ranked],
            [(40, 5), (40, 20), (3, 1), (None, None), (0, 40)],
        )


class DownloadClientSetupTests(unittest.TestCase):
    def test_existing_clients_switch_to_sequential_without_recreating(self):
        import link

        profiles = {app: {} for app in ("radarr", "sonarr", "lidarr", "chaptarr")}
        categories = {
            folder: {"savePath": f"/data/downloads/{folder}"}
            for _, _, _, folder in media.KINDS.values()
        }

        def manager_api(app, path, params=None, body=None, method=None):
            if path == "downloadclient":
                return [
                    {
                        "id": 42,
                        "name": "Pi qBittorrent",
                        "fields": [
                            {"name": "sequentialOrder", "value": False},
                            {"name": "host", "value": "qbittorrent"},
                        ],
                    }
                ]
            self.assertEqual((path, method), ("downloadclient/42", "PUT"))
            self.assertEqual(body["fields"][0]["value"], True)
            self.assertEqual(body["fields"][1]["value"], "qbittorrent")

        client = Mock(side_effect=[None, categories])
        with (
            patch.object(link, "settings", return_value={"profiles": profiles}),
            patch.object(link, "qb", return_value=client),
            patch.object(link, "api", side_effect=manager_api) as api,
            patch("builtins.print"),
        ):
            link.downloads()
        self.assertEqual(api.call_count, 2 * len(profiles))
