import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import common
import ready_alerts as alerts


class ReadyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        lib = patch.object(alerts, "LIB", self.root)
        lib.start()
        self.addCleanup(lib.stop)
        self.path = self.root / "movies/film.mkv"
        self.path.parent.mkdir()
        self.path.write_bytes(b"test")
        self.video = dict(Id="one", Type="Movie", Path="/library/movies/film.mkv",
                          Name="Example", ProductionYear=2026, MediaStreams=[dict(Type="Video")])
        self.notify = Mock(return_value={"message_id": 123})
        self.con = common.db(self.root / "test.sqlite")
        self.addCleanup(self.con.close)

    def poll(self, rows, previous=None):
        return alerts.process(self.con, rows, previous or set(), self.notify)

    def test_startup_and_replacement(self):
        self.poll([self.video])
        self.poll([self.video])
        self.notify.assert_not_called()
        self.path.write_bytes(b"new edition")
        pending = self.poll([self.video])
        self.notify.assert_not_called()
        self.poll([self.video], pending)
        self.notify.assert_called_once_with("🎬 Movie ready in Jellyfin\nExample (2026)")
        self.con.close()
        self.con = common.db(self.root / "test.sqlite")
        self.addCleanup(self.con.close)
        self.poll([self.video], pending)
        self.notify.assert_called_once()

    def test_no_early_alert(self):
        self.poll([])
        for edits in (dict(MediaStreams=[]), dict(LocationType="Virtual"), dict(Type="Audio"),
                      dict(Path="/library/movies/missing.mkv"), dict(Path="/tmp/file.mkv")):
            self.assertFalse(self.poll([dict(self.video, **edits)]))
        pending = self.poll([self.video])
        self.path.write_bytes(b"larger")
        self.poll([self.video], pending)
        self.notify.assert_not_called()

    def test_episode_retry(self):
        self.poll([])
        path = self.root / "tv/episode.mkv"
        path.parent.mkdir()
        path.write_bytes(b"episode")
        row = dict(self.video, Type="Episode", SeriesName="Series", ParentIndexNumber=2,
                   IndexNumber=3, Path="/library/tv/episode.mkv")
        pending = self.poll([row])
        self.notify.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.poll([row], pending)
        self.notify.side_effect = None
        self.poll([row], pending)
        self.assertIn("Series · S02E03 · Example", self.notify.call_args.args[0])
        self.assertEqual(self.con.execute("SELECT count(message_id) FROM jellyfin_alerts").fetchone()[0], 1)

    @patch("ready_alerts.http")
    def test_paging(self, request):
        request.side_effect = [dict(Items=[1], TotalRecordCount=2), dict(Items=[2], TotalRecordCount=2)]
        self.assertEqual(alerts.catalog(dict(jellyfin_host="localhost", jellyfin_key="example")), [1, 2])
        self.assertIn("StartIndex=1", request.call_args.args[0])

    def test_titles_with_existing_year_and_episode_code(self):
        film = dict(self.video, Name="Example (2026)")
        self.assertEqual(alerts.message(film).count("(2026)"), 1)
        row = dict(Type="Episode", Name="Example S01E02", SeriesName="Example",
                   ParentIndexNumber=1, IndexNumber=2)
        self.assertEqual(alerts.message(row).splitlines()[1], "Example · S01E02")
