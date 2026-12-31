import io
import json
from zipfile import ZipFile

from server.library import Library
from support import LibraryCase, named_font


class LibraryTest(LibraryCase):
    def test_pack_import_search_and_restore(self):
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            archive.writestr("Fonts/Example-Rounded-Mono.otf", b"font placeholder")
            archive.writestr("LICENSE.txt", b"example usage document")
            archive.writestr("art/cover.svg", b"<svg/>")
        original = buffer.getvalue()
        key, added = self.library.add(io.BytesIO(original), len(original), "Foundry/Example.zip")
        self.assertTrue(added)
        result = self.library.browse({"q": ["example"], "group": ["Fonts"], "tag": ["Rounded"]})
        self.assertEqual(result["matches"], 1)
        item = result["items"][0]
        self.assertIn("Monospace", item["tags"])
        detail = self.library.detail(item["id"])
        self.assertEqual(detail["source"]["bundled"][0]["name"], "LICENSE.txt")
        self.assertEqual(detail["source"]["original"]["name"], "Example.zip")
        self.library.edit(item["id"], {"tags": ["Favorites"]})
        self.library.edit_source(key, {"url": "https://example.com/pack", "notes": "Purchased"})
        _, added = self.library.add(io.BytesIO(original), len(original), "Uploads/Example.zip")
        self.assertFalse(added)
        restored = Library(self.library.archive, self.library.inbox)
        self.assertEqual(restored.detail(item["id"])["source"]["url"], "https://example.com/pack")
        self.assertEqual(len(restored.packs[key]["origins"]), 2)
        with restored.open(key) as stream:
            self.assertEqual(stream.read(), original)
        with restored.open(item["id"]) as stream:
            self.assertEqual(stream.read(), b"font placeholder")

    def test_inbox_recognizes_an_unpacked_folder_next_to_its_zip(self):
        source = self.library.inbox / "Fonts"
        unpacked = source / "Example"
        unpacked.mkdir(parents=True)
        with ZipFile(source / "Example.zip", "w") as archive:
            archive.writestr("Example.ttf", b"font")
        (unpacked / "Example.ttf").write_bytes(b"font")
        (unpacked / "New.ttf").write_bytes(b"other")
        self.scan_inbox()
        archive = self.library.archive / "Fonts" / "raw"
        self.assertEqual((archive / "Example.zip").read_bytes(), (source / "Example.zip").read_bytes())
        self.assertFalse((archive / "Example" / "Example.ttf").exists())
        self.assertEqual((archive / "Example" / "New.ttf").read_bytes(), b"other")
        state = self.library.scan_state
        self.assertEqual((state["added"], state["skipped"]), (2, 1))
        self.assertEqual((state["duplicates"][0]["path"], state["duplicates"][0]["match"]["name"]), ("Fonts/Example/Example.ttf", "Example"))

    def test_same_folder_and_name_preserves_both_versions(self):
        path = "Fonts/Example/License.txt"
        older, _ = self.library.add(io.BytesIO(b"first"), 5, path)
        newer, _ = self.library.add(io.BytesIO(b"second"), 6, path)
        self.library.add(io.BytesIO(b"second"), 6, path)
        self.assertEqual(self.library.detail(older)["archivePath"], "Documents/raw/" + path)
        versions = list((self.library.archive / "Documents/raw/Fonts/Example").iterdir())
        self.assertEqual(sorted(file.read_bytes() for file in versions), [b"first", b"second"])
        self.assertEqual(len(self.library.packs[newer]["placements"]), 1)
        with self.assertRaises(ValueError):
            self.library.add(io.BytesIO(b"outside"), 7, "../outside.txt")

    def test_github_zip_becomes_a_named_source_with_tidy_folders(self):
        key, data = self.github_pack()
        source = self.library.source(key)
        self.assertEqual(source["name"], "someone/looks")
        self.assertEqual(source["url"], "https://github.com/someone/looks")
        self.assertEqual((source["detected"]["license"], source["detected"]["file"]), ("CC BY 4.0", "LICENSE"))
        self.assertEqual(source["rights"], {})
        self.assertEqual({item["name"] for item in source["bundled"]}, {"README.md", "LICENSE"})
        view = self.library.browse({"source": [key], "group": ["Presets"]})
        self.assertEqual([entry["path"] for entry in view["folders"]], ["Kodak", "Leica", "Leica/Color"])
        leica = self.library.browse({"source": [key], "group": ["Presets"], "folder": ["Leica"]})
        self.assertEqual({item["name"] for item in leica["items"]}, {"M9.xmp", "Mono.xmp"})
        base = self.library.archive / "Presets/unpacked/someone/looks"
        self.assertEqual((base / "Leica/Color/M9.xmp").read_text(), "<xmp/>")
        original = self.library.archive / "Presets/raw/looks-main.zip"
        self.assertEqual(original.read_bytes(), data)
        self.assertFalse(original.stat().st_mode & 0o222)

    def test_renaming_a_source_moves_its_extracted_files(self):
        key, _ = self.github_pack()
        self.library.edit_source(key, {"name": "Studio/Film"})
        assets = self.library.archive / "Presets/unpacked"
        self.assertTrue((assets / "Studio/Film/Leica/Color/M9.xmp").is_file())
        self.assertFalse((assets / "someone").exists())

    def test_extraction_stays_inside_the_archive_and_keeps_other_files(self):
        key, _ = self.add_zip("Bad.zip", {"../../escape.xmp": "<a/>", "ok/fine.xmp": "<b/>"})
        for path in self.library.packs[key]["extracted"].values():
            self.assertTrue((self.library.archive / path).resolve().is_relative_to(self.library.archive / "Presets/unpacked"))
        self.assertFalse((self.library.archive.parent / "escape.xmp").exists())
        self.add_zip("One/Same.zip", {"a.xmp": "<one/>"})
        self.add_zip("Two/Same.zip", {"a.xmp": "<two/>"})
        contents = {path.read_text() for path in (self.library.archive / "Presets/unpacked/Same").iterdir()}
        self.assertEqual(contents, {"<one/>", "<two/>"})

    def test_rights_are_validated_and_link_documents(self):
        key, _ = self.github_pack()
        receipt, _ = self.library.add(io.BytesIO(b"paid"), 4, "Rights/receipt.pdf")
        self.library.edit_source(key, {"rights": {"usage": "commercial", "license": "CC BY 4.0", "expires": "2030-01-31"},
                                       "documents": [receipt], "usedIn": ["Poster"]})
        source = Library(self.library.archive, self.library.inbox).source(key)
        self.assertEqual(source["rights"]["usage"], "commercial")
        self.assertEqual(source["documents"][0]["name"], "receipt.pdf")
        self.assertEqual(source["usedIn"], ["Poster"])
        view = self.library.browse({"usage": ["commercial"]})
        self.assertEqual((view["found"], view["usages"]), (5, {"commercial": 5, "none": 1}))
        for rights in ({"usage": "anything"}, {"usage": "", "url": "javascript:1"}, {"usage": "", "expires": "soon"}):
            with self.assertRaises(ValueError):
                self.library.edit_source(key, {"rights": rights})

    def test_collections_mix_sources_and_font_families(self):
        key, _ = self.github_pack()
        preset = self.library.browse({"q": ["m9"]})["items"][0]["id"]
        font = named_font("Example Sans", "Regular")
        self.library.add(io.BytesIO(font), len(font), "a.otf")
        collection = self.library.add_collection({"name": "Campaign", "add": [preset]})
        self.library.edit_collection(collection, {"add": ["family:examplesans"]})
        self.assertEqual(self.library.browse({"collection": [collection]})["matches"], 2)
        self.assertEqual(self.library.detail(preset)["collections"][0]["name"], "Campaign")
        restored = Library(self.library.archive, self.library.inbox)
        restored.edit_collection(collection, {"remove": [preset]})
        self.assertEqual(restored.browse({"collection": [collection]})["matches"], 1)
        with self.assertRaises(ValueError):
            restored.add_collection({"name": "campaign"})
        restored.delete_collection(collection)
        self.assertEqual(restored.overview()["collections"], [])
        self.assertIn(key, restored.packs)

    def test_loose_folder_is_one_source_and_new_files_inherit_its_rights(self):
        self.library.add(io.BytesIO(b"one"), 3, "Shoot/Day 1/a.jpg")
        self.library.edit_source("folder:Shoot", {"rights": {"usage": "personal"}})
        self.library.add(io.BytesIO(b"two"), 3, "Shoot/Day 2/b.jpg")
        view = self.library.browse({"source": ["folder:Shoot"]})
        self.assertEqual([entry["path"] for entry in view["folders"]], ["Day 1", "Day 2"])
        self.assertEqual({item["usage"] for item in view["items"]}, {"personal"})

    def test_prepare_upgrades_packs_from_earlier_versions(self):
        key, _ = self.github_pack()
        manifest = self.library.directory(key) / "metadata.json"
        pack = json.loads(manifest.read_text())
        for field in ("name", "detected", "extracted", "added"):
            del pack[field]
        manifest.write_text(json.dumps({**pack, "source": ""}))
        library = Library(self.library.archive, self.library.inbox)
        library.prepare()
        self.assertEqual(library.source(key)["name"], "someone/looks")
        self.assertEqual(len(library.packs[key]["extracted"]), 3)

    def test_inbox_and_incomplete_upload(self):
        source = self.library.inbox / "project"
        source.mkdir()
        (source / "brochure.indd").write_bytes(b"project")
        with self.assertRaises(ValueError):
            self.library.add(io.BytesIO(b"short"), 100, "partial.jpg")
        self.scan_inbox()
        self.assertEqual(self.library.scan_state["added"], 1)
        result = self.library.browse({"group": ["Design"]})
        self.assertEqual(result["matches"], 1)
        self.assertEqual(result["items"][0]["name"], "brochure.indd")
