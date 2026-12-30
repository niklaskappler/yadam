import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time
import unicodedata
import unittest
from zipfile import ZipFile

from app import Library, font_metadata_tags
from presets import chapters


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
        archive = self.library.archive / "Files" / "Fonts"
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
        self.assertEqual(self.library.detail(older)["archivePath"], "Files/" + path)
        versions = list((self.library.archive / "Files/Fonts/Example").iterdir())
        self.assertEqual(sorted(file.read_bytes() for file in versions), [b"first", b"second"])
        self.assertEqual(len(self.library.packs[newer]["placements"]), 1)
        with self.assertRaises(ValueError):
            self.library.add(io.BytesIO(b"outside"), 7, "../outside.txt")

    def add_zip(self, name, files):
        source = io.BytesIO()
        with ZipFile(source, "w") as archive:
            for path, content in files.items():
                archive.writestr(path, content)
        data = source.getvalue()
        return self.library.add(io.BytesIO(data), len(data), name)[0], data

    def github_pack(self):
        return self.add_zip("looks-main.zip", {
            "looks-main/README.md": "Get it at https://github.com/someone/looks and https://github.com/other/tool",
            "looks-main/LICENSE": "Creative Commons Attribution 4.0 International",
            "looks-main/presets/Leica/Color/M9.xmp": "<xmp/>",
            "looks-main/presets/Leica/Mono.xmp": "<mono/>",
            "looks-main/presets/Kodak/Gold.xmp": "<gold/>",
        })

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
        base = self.library.archive / "Assets/Presets/someone/looks"
        self.assertEqual((base / "Leica/Color/M9.xmp").read_text(), "<xmp/>")
        original = self.library.archive / "Files/looks-main.zip"
        self.assertEqual(original.read_bytes(), data)
        self.assertFalse(original.stat().st_mode & 0o222)

    def test_renaming_a_source_moves_its_extracted_files(self):
        key, _ = self.github_pack()
        self.library.edit_source(key, {"name": "Studio/Film"})
        assets = self.library.archive / "Assets/Presets"
        self.assertTrue((assets / "Studio/Film/Leica/Color/M9.xmp").is_file())
        self.assertFalse((assets / "someone").exists())

    def test_extraction_stays_inside_the_archive_and_keeps_other_files(self):
        key, _ = self.add_zip("Bad.zip", {"../../escape.xmp": "<a/>", "ok/fine.xmp": "<b/>"})
        for path in self.library.packs[key]["extracted"].values():
            self.assertTrue((self.library.archive / path).resolve().is_relative_to(self.library.archive / "Assets"))
        self.assertFalse((self.library.archive.parent / "escape.xmp").exists())
        self.add_zip("One/Same.zip", {"a.xmp": "<one/>"})
        self.add_zip("Two/Same.zip", {"a.xmp": "<two/>"})
        contents = {path.read_text() for path in (self.library.archive / "Assets/Presets/Same").iterdir()}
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

    def test_presets_of_a_zip_form_one_pack_with_its_folders_as_chapters(self):
        key, _ = self.github_pack()
        self.library.add(io.BytesIO(b"<x/>"), 4, "Single.xmp")
        view = self.library.browse({"group": ["Presets"]})
        self.assertEqual((view["matches"], view["sets"], view["found"], view["groups"]["Presets"]), (2, 1, 4, 4))
        pack, single = view["items"]
        self.assertEqual((pack["set"]["id"], pack["set"]["name"], pack["set"]["count"]), (key, "someone/looks", 3))
        self.assertEqual(pack["set"]["chapters"], [{"path": "Kodak", "count": 1}, {"path": "Leica", "count": 2}])
        self.assertEqual({cover["name"] for cover in pack["set"]["covers"]}, {"Gold.xmp", "M9.xmp", "Mono.xmp"})
        self.assertEqual(single["name"], "Single.xmp")
        # A search for the pack finds the pack. A search for a preset finds the preset.
        self.assertEqual(self.library.browse({"q": ["someone"], "group": ["Presets"]})["sets"], 1)
        found = self.library.browse({"q": ["m9"]})
        self.assertEqual((found["sets"], [item["name"] for item in found["items"]]), (0, ["M9.xmp"]))
        self.assertEqual(self.library.browse({"source": [key], "group": ["Presets"]})["matches"], 3)

    def test_whole_packs_and_single_presets_can_be_collected(self):
        key, _ = self.github_pack()
        preset = self.library.browse({"q": ["m9"]})["items"][0]["id"]
        collection = self.library.add_collection({"name": "Film", "add": ["set:" + key]})
        self.assertEqual(self.library.browse({"collection": [collection]})["sets"], 1)
        self.assertEqual(self.library.detail(preset)["collections"][0]["name"], "Film")
        self.library.edit_collection(collection, {"add": [preset], "remove": ["set:" + key]})
        view = self.library.browse({"collection": [collection]})
        self.assertEqual((view["sets"], view["items"][0]["id"]), (0, preset))

    def test_flat_packs_use_lightroom_groups_and_older_packs_are_upgraded(self):
        def preset(group):
            look = "<crs:Look><crs:Group><rdf:li>Profiles</rdf:li></crs:Group></crs:Look>"
            return look + (f'<crs:Group><rdf:Alt><rdf:li xml:lang="x-default">{group}</rdf:li></rdf:Alt></crs:Group>' if group else "")
        key, _ = self.add_zip("Flat.zip", {"Look 10.xmp": preset("Color"), "Look 2.xmp": preset("Color"),
                                           "a.xmp": preset("Black &amp; White"), "b.xmp": preset("")})
        self.add_zip("Folders.zip", {"One/a.xmp": preset("Color"), "Two/b.xmp": preset("Mono")})
        manifest = self.library.directory(key) / "metadata.json"
        pack = json.loads(manifest.read_text())
        for item in pack["members"]:
            del item["presetGroup"]
        manifest.write_text(json.dumps(pack))
        library = Library(self.library.archive, self.library.inbox)
        library.prepare()
        flat, folders = [item["set"] for item in library.browse({"group": ["Presets"]})["items"]]
        self.assertEqual([chapter["path"] for chapter in flat["chapters"]], ["Black & White", "Color"])
        self.assertEqual([chapter["path"] for chapter in folders["chapters"]], ["One", "Two"])
        view = library.browse({"source": [key], "folder": ["Color"]})
        self.assertEqual([item["name"] for item in view["items"]], ["Look 2.xmp", "Look 10.xmp"])

    def test_lightroom_templates_are_presets_only_when_they_hold_a_look(self):
        key, _ = self.add_zip("Old.zip", {"Looks/Warm.lrtemplate": 's = {\r\ttype = "Develop",\r}', "Export/Web.lrtemplate": 's = { type = "Export" }',
                                          "Local/Sky.lrtemplate": 's = { type = "LocalizedAdjustmentPreset" }'})
        items = {item["name"]: item["develop"] for item in self.library.browse({"source": [key]})["items"]}
        self.assertEqual(items, {"Warm.lrtemplate": True, "Web.lrtemplate": False, "Sky.lrtemplate": False})
        view = self.library.browse({"group": ["Presets"]})
        self.assertEqual((view["found"], view["groups"]), (2, {"Presets": 2, "Other": 1}))
        self.assertEqual([cover["name"] for cover in view["items"][0]["set"]["covers"]], ["Warm.lrtemplate"])

    def test_loose_duplicates_are_found_by_content(self):
        key, _ = self.github_pack()
        def add(content, path, **options):
            return self.library.add(io.BytesIO(content), len(content), path, **options)
        twin, added = add(b"<gold/>", "Mine/Renamed.xmp")
        self.assertFalse(added)
        self.assertEqual(self.library.places([twin])[twin], {"source": key, "name": "someone/looks", "folder": "Kodak", "file": "Gold.xmp"})
        # The same name with other content is a different file.
        first, added = add(b"<gold2/>", "Mine/Gold.xmp")
        self.assertTrue(added)
        self.assertEqual(add(b"<gold2/>", "Other/Copy.xmp"), (first, False))
        self.assertFalse((self.library.archive / "Files/Other").exists())
        # The same license in another folder is kept. In an unpacked copy of the archive it is a duplicate.
        license_text = b"Creative Commons Attribution 4.0 International"
        self.assertTrue(add(license_text, "Mine/LICENSE")[1])
        self.assertFalse(add(b"<mono/>", "Copy/presets/Leica/Mono.xmp")[1])
        self.library.packs.pop(hashlib.sha256(license_text).hexdigest())
        self.assertFalse(add(license_text, "Copy/LICENSE")[1])
        # Files attached as proof are always kept.
        self.assertTrue(add(b"<gold/>", "Rights/proof.xmp", keep=True)[1])

    def test_an_archive_added_after_its_unpacked_folder_can_replace_it(self):
        files = {"Pack/Leica/a.xmp": b"<a/>", "Pack/Leica/b.xmp": b"<b/>", "Pack/README.txt": b"Hello"}
        ids = {}
        for path, content in {**files, "Pack/own.xmp": b"<own/>", "Other/README.txt": b"Hello!"}.items():
            ids[path], _ = self.library.add(io.BytesIO(content), len(content), "Mine/" + path)
        self.library.edit(ids["Pack/Leica/a.xmp"], {"tags": ["Favorite"]})
        single = self.library.add_collection({"name": "One", "add": [ids["Pack/Leica/a.xmp"]]})
        self.assertEqual(self.library.duplicates.report(), [])
        key, _ = self.add_zip("pack.zip", files)
        group, = self.library.duplicates.report()
        self.assertEqual((group["source"], group["archive"], group["count"], group["total"]), ("folder:Mine", key, 3, 5))
        result = self.library.duplicates.resolve("folder:Mine")
        self.assertEqual(result, {"removed": 3, "kept": []})
        library = Library(self.library.archive, self.library.inbox)
        self.assertEqual(library.duplicates.report(), [])
        view = library.browse({"collection": [single]})
        self.assertEqual((view["items"][0]["source"]["id"], view["items"][0]["tags"]), (key, ["Favorite"]))
        left = {path.relative_to(library.archive / "Files").as_posix() for path in (library.archive / "Files").rglob("*") if path.is_file()}
        self.assertEqual(left, {"pack.zip", "Mine/Pack/own.xmp", "Mine/Other/README.txt"})

    def test_duplicates_with_their_own_rights_or_a_damaged_archive_are_kept(self):
        loose, _ = self.library.add(io.BytesIO(b"<a/>"), 4, "Mine/a.xmp")
        key, _ = self.add_zip("pack.zip", {"a.xmp": b"<a/>"})
        self.library.edit_source("folder:Mine", {"rights": {"usage": "personal"}})
        self.library.edit_source(key, {"rights": {"usage": "commercial"}})
        self.assertEqual(self.library.duplicates.resolve("folder:Mine")["removed"], 0)
        self.library.edit_source(key, {"rights": {"usage": "personal"}})
        self.library.duplicates.report()
        original = self.library.archive / "Files/pack.zip"
        original.chmod(0o644)
        original.write_bytes(b"damaged")
        self.assertEqual(self.library.duplicates.resolve("folder:Mine")["removed"], 0)
        with self.library.open(loose) as stream:
            self.assertEqual(stream.read(), b"<a/>")

    @unittest.skipUnless(shutil.which("bsdtar"), "bsdtar is not installed")
    def test_other_archive_formats_work_like_a_zip(self):
        folder = self.library.inbox / "source"
        (folder / "Pack/Größe").mkdir(parents=True)
        (folder / "Pack/Größe/a.xmp").write_text("<a/>")
        (folder / "Pack/b.xmp").write_text("<b/>")
        packed = Path(self.temp.name) / "pack.7z"
        subprocess.run(["bsdtar", "--format", "7zip", "-cf", packed, "-C", folder, "Pack"], check=True)
        data = packed.read_bytes()
        key, _ = self.library.add(io.BytesIO(data), len(data), "pack.7z")
        view = self.library.browse({"source": [key]})
        self.assertEqual({(item["name"], unicodedata.normalize("NFC", item["folder"])) for item in view["items"]},
                         {("a.xmp", "Größe"), ("b.xmp", "")})
        self.assertEqual((self.library.archive / "Files/pack.7z").read_bytes(), data)
        self.assertTrue((self.library.archive / "Assets/Presets/pack/b.xmp").is_file())
        (self.library.directory(key) / "contents.zip").unlink()
        with self.library.open(view["items"][0]["id"]) as stream:
            self.assertIn(stream.read(), {b"<a/>", b"<b/>"})
        self.assertFalse(self.library.add(io.BytesIO(b"<a/>"), 4, "Loose/copy.xmp")[1])
        broken, _ = self.library.add(io.BytesIO(b"not a RAR"), 9, "broken.rar")
        self.assertIn("could not be read", self.library.source(broken)["warning"])

    def test_a_folder_holding_most_of_a_pack_is_opened_up(self):
        self.assertEqual(chapters(["Presets/Film"] * 5 + ["Presets/Mono"] * 4 + ["Extra/Old"]),
                         [{"path": "Extra", "count": 1}, {"path": "Presets/Film", "count": 5}, {"path": "Presets/Mono", "count": 4}])
        self.assertEqual(chapters(["Film"] * 9 + ["Mono", ""]), [{"path": "Film", "count": 9}, {"path": "Mono", "count": 1}])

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
        result = self.library.browse({"group": ["Adobe"]})
        self.assertEqual(result["matches"], 1)
        self.assertEqual(result["items"][0]["name"], "brochure.indd")

    def test_invalid_archive_is_preserved(self):
        data = b"not a ZIP"
        key, added = self.library.add(io.BytesIO(data), len(data), "broken.zip")
        self.assertTrue(added)
        self.assertTrue(self.library.detail(key)["source"]["warning"])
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
        self.assertEqual(library.browse({"group": ["Fonts"], "source": [key]})["matches"], 2)


if __name__ == "__main__":
    unittest.main()
