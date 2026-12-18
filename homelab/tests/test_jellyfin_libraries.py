import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from common import Refuse
from jellyfin_libraries import ensure_libraries, prepare_watch_roots


class LibraryTests(unittest.TestCase):
    def folder(self, name, kind, enabled):
        return dict(ItemId=name, Locations=["/library/" + name], CollectionType=kind,
                    LibraryOptions=dict(EnableRealtimeMonitor=enabled, PreferredMetadataLanguage="en"))

    @patch("jellyfin_libraries.http")
    def test_enable_and_add(self, api):
        old = self.folder("movies", "movies", False)
        movie = self.folder("movies", "movies", True)
        tv = self.folder("tv", "tvshows", True)
        api.side_effect = [[old], None, [movie], None, [movie, tv]]
        ensure_libraries("base", {}, ["movies", "tv"])
        update, create = api.call_args_list[1::2]
        self.assertEqual(update.args[1], {"Id": "movies", "LibraryOptions": movie["LibraryOptions"]})
        self.assertIn("collectionType=tvshows", create.args[0])
        self.assertEqual(create.args[1]["LibraryOptions"], {
            "PathInfos": [{"Path": "/library/tv"}], "EnableRealtimeMonitor": True})

    @patch("jellyfin_libraries.http")
    def test_repeat_has_no_writes(self, api):
        api.return_value = [self.folder("movies", "movies", True), self.folder("tv", "tvshows", True)]
        ensure_libraries("base", {}, ["movies", "tv"])
        api.assert_called_once()

    @patch("jellyfin_libraries.http")
    def test_wrong_type_requires_review(self, api):
        api.return_value = [self.folder("tv", "movies", True)]
        with self.assertRaises(Refuse):
            ensure_libraries("base", {}, ["tv"])
        api.assert_called_once()

    @patch("jellyfin_libraries.check_mount")
    def test_empty_root_marker_is_idempotent(self, check_mount):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for folder in ("movies", "tv", "books"):
                (root / folder).mkdir()
            with patch("jellyfin_libraries.LIB", root):
                prepare_watch_roots(["tv", "books"])
                marker = root / "tv/homelab-library.txt"
                self.assertEqual(marker.read_bytes(), b"")
                marker.write_text("existing")
                prepare_watch_roots(["tv", "books"])
                self.assertEqual(marker.read_text(), "existing")
                self.assertFalse(list((root / "movies").iterdir()))
                self.assertFalse(list((root / "books").iterdir()))
                check_mount.assert_called()
