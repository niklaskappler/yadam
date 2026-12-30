from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import shutil
from threading import Thread
from urllib.parse import quote

from server.api import Handler
from support import LibraryCase


class ApiTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.library = self.library
        Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        log = Handler.log_message
        Handler.log_message = lambda *_: None
        self.addCleanup(setattr, Handler, "log_message", log)

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body, headers or {})
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def json(self, method, path, fields=None, status=200):
        code, _, body = self.request(method, path, None if fields is None else json.dumps(fields))
        self.assertEqual(code, status, body)
        return json.loads(body)

    def upload(self, path, content, status=201):
        return self.json_of(self.request("PUT", "/api/upload?path=" + quote(path), content), status)

    def json_of(self, response, status):
        self.assertEqual(response[0], status, response[2])
        return json.loads(response[2])

    def test_a_selection_can_be_changed_moved_to_the_trash_and_deleted(self):
        key = self.upload("a.svg", b"one")["id"]
        self.json("POST", "/api/selection/change", {"items": [key], "addTags": ["Logo"]})
        self.assertEqual(self.json("POST", "/api/selection", {"items": [key]})["tags"], {"Logo": 1})
        self.json("POST", "/api/selection", {"items": ["missing"]}, 404)
        self.json("POST", "/api/trash", {"items": [key]})
        self.json("GET", "/api/assets/" + key, status=404)
        self.assertEqual(self.request("GET", "/preview/" + key)[2], b"one")
        self.assertEqual(self.json("DELETE", "/api/trash/" + "0" * 64)["deleted"], 0)
        self.assertEqual(self.json("DELETE", "/api/trash/" + key)["deleted"], 1)
        self.assertEqual(self.json("GET", "/api/trash"), [])

    def test_small_previews_are_used_as_soon_as_they_exist(self):
        key = self.upload("a.jpg", b"original")["id"]
        code, headers, body = self.request("GET", "/thumbnail/" + key)
        self.assertEqual((code, body, headers["Cache-Control"]), (200, b"original", "no-store"))
        self.assertEqual(self.json("GET", "/pictures"), [key])
        self.json("PUT", "/pictures/" + key, {"colors": {"red": 1}, "layout": "A" * 256, "thumbnail": "d2VicA=="})
        code, headers, body = self.request("GET", "/thumbnail/" + key)
        self.assertEqual((code, body, headers["Content-Type"]), (200, b"webp", "image/webp"))
        self.assertIn("immutable", headers["Cache-Control"])
        self.assertEqual(self.request("GET", "/preview/" + key)[2], b"original")
        self.json("PUT", "/pictures/" + "0" * 64, {"failed": True}, 404)
        self.json("GET", "/thumbnail/" + "0" * 64, status=404)

    def test_files_can_be_organized(self):
        key = self.upload("Client/logo.svg", b"<svg/>")["id"]
        self.assertEqual(self.json("POST", "/api/files/folder", {"path": "Vectors/raw", "name": "Logos"}, 201), {"path": "Vectors/raw/Logos"})
        moved = self.json("POST", "/api/files/move", {"paths": ["Vectors/raw/Client/logo.svg"], "to": "Vectors/raw/Logos"})
        self.assertEqual(moved, {"paths": ["Vectors/raw/Logos/logo.svg"], "kept": []})
        self.assertEqual(self.json("POST", "/api/files/copy", {"paths": moved["paths"], "to": "Vectors/raw"})["paths"], ["Vectors/raw/logo.svg"])
        self.assertEqual(self.json("POST", "/api/files/rename", {"path": "Vectors/raw/Logos", "name": "Marks"}), {"path": "Vectors/raw/Marks"})
        self.assertEqual(self.json("GET", "/api/files?path=Vectors/raw")["folders"][1]["count"], 1)
        self.assertEqual(self.json("POST", "/api/files/trash", {"paths": ["Vectors/raw"]}, 400)["error"], "Vectors/raw belongs to the structure of the library and cannot be deleted.")
        self.assertEqual(self.json("POST", "/api/files/trash", {"paths": ["Vectors/raw/Marks", "Vectors/raw/logo.svg"]})["items"], [key])
        self.json("GET", "/api/files?path=../..", status=404)

    def test_design_files_answer_with_the_picture_inside(self):
        picture = b"\x89PNG\r\n\x1a\nexample"
        key, data = self.add_zip("App.fig", {"canvas.fig": "fig-kiwi", "thumbnail.png": picture})
        code, headers, body = self.request("GET", "/preview/" + key)
        self.assertEqual((code, headers["Content-Type"], body), (200, "image/png", picture))
        self.assertEqual(self.request("GET", "/download/" + key)[2], data)
        logo = self.upload("Logo.ai", b"%PDF-1.5")["id"]
        self.assertEqual(self.request("GET", "/preview/" + logo)[0], 404)
        code, headers, body = self.request("GET", f"/preview/{logo}?as=pdf")
        self.assertEqual((code, headers["Content-Type"], body), (200, "application/pdf", b"%PDF-1.5"))
        self.assertIn("sandbox", headers["Content-Security-Policy"])
        self.assertNotEqual(self.request("GET", f"/preview/{key}?as=pdf")[1]["Content-Type"], "application/pdf")
        self.assertEqual(self.request("GET", f"/preview/{key}?page=2")[0], 404)
        empty, _ = self.add_zip("Empty.xd", {"manifest": "{}"})
        self.assertEqual(self.request("GET", "/preview/" + empty)[0], 404)

    def test_uploads_can_be_browsed_edited_and_downloaded(self):
        key = self.upload("Mine/Größe.svg", b"<svg/>")["id"]
        again = self.upload("Mine/Größe.svg", b"<svg/>", 200)
        self.assertEqual((again["added"], again["match"]["file"]), (False, "Größe.svg"))
        self.assertEqual(self.json("GET", "/api/assets?group=Vectors")["matches"], 1)
        self.json("POST", "/api/assets/" + key, {"tags": ["Icon"]})
        self.assertEqual(self.json("GET", "/api/assets/" + key)["tags"], ["Icon"])
        self.assertEqual(self.json("GET", "/api/overview")["tags"], {"Icon": 1})
        source = self.json("POST", "/api/sources/" + quote("folder:Mine", safe=""), {"name": "Studio", "url": "https://example.com"})
        self.assertEqual((source["name"], source["url"]), ("Studio", "https://example.com"))
        status, headers, body = self.request("GET", "/download/" + key)
        self.assertEqual((status, body, headers["Content-Type"]), (200, b"<svg/>", "application/octet-stream"))
        self.assertIn("Gr%C3%B6%C3%9Fe.svg", headers["Content-Disposition"])

    def test_previews_cannot_run_scripts(self):
        key = self.upload("a.svg", b"<svg/>")["id"]
        status, headers, _ = self.request("GET", "/preview/" + key)
        self.assertEqual((status, headers["Content-Type"]), (200, "image/svg+xml"))
        self.assertIn("sandbox; default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_parts_of_a_file_can_be_requested(self):
        path = "/preview/" + self.upload("a.mp4", b"0123456789")["id"]
        for requested, content, place in (("bytes=2-4", b"234", "bytes 2-4/10"), ("bytes=7-", b"789", "bytes 7-9/10"),
                                          ("bytes=-2", b"89", "bytes 8-9/10"), ("bytes=8-99", b"89", "bytes 8-9/10")):
            status, headers, body = self.request("GET", path, headers={"Range": requested})
            self.assertEqual((status, body, headers["Content-Range"]), (206, content, place), requested)
        for requested in ("bytes=10-", "bytes=5-2", "bytes=-", "items=1-2"):
            self.assertEqual(self.request("GET", path, headers={"Range": requested})[0], 416, requested)
        status, headers, body = self.request("HEAD", path)
        self.assertEqual((status, headers["Content-Length"], body), (200, "10", b""))

    def test_collections_are_created_changed_and_deleted(self):
        key = self.upload("a.svg", b"<svg/>")["id"]
        collection = self.json("POST", "/api/collections", {"name": "Best", "add": [key]}, 201)["id"]
        self.assertIn("already exists", self.json("POST", "/api/collections", {"name": "best"}, 400)["error"])
        self.json("POST", "/api/collections/" + collection, {"name": "Better", "remove": [key]})
        entry, = self.json("GET", "/api/overview")["collections"]
        self.assertEqual((entry["name"], entry["count"]), ("Better", 0))
        self.json("DELETE", "/api/collections/" + collection)
        self.json("DELETE", "/api/collections/" + collection, status=404)
        self.assertEqual(self.json("GET", "/api/assets/" + key)["name"], "a.svg")

    def test_links_are_stored_as_files(self):
        key = self.json("POST", "/api/links", {"title": "Reference", "url": "https://example.com"}, 201)["id"]
        self.assertEqual(self.json("GET", "/api/assets/" + key)["source"]["url"], "https://example.com")
        self.json("POST", "/api/links", {"title": "Reference", "url": "javascript:alert(1)"}, 400)

    def test_duplicates_are_reported_and_resolved(self):
        self.upload("Mine/a.xmp", b"<a/>")
        self.add_zip("pack.zip", {"a.xmp": b"<a/>"})
        group, = self.json("GET", "/api/duplicates")
        self.assertEqual(self.json("POST", "/api/duplicates", {"source": group["source"]}), {"removed": 1, "kept": []})
        self.assertEqual(self.json("GET", "/api/duplicates"), [])

    def test_mistakes_are_answered_with_an_error(self):
        for method, path, status in (("GET", "/api/unknown", 404), ("GET", "/api/assets/" + "0" * 64, 404), ("GET", "/api/assets/..%2f", 404),
                                     ("GET", "/api/fonts/unknown", 404), ("POST", "/api/unknown", 404), ("POST", "/api/collections", 400)):
            self.assertIn("error", self.json(method, path, status=status))
        self.json("POST", "/api/collections", ["not", "fields"], 400)
        self.upload("../outside.txt", b"x", 400)
        self.assertEqual(self.request("POST", "/api/collections", b"{")[0], 400)
        self.assertEqual(self.request("POST", "/api/collections", b" " * (64 * 1024 + 1))[0], 400)

    def test_other_websites_are_refused(self):
        for headers in ({"Host": "evil.example"}, {"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.request("GET", "/api/overview", headers=headers)[0], 403, headers)

    def test_health_notices_missing_storage(self):
        self.assertEqual(self.json("GET", "/api/health"), {"ok": True})
        shutil.rmtree(self.library.archive)
        self.assertEqual(self.json("GET", "/api/health", status=503), {"ok": False})
