import io
import json
from pathlib import Path
import struct
import tempfile
import time
import unittest
from zipfile import ZipFile

from app import Library, font_metadata_tags


def named_font(family, style, *, variable=False):
    strings = bytearray()
    records = bytearray()
    fields = ((1, family + " " + style), (2, "Regular"), (16, family), (17, style),
              (9, "Example Designer"), (13, "Example license"))
    for key, label in fields:
        text = label.encode("utf-16-be")
        records.extend(struct.pack(">HHHHHH", 3, 1, 1033, key, len(text), len(strings)))
        strings.extend(text)
    names = struct.pack(">HHH", 0, len(fields), 6 + len(records)) + records + strings
    table_count = 2 if variable else 1
    offset = 12 + table_count * 16
    header = b"OTTO" + struct.pack(">H", table_count) + bytes(6)
    tables = struct.pack(">4sIII", b"name", 0, offset, len(names))
    if variable:
        tables += struct.pack(">4sIII", b"fvar", 0, offset + len(names), 0)
    return header + tables + names


class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.library = Library(base / "archive", base / "input")

    def scan_inbox(self):
        self.library.scan()
        deadline = time.monotonic() + 5
        while self.library.scan_state["running"] and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertFalse(self.library.scan_state["running"], "The inbox scan timed out.")

    def test_pack_import_search_and_restore(self):
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            archive.writestr("Fonts/Example-Rounded-Mono.otf", b"font placeholder")
            archive.writestr("LICENSE.txt", b"example usage document")
            archive.writestr("art/cover.svg", b"<svg/>")
        original = buffer.getvalue()
        key, added = self.library.add(io.BytesIO(original), len(original), "Foundry/Example.zip")
        self.assertTrue(added)
        result = self.library.browse({"q": ["example"], "group": ["Fonts"], "collection": ["Rounded"]})
        self.assertEqual(result["matches"], 1)
        item = result["items"][0]
        self.assertIn("Monospace", item["tags"])
        detail = self.library.detail(item["id"])
        self.assertEqual(detail["rightsFiles"][0]["name"], "LICENSE.txt")
        self.library.edit(item["id"], {"source": "https://example.com/pack", "tags": "Favorites", "notes": "Purchased"})
        _, added = self.library.add(io.BytesIO(original), len(original), "Uploads/Example.zip")
        self.assertFalse(added)
        restored = Library(self.library.archive, self.library.inbox)
        self.assertEqual(restored.detail(item["id"])["source"], "https://example.com/pack")
        self.assertEqual(len(restored.detail(key)["origins"]), 2)
        with restored.open(key) as stream:
            self.assertEqual(stream.read(), original)
        with restored.open(item["id"]) as stream:
            self.assertEqual(stream.read(), b"font placeholder")

    def test_inbox_preserves_zip_and_unpacked_folder_together(self):
        source = self.library.inbox / "Fonts"
        unpacked = source / "Example"
        unpacked.mkdir(parents=True)
        with ZipFile(source / "Example.zip", "w") as archive:
            archive.writestr("Example.ttf", b"font")
        (unpacked / "Example.ttf").write_bytes(b"font")
        self.scan_inbox()
        archive = self.library.archive / "Files" / "Fonts"
        self.assertEqual((archive / "Example.zip").read_bytes(), (source / "Example.zip").read_bytes())
        self.assertEqual((archive / "Example" / "Example.ttf").read_bytes(), b"font")

    def test_same_folder_and_name_preserves_both_versions(self):
        path = "Fonts/Example/License.txt"
        older, _ = self.library.add(io.BytesIO(b"first"), 5, path)
        newer, _ = self.library.add(io.BytesIO(b"second"), 6, path)
        self.library.add(io.BytesIO(b"second"), 6, path)
        self.assertEqual(self.library.detail(older)["archivePaths"], ["Files/" + path])
        versions = list((self.library.archive / "Files/Fonts/Example").iterdir())
        self.assertEqual(sorted(file.read_bytes() for file in versions), [b"first", b"second"])
        self.assertEqual(len(self.library.detail(newer)["archivePaths"]), 1)
        with self.assertRaises(ValueError):
            self.library.add(io.BytesIO(b"outside"), 7, "../outside.txt")

    def test_folder_browsing_includes_descendants_and_pack_contents(self):
        source = io.BytesIO()
        with ZipFile(source, "w") as archive:
            archive.writestr("Artwork/example.svg", "<svg/>")
        original = source.getvalue()
        self.library.add(io.BytesIO(original), len(original), "Work/Posters/Example.zip")
        self.library.add(io.BytesIO(b"loose"), 5, "Work/Portfolio/notes.txt")
        self.library.add(io.BytesIO(b"outside"), 7, "Workshop/unrelated.txt")
        view = self.library.browse({"folder": ["Work/Posters"]})
        self.assertEqual(view["folders"], ["Work", "Work/Portfolio", "Work/Posters", "Workshop"])
        self.assertEqual({item["name"] for item in view["items"]}, {"Example.zip", "example.svg"})
        self.assertEqual({item["location"] for item in view["items"]}, {"Work/Posters"})
        self.assertEqual(self.library.browse({"folder": ["Work"]})["matches"], 3)

    def test_preset_collections_follow_zip_and_source_folder(self):
        source = io.BytesIO()
        with ZipFile(source, "w") as archive:
            archive.writestr("a.xmp", "<xmp/>")
            archive.writestr("nested/b.xmp", "<xmp/>")
            archive.writestr("license.txt", "license")
        original = source.getvalue()
        key, _ = self.library.add(io.BytesIO(original), len(original), "Looks/Film.zip")
        self.library.add(io.BytesIO(b"loose"), 5, "Looks/Studio/portrait.xmp")
        presets = self.library.browse({"group": ["Presets"]})
        self.assertEqual([(entry["name"], entry["count"]) for entry in presets["presetCollections"]],
                         [("Film", 2), ("Looks/Studio", 1)])
        pack = self.library.browse({"presetCollection": ["zip:" + key]})
        self.assertEqual({item["name"] for item in pack["items"]}, {"a.xmp", "b.xmp"})
        folder = self.library.browse({"presetCollection": ["folder:Looks/Studio"]})
        self.assertEqual([item["name"] for item in folder["items"]], ["portrait.xmp"])

    def test_inbox_and_incomplete_upload(self):
        source = self.library.inbox / "project"
        source.mkdir()
        (source / "brochure.indd").write_bytes(b"project")
        with self.assertRaises(ValueError):
            self.library.add(io.BytesIO(b"short"), 100, "partial.jpg")
        self.scan_inbox()
        self.assertEqual(self.library.scan_state["added"], 1)
        result = self.library.browse({"group": ["Adobe"]})
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["name"], "brochure.indd")

    def test_invalid_archive_is_preserved(self):
        data = b"not a ZIP"
        key, added = self.library.add(io.BytesIO(data), len(data), "broken.zip")
        self.assertTrue(added)
        self.assertTrue(self.library.detail(key)["warning"])
        with self.library.open(key) as stream:
            self.assertEqual(stream.read(), data)

    def test_font_panose_tags(self):
        header = b"OTTO" + struct.pack(">H", 1) + bytes(6)
        table = struct.pack(">4sIII", b"OS/2", 0, 28, 42)
        panose = bytes([2, 11, 5, 9]) + bytes(6)
        self.assertEqual(font_metadata_tags(io.BytesIO(header + table + bytes(32) + panose)),
                         ["Monospace", "Sans serif"])

    def test_font_families_group_existing_zip_members_and_keep_all_styles_searchable(self):
        source = io.BytesIO()
        with ZipFile(source, "w") as archive:
            archive.writestr("a.otf", named_font("Example Trial", "Regular"))
            archive.writestr("b.otf", named_font("Example Trial", "Black Italic"))
            archive.writestr("c.ttf", named_font("Example Variable Trial", "Regular", variable=True))
            archive.writestr("d.otf", named_font("Example Mono Trial", "Regular"))
        original = source.getvalue()
        key, _ = self.library.add(io.BytesIO(original), len(original), "Fonts/Example.zip")
        manifest = self.library.directory(key) / "metadata.json"
        pack = json.loads(manifest.read_text())
        for item in pack["members"]:
            del item["fontFamily"], item["fontStyle"], item["fontDetails"]
        manifest.write_text(json.dumps(pack))
        library = Library(self.library.archive, self.library.inbox)
        result = library.browse({"group": ["Fonts"]})
        self.assertEqual(result["matches"], 2)
        by_family = {item["family"]["name"]: item for item in result["items"]}
        self.assertEqual(by_family["Example Trial"]["fontStyle"], "Regular")
        self.assertEqual([variant["fontStyle"] for variant in by_family["Example Trial"]["family"]["variants"]],
                         ["Black Italic", "Regular", "Variable"])
        self.assertEqual(len(by_family["Example Mono Trial"]["family"]["variants"]), 1)
        direct = library.font_family(by_family["Example Trial"]["family"]["key"])
        self.assertEqual(direct["id"], by_family["Example Trial"]["id"])
        self.assertEqual(direct["family"], by_family["Example Trial"]["family"])
        with self.assertRaises(KeyError):
            library.font_family("unknown-family")
        found = library.browse({"q": ["black italic"]})["items"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["fontStyle"], "Black Italic")
        self.assertEqual(len(found[0]["family"]["variants"]), 3)
        self.assertNotIn("fontDetails", found[0])
        self.assertEqual(library.detail(found[0]["id"])["fontDetails"],
                         {"Designer": "Example Designer", "License": "Example license"})
        self.assertEqual(library.browse({"group": ["Fonts"], "pack": [key]})["matches"], 4)


if __name__ == "__main__":
    unittest.main()
