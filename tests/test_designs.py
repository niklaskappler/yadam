import io
import json
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from server.designs import MAX_COVER, read_cover
from server.library import Library
from tests.support import LibraryCase

PNG = b"\x89PNG\r\n\x1a\n"


def design(files):
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as container:
        for name, content in files.items():
            container.writestr(name, content)
    return data.getvalue()


class DesignsTest(LibraryCase):
    def items(self, **query):
        return {item["name"]: item for item in self.library.browse({key: [value] for key, value in query.items()})["items"]}

    def test_every_format_shows_the_best_picture_it_holds(self):
        both = {"thumbnail.png": PNG + b"small", "preview.png": PNG + b"large"}
        for name, files, expected in (
                ("a.fig", {"canvas.fig": b"fig-kiwi", "thumbnail.png": PNG + b"a"}, PNG + b"a"),
                ("b.deck", {"thumbnail.png": PNG + b"b"}, PNG + b"b"),
                ("c.jam", {"thumbnail.png": PNG + b"c"}, PNG + b"c"),
                ("d.xd", both, PNG + b"large"),
                ("e.xd", {"thumbnail.png": PNG + b"e"}, PNG + b"e"),
                ("f.sketch", {"previews/preview.png": PNG + b"f"}, PNG + b"f")):
            key, _ = self.add(design(files), name)
            item = self.items(group="Design")[name]
            self.assertEqual((item["preview"], self.library.cover(key)), ("image", expected), name)
            self.assertNotIn("cover", item)

    def test_files_without_a_usable_picture_are_kept_without_a_preview(self):
        for name, content in {"old.fig": b"fig-kiwi binary", "empty.xd": design({"manifest": "{}"}), "page.fig": design({"thumbnail.png": "<html>"})}.items():
            key, added = self.add(content, name)
            self.assertTrue(added)
            self.assertEqual(self.items(group="Design")[name]["preview"], "")
            with self.assertRaises(KeyError):
                self.library.cover(key)
        with patch("server.designs.MAX_COVER", 4):
            self.assertEqual(read_cover("fig", io.BytesIO(design({"thumbnail.png": PNG}))), b"")
        self.assertGreater(MAX_COVER, 1024 * 1024)

    def test_files_without_a_preview_come_last(self):
        for name, files in {"a.fig": {}, "b.fig": {"thumbnail.png": PNG}, "c.xd": {"preview.png": PNG}}.items():
            self.add(design({"name": name, **files}), name)
        self.assertEqual(list(self.items(group="Design")), ["b.fig", "c.xd", "a.fig"])

    def test_files_in_an_archive_have_previews_and_copies(self):
        key, _ = self.add_zip("kit.zip", {"Kit/App.fig": design({"thumbnail.png": PNG + b"app"}), "Kit/Web.xd": design({"preview.png": PNG + b"web"}), "Kit/Old.fig": "x"})
        items = self.items(source=key)
        self.assertEqual({name: item["preview"] for name, item in items.items()}, {"App.fig": "image", "Web.xd": "image", "Old.fig": ""})
        self.assertEqual(self.library.cover(items["App.fig"]["id"]), PNG + b"app")
        self.assertEqual(self.library.cover(items["Web.xd"]["id"]), PNG + b"web")
        self.assertEqual(self.library.source(key)["extracted"], ["Assets/Design"])

    def test_a_kept_picture_can_be_created_again(self):
        key, _ = self.add(design({"thumbnail.png": PNG}), "a.fig")
        self.library.cover(key)
        saved = self.library.directory(key) / "covers" / "root"
        self.assertEqual(saved.read_bytes(), PNG)
        saved.unlink()
        self.assertEqual(self.library.cover(key), PNG)
        self.assertTrue(saved.is_file())

    def test_removing_a_copy_removes_its_picture(self):
        data = design({"thumbnail.png": PNG})
        loose, _ = self.add(data, "Mine/a.fig")
        self.library.cover(loose)
        packed, _ = self.add_zip("kit.zip", {"a.fig": data})
        self.assertEqual(self.library.duplicates.resolve("folder:Mine")["removed"], 1)
        self.assertFalse(self.library.directory(loose).exists())
        self.assertEqual(self.library.cover(packed + "~0"), PNG)

    def test_files_from_earlier_versions_get_previews_at_start(self):
        loose, _ = self.add(design({"preview.png": PNG + b"loose"}), "a.xd")
        packed, _ = self.add_zip("kit.zip", {"b.fig": design({"thumbnail.png": PNG + b"packed"}), "site.webloc": "x"})
        for key in (loose, packed):
            path = self.library.directory(key) / "metadata.json"
            pack = json.loads(path.read_text())
            for item in (pack["root"], *pack["members"]):
                item.pop("cover", None)
                item["preview"] = ""
                item["group"] = {"xd": "Adobe", "webloc": "Design"}.get(item["ext"], item["group"])
            path.write_text(json.dumps(pack))
        self.library = Library(self.library.archive, self.library.inbox)
        self.assertEqual(self.library.overview()["groups"], {"Design": 2, "Links": 1})
        self.library.prepare()
        self.assertEqual({name: item["preview"] for name, item in self.items(group="Design").items()}, {"a.xd": "image", "b.fig": "image"})
        self.assertEqual(self.library.cover(loose), PNG + b"loose")
        self.assertEqual(self.library.cover(packed + "~0"), PNG + b"packed")
