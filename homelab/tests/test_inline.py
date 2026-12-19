from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import common
import control
import media


class InlineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.api = Mock()
        for key, value in (("STATE", self.root / "state"), ("telegram", self.api)):
            p = patch.object(control, key, value)
            p.start()
            self.addCleanup(p.stop)
        self.identity = ["a" * 40, 123, "Film", "/data/downloads/Film"]
        self.row = dict(identity=self.identity, name="Film", state="downloading",
                        progress=.2, dlspeed=400, eta=10)

    def find(self, label):
        keys = self.api.call_args.kwargs["reply_markup"]["inline_keyboard"]
        data = next(b["callback_data"] for line in keys for b in line if label in b["text"])
        self.assertLessEqual(len(data.encode()), 64)
        return data

    def tap(self, data, sender=42, chat="private"):
        control.callback({"id": "test", "data": data, "from": {"id": sender},
                          "message": {"chat": {"type": chat, "id": 42}}}, "42")

    def test_eject_is_private_confirmed_and_single_use(self):
        (self.root / "archive.uuid").write_text("trusted")
        (self.root / "telegram.json").write_text('{"owner":"42"}')
        with patch.object(control, "ETC", self.root), patch("usb_eject.eject", return_value="done") as eject:
            self.assertEqual(control.shortcut("eject", "other", "42"), "Usage: /eject")
            control.shortcut("eject", "", "42")
            key = self.find("Eject USB")
            self.tap(key, sender=7)
            self.tap(key, chat="group")
            eject.assert_not_called()
            self.tap(key)
            with self.assertRaises(common.Refuse):
                self.tap(key)
            eject.assert_called_once_with()

    def test_mount_only_direct_private_owner_without_arguments(self):
        (self.root / "archive.uuid").write_text("trusted")
        msg = {"chat": {"type": "private", "id": 42}, "from": {"id": 42}, "text": "/mount"}
        with patch.object(control, "ETC", self.root), patch.object(control, "send") as send, \
                patch("usb_eject.mount", return_value="mounted") as mount:
            control.handle(msg, "7")
            control.handle(dict(msg, forward_origin={"type": "user"}), "42")
            control.handle(dict(msg, chat={"type": "group", "id": 42}), "42")
            control.handle(dict(msg, text="/mount /dev/sda"), "42")
            send.assert_called_once_with("Usage: /mount")
            mount.assert_not_called()
            control.handle(msg, "42")
            mount.assert_called_once_with()
            send.assert_called_with("mounted")

    def test_tv_flow(self):
        with patch.object(control, "dispatch") as call:
            call.side_effect = [
                [dict(title="Series", selection="a"*16)],
                dict(id=1, title="Series"),
                [dict(title="Episode", id=2, episodeNumber=1, seasonNumber=1)],
                [dict(title="Release", selection="b"*16, seeders=4)],
                dict(submitted=dict(title="Release")),
            ]
            control.shortcut("search", "series Example", "42")
            for label in ("Track", "Episodes", "Releases", "Download ·"):
                key = self.find(label)
                self.tap(key)
            call.assert_called_with("grab", {"selection": "b"*16})
            with self.assertRaises(common.Refuse):
                self.tap(key)
            self.assertEqual(call.call_count, 5)

    def test_pagination_and_expiry(self):
        control.show_rows("42", "library", "book", [dict(id=i+1, title=str(i)) for i in range(6)])
        self.tap(self.find("Next"))
        self.find("6 · Releases")
        key = self.find("Previous")
        with closing(common.db(control.STATE)) as con, con:
            con.execute("UPDATE tickets SET expires=0")
        with self.assertRaises(common.Refuse):
            self.tap(key)

    def test_owner_and_cancel(self):
        control.show_rows("42", "queue", None, [self.row])
        key = self.find("Remove")
        self.api.reset_mock()
        self.tap(key, sender=7)
        self.tap(key, chat="group")
        self.tap("pi:reboot")
        self.api.assert_not_called()
        self.tap(key)
        delete = self.find("Delete")
        with patch.object(control, "worker", return_value=[]) as worker:
            self.tap(self.find("Cancel"))
            with self.assertRaises(common.Refuse):
                self.tap(delete)
            worker.assert_called_once_with("telegram_queue", {})

    def test_controls(self):
        for state, label, action in (("downloading", "Pause", "stop"), ("stoppedDL", "Resume", "start"),
                                     ("stalledUP", "keep files", "remove"), ("stoppedUP", "Delete", "delete")):
            control.show_rows("42", "queue", None, [dict(self.row, state=state)])
            if action in ("remove", "delete"):
                self.tap(self.find("Remove"))
            with patch.object(control, "worker", side_effect=[{}, []]) as worker:
                self.tap(self.find(label))
                self.assertEqual(worker.call_args_list[0].args,
                                 ("download_action", {"action": action, "identity": self.identity}))

    def test_worker_identity_and_files(self):
        row = dict(zip(("hash", "added_on", "name", "content_path"), self.identity))
        client = Mock(return_value=[row])
        with patch.object(media, "DATA", self.root):
            (self.root / "downloads").mkdir()
            (self.root / "downloads/Film").touch()
            for action, flag in (("delete", "true"), ("remove", "false")):
                media.change_download(client, action, self.identity)
                client.assert_called_with("torrents/delete", hashes="a"*40, deleteFiles=flag)
            client.return_value = [dict(row, added_on=999)]
            with self.assertRaises(common.Refuse):
                media.change_download(client, "delete", self.identity)
            client.side_effect = [[row], [row, dict(row, hash="b"*40)]]
            with self.assertRaises(common.Refuse):
                media.change_download(client, "delete", self.identity)

    def test_library_buttons_require_one_owner_decision(self):
        path = "movies/Film.mkv"
        plan = dict(path=path, copy="downloads/Film.mkv", torrent="a"*40,
                    bytes_if_unlinked=123, unmonitor=[])
        for label, mode in (("Cancel", "cancel"), ("Delete and free", "both"),
                            ("Delete library file", "library")):
            with patch.object(control, "worker", side_effect=[
                [path], plan, dict(removed=path, refresh="requested", free_space_change=0)
            ]) as worker, patch.object(control, "send"):
                control.shortcut("files", "Film", "42")
                self.tap(self.find("Delete…"))
                worker.assert_called_with("library_preview", {"path": path})
                other = self.find("Delete and free")
                self.tap(other, sender=7)
                self.assertEqual(worker.call_count, 2)
                self.tap(self.find(label))
                if mode == "cancel":
                    self.assertEqual(worker.call_count, 2)
                else:
                    worker.assert_called_with("library_delete", {"mode": mode, "plan": plan})
                with self.assertRaises(common.Refuse):
                    self.tap(other)

    def test_library_cleanup_modes(self):
        for mode in ("library", "both", "shared", "changed"):
            data = self.root / mode
            lib = data / "library"
            movie = lib / "movies/Film.mkv"
            copy = data / "downloads/Film/Film.mkv"
            movie.parent.mkdir(parents=True)
            copy.parent.mkdir(parents=True)
            movie.write_bytes(b"movie")
            copy.hardlink_to(movie)
            poster = copy.with_suffix(".jpg")
            poster.write_bytes(b"poster")
            if mode == "shared":
                (copy.parent / "second.mkv").touch()
            row = dict(hash="a"*40, added_on=123, content_path="/data/downloads/Film")
            client = Mock(return_value=[row])
            with (patch.object(media, "LIB", lib), patch.object(media, "DATA", data),
                  patch.object(media, "qb", return_value=client),
                  patch.object(media, "monitoring", return_value=[dict(monitored=False)]),
                  patch.object(media, "api", return_value=[]),
                  patch.object(media, "refresh_jellyfin", return_value="requested") as refresh):
                plan = media.library_preview("movies/Film.mkv", client)
                if mode == "shared":
                    self.assertNotIn("torrent", plan)
                    self.assertEqual(plan["bytes_if_unlinked"], 0)
                    continue
                self.assertEqual(plan["bytes_if_unlinked"], 5)
                if mode == "changed":
                    movie.write_bytes(b"replacement")
                    with self.assertRaises(common.Refuse):
                        media.clean(plan, "both")
                    self.assertTrue(movie.exists() and copy.exists())
                    continue
                client.side_effect = [[row], None, []]
                self.assertEqual(media.clean(plan, mode)["refresh"], "requested")
                refresh.assert_called_once_with(True)
                self.assertFalse(movie.exists())
                self.assertEqual(copy.exists(), mode == "library")
                self.assertEqual(poster.read_bytes(), b"poster")
                if mode == "both":
                    client.assert_any_call("torrents/delete", hashes=row["hash"], deleteFiles="false")
                else:
                    self.assertEqual(client.call_count, 2)
