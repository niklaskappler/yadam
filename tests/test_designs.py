from base64 import b64encode
import io
import json
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from server.designs import MAX_COVER, read_pages
from server.library import Library
from tests.support import LibraryCase

PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"


def design(files):
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as container:
        for name, content in files.items():
            container.writestr(name, content)
    return data.getvalue()


def metadata(*pages, section="PageInfo"):
    """Adobe apps break the encoded pictures into lines with an XML line break."""
    images = "".join(f"<rdf:li><xmpGImg:image>{b64encode(page).decode()[:8]}&#xA;{b64encode(page).decode()[8:]}</xmpGImg:image></rdf:li>" for page in pages)
    return f'<?xpacket begin="" id=""?><xmp:{section}><rdf:Seq>{images}</rdf:Seq></xmp:{section}><?xpacket end="w"?>'.encode()


def indesign(*pages, outdated=b""):
    def header(version, blocks):
        block = bytearray(4096)
        block[:4] = b"\x06\x06\xed\xf5"
        block[264:272] = version.to_bytes(8, "little")
        block[280:284] = blocks.to_bytes(4, "little")
        return bytes(block)
    return header(7, 3) + header(6, 2) + metadata(outdated).ljust(4096, b"\0") + b"object" + metadata(*pages)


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
                ("f.sketch", {"previews/preview.png": PNG + b"f"}, PNG + b"f"),
                ("g.pptx", {"ppt/presentation.xml": "<p/>", "docProps/thumbnail.jpeg": b"\xff\xd8\xffg"}, b"\xff\xd8\xffg"),
                ("h.key", {"Index/Document.iwa": "x", "preview.jpg": b"\xff\xd8\xffh"}, b"\xff\xd8\xffh")):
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
            self.assertEqual(read_pages("fig", io.BytesIO(design({"thumbnail.png": PNG}))), [])
        self.assertGreater(MAX_COVER, 1024 * 1024)

    def test_indesign_files_show_every_saved_page(self):
        pages = [JPEG + bytes([number]) * 20 for number in range(3)]
        data = indesign(*pages, outdated=JPEG + b"old")
        loose, _ = self.add(data, "book.indd")
        packed, _ = self.add_zip("job.zip", {"Job/other.indd": data + b"x", "Job/one.indd": indesign(pages[0])})
        items = self.items(app="InDesign")
        self.assertEqual({name: item.get("pages") for name, item in items.items()}, {"book.indd": 3, "other.indd": 3, "one.indd": None})
        for asset_id in (loose, items["other.indd"]["id"]):
            # The first request keeps all pages, the second one reads them back.
            self.assertEqual([self.library.cover(asset_id, page) for page in (2, 1, 3)], [pages[1], pages[0], pages[2]])
            for page in (0, 4):
                with self.assertRaises(KeyError):
                    self.library.cover(asset_id, page)

    def test_damaged_indesign_files_are_kept_without_a_preview(self):
        for name, data in {"a.indd": b"project", "b.indd": indesign(JPEG)[:9000], "c.indd": indesign(b"<html>"), "d.indd": indesign(JPEG).replace(b"&#xA;", b"\0")}.items():
            self.assertTrue(self.add(data, name)[1])
            self.assertEqual(self.items(group="Design")[name]["preview"], "", name)

    def test_illustrator_files_can_be_opened_as_pdf(self):
        self.add(b"%PDF-1.5 " + metadata(JPEG + b"logo", section="Thumbnails"), "logo.ai")
        self.add(b"%!PS-Adobe-3.0", "old.ai")
        items = self.items(app="Illustrator")
        self.assertEqual([(name, item["preview"], item.get("pdf")) for name, item in items.items()], [("logo.ai", "image", True), ("old.ai", "", None)])
        self.assertEqual(self.library.cover(items["logo.ai"]["id"]), JPEG + b"logo")

    def test_design_files_are_filtered_by_app(self):
        for name in ("a.fig", "b.jam", "c.xd", "d.psd", "e.idml", "f.svg"):
            self.add(name.encode(), name)
        everything = self.library.browse({"group": ["Design"]})
        self.assertEqual(everything["apps"], {"Figma": 2, "InDesign": 1, "Photoshop": 1, "XD": 1})
        figma = self.library.browse({"group": ["Design"], "app": ["Figma"]})
        self.assertEqual((figma["matches"], figma["apps"], figma["usages"]), (2, everything["apps"], {"none": 2}))
        self.assertEqual(self.library.browse({"group": ["Design"], "app": ["Paint"]})["matches"], 0)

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
        self.assertEqual(self.library.source(key)["extracted"], ["Design/unpacked"])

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
