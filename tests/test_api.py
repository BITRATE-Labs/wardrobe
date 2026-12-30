"""Exercise the browser's actual loopback interface without opening a browser."""

from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from wardrobe import demo, server


class LoopbackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.library = Path(folder.name)
        demo.populate(cls.library)
        cls.app = server.create(cls.library, demo=True)
        cls.addClassCleanup(cls.app.server_close)
        runner = Thread(target=cls.app.serve_forever, daemon=True)
        runner.start()
        cls.addClassCleanup(runner.join)
        cls.addClassCleanup(cls.app.shutdown)

    def request(self, method, path, data=None, **headers):
        with_connection = HTTPConnection(self.app.authority, timeout=4)
        try:
            raw = json.dumps(data) if data is not None else None
            with_connection.request(method, path, body=raw, headers=headers)
            response = with_connection.getresponse()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)
            return response.status, response.read()
        finally:
            with_connection.close()

    def post(self, path, expected=200, payload=None, **extra):
        headers = {"Origin": self.app.origin, "X-Wardrobe": self.app.token, "Content-Type": "application/json"}
        headers.update(extra)
        status, body = self.request("POST", "/api/" + path, payload or {}, **headers)
        self.assertEqual(status, expected, body[:200])
        return json.loads(body)

    def test_only_editor_resources_are_served(self):
        self.assertEqual(self.app.server_address[0], "127.0.0.1")
        for url in server.PUBLIC:
            with self.subTest(url=url):
                status, page = self.request("GET", url)
                self.assertEqual(status, 200)
                self.assertNotIn(self.app.token.encode(), page)
        for path in ("/wardrobe.sqlite3", "/../wardrobe.sqlite3", "/api/export", "/web/index.html"):
            self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("GET", "/", Host="invalid.example")[0], 403)

    def test_origin_token_and_type_are_required_for_browser_posts(self):
        self.post("list", 403, Origin="https://other.example")
        self.post("list", 403, Host="invalid.example")
        self.post("list", 403, **{"X-Wardrobe": ""})
        self.post("list", 415, **{"Content-Type": "text/plain"})
        self.post("detail", 400, {"key": "missing"})

    def test_editor_log_restore_and_reimport(self):
        key = "sample.pilot"
        card = self.post("detail", payload={"key": key})
        self.assertEqual(card["revision"], 2)
        edit = {"key": key, "revision": 2, "event": {"summary": "New hood", "test": "Turned head"}}
        saved = self.post("record", payload=edit)
        self.assertEqual(saved["revision"], 3)
        self.post("record", 409, edit)
        restored = self.post("restore", payload={"key": key, "at": 2, "revision": 3})
        self.assertEqual(restored["revision"], 4)
        self.assertEqual(card["entry"], restored["entry"])
        info = self.post("list")
        self.assertTrue(info["demo"])
        row = next(c for c in info["cards"] if c["entry"]["key"] == key)
        self.assertIn("Turned head", row["editText"])
        self.assertNotIn("local", row)
        exported = self.post("export")
        self.assertNotIn("Turned head", json.dumps(exported))
        self.assertEqual(self.post("import", payload={"data": exported})["unchanged"], 20)
        self.post("import", 400, {"data": {"format": "wardrobe.intake/1"}})

    def test_browser_cannot_hash_paths_or_choose_a_backup_destination(self):
        self.post("record", 400, {"key": "sample.arc", "revision": 1, "event": {
            "summary": "Read this", "artifacts": [{"path": "fake-file"}]}})
        file = self.post("backup", payload={"path": "ignored.sqlite3"})
        target = Path(file["path"])
        self.assertEqual(target.parent, self.library / "Backups")
        self.assertTrue(target.is_file())
