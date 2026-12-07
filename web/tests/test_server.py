"""Route tests that do not need a listening TCP port."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class RouteTests(unittest.TestCase):
    def handler(self, path):
        handler = object.__new__(server.Handler)
        handler.path = path
        handler.reply = lambda code, body: (code, body)
        return handler

    def test_health_is_json_ready_data(self):
        with patch.object(server, "api_key", return_value="configured"):
            code, body = self.handler("/api/health").do_GET()
        self.assertEqual(code, 200)
        self.assertEqual(body["service"], "whu-urban-growth")
        self.assertTrue(body["ak_configured"])
        self.assertIn("forecast_available", body)

    def test_missing_ak_is_an_api_error(self):
        with patch.object(server, "api_key", return_value=""):
            code, body = self.handler("/api/places?category=景点").do_GET()
        self.assertEqual(code, 503)
        self.assertIn("BAIDU_MAP_AK", body["error"])

    def test_unknown_api_path_stays_json(self):
        code, body = self.handler("/api/unknown").do_GET()
        self.assertEqual(code, 404)
        self.assertIn("error", body)

    def test_future_candidates_work_without_ak(self):
        with patch.object(server, "api_key", return_value=""):
            code, body = self.handler("/api/future-opportunities").do_GET()
        self.assertEqual(code, 200)
        self.assertEqual(len(body["candidates"]), 8)
        self.assertTrue(all("pred_km2" in item for item in body["candidates"]))

    def test_future_poi_requires_a_valid_candidate(self):
        with patch.object(server, "api_key", return_value="configured"):
            code, body = self.handler("/api/future-poi?id=invalid").do_GET()
        self.assertEqual(code, 400)
        self.assertIn("候选", body["error"])


if __name__ == "__main__":
    unittest.main()
