import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import media


class JellyfinRefreshTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {"jellyfin_key": "example", "jellyfin_host": "127.0.0.1"}
        config = patch.object(media, "settings", return_value=self.cfg)
        config.start()
        self.addCleanup(config.stop)

    @patch.object(media, "http")
    def test_authenticated_scan(self, http):
        self.assertEqual(media.refresh_jellyfin(), "Jellyfin refresh requested")
        http.assert_called_once_with(
            "http://127.0.0.1:8096/Library/Refresh", b"",
            {"Authorization": 'MediaBrowser Token="example"'}, timeout=15,
        )

    @patch.object(media, "http")
    def test_missing_key(self, http):
        del self.cfg["jellyfin_key"]
        self.assertIn("skipped", media.refresh_jellyfin())
        http.assert_not_called()

    @patch.object(media, "http")
    def test_failure_reports_status_without_credentials(self, http):
        http.side_effect = HTTPError("url", 401, "example", {}, None)
        message = media.refresh_jellyfin()
        self.assertIn("401", message)
        self.assertNotIn("example", message)
        http.side_effect = TimeoutError("example")
        self.assertIn("manually", media.refresh_jellyfin())

    def test_empty_title_folder_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(media, "LIB", Path(tmp)):
            root = Path(tmp) / "movies"
            title = root / "Title"
            title.mkdir(parents=True)
            poster = title / "poster.jpg"
            poster.touch()
            media.remove_empty_movie_folder(title)
            self.assertTrue(poster.exists())
            poster.unlink()
            media.remove_empty_movie_folder(title)
            self.assertFalse(title.exists())
            media.remove_empty_movie_folder(root)
            self.assertTrue(root.exists())

    @patch.object(media.time, "sleep")
    def test_last_movie_scan(self, sleep):
        with tempfile.TemporaryDirectory() as tmp, patch.object(media, "LIB", Path(tmp).resolve()):
            movies = media.LIB / "movies"
            movies.mkdir()
            def request(url, *args, **kwargs):
                if url.endswith("/Library/Refresh"):
                    self.assertEqual(len(list(movies.glob("scan-*.txt"))), 1)
                    return
                return [{"Key": "RefreshLibrary", "LastExecutionResult": {
                    "EndTimeUtc": str(sleep.call_count), "Status": "Completed"}}]
            with patch.object(media, "http", side_effect=request):
                self.assertEqual(media.refresh_jellyfin(True), "Jellyfin refresh completed")
            self.assertEqual(list(movies.iterdir()), [])
