import unittest
from unittest.mock import patch
import jellyfin_key as key
from common import Refuse


class ControllerKeyTests(unittest.TestCase):
    row = {"AppName": key.APP, "AccessToken": "example"}

    @patch.object(key, "http")
    def test_create_when_missing(self, request):
        request.side_effect = [{"Items": []}, None, {"Items": [self.row]}]
        self.assertEqual(key.controller_key({}), "example")
        self.assertEqual(request.call_count, 3)

    @patch.object(key, "http")
    def test_reuse_named_key_only(self, request):
        request.return_value = {"Items": [{"AppName": "other"}, self.row]}
        self.assertEqual(key.controller_key({}), "example")
        self.assertEqual(request.call_count, 1)

    @patch.object(key, "http")
    def test_ambiguous_keys(self, request):
        request.return_value = {"Items": [self.row, self.row]}
        with self.assertRaises(Refuse):
            key.controller_key({})
