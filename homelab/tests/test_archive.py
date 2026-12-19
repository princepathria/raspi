import unittest
from unittest.mock import patch
import archive
from common import Refuse


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.primary = [{"Name": "Movies", "CollectionType": "movies", "Locations": ["/library/movies"]}]
        self.usb = [dict(Name=name, Locations=[path], CollectionType=kind)
                    for name, path, kind in archive.missing(self.primary)]

    def test_separate_roots_and_repeat(self):
        self.assertEqual({row["Locations"][0] for row in self.usb},
                         {"/archive/movies", "/archive/tv", "/archive/books", "/archive/music"})
        self.assertEqual(archive.missing(self.primary + self.usb), [])

    def test_reject_collision(self):
        for conflict in (dict(self.usb[0], Locations=["/library/movies"]),
                         dict(self.usb[0], CollectionType="music")):
            with self.assertRaises(Refuse):
                archive.missing([conflict])

    @patch("archive.settings", return_value={"jellyfin_host": "127.0.0.1", "jellyfin_key": "example"})
    @patch("archive.http")
    def test_scan_does_not_modify_definitions(self, api, settings):
        archive.run("scan")
        self.assertEqual(api.call_count, 2)
        self.assertTrue(api.call_args.args[0].endswith("/Library/Refresh"))
