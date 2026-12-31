import hashlib
import io
import unittest

from server.duplicates import needs_context, roots
from server.library import Library
from support import LibraryCase


class DuplicatesTest(unittest.TestCase):
    def test_folders_line_up_from_the_file_upwards(self):
        self.assertEqual(roots("Mine/Leica/a.xmp", "Pack/Leica/a.xmp"), [("Mine/Leica", "Pack/Leica"), ("Mine", "Pack")])
        self.assertEqual(roots("a.xmp", "Pack/a.xmp"), [("", "Pack")])
        self.assertEqual(roots("Mine/a.xmp", "Mine/b.xmp"), [])

    def test_documents_and_empty_files_need_context(self):
        preset = {"group": "Presets", "rights": False, "size": 4}
        self.assertFalse(needs_context(preset))
        for change in ({"group": "Documents"}, {"rights": True}, {"size": 0}):
            self.assertTrue(needs_context({**preset, **change}), change)


class DuplicatesInTheLibraryTest(LibraryCase):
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
        self.assertFalse((self.library.archive / "Presets/raw/Other").exists())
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
        left = {path.relative_to(library.archive).as_posix() for path in library.archive.glob("[A-Z]*/raw/**/*") if path.is_file()}
        self.assertEqual(left, {"Presets/raw/pack.zip", "Presets/raw/Mine/Pack/own.xmp", "Presets/raw/Mine/Other/README.txt"})

    def test_duplicates_with_their_own_rights_or_a_damaged_archive_are_kept(self):
        loose, _ = self.library.add(io.BytesIO(b"<a/>"), 4, "Mine/a.xmp")
        key, _ = self.add_zip("pack.zip", {"a.xmp": b"<a/>"})
        self.library.edit_source("folder:Mine", {"rights": {"usage": "personal"}})
        self.library.edit_source(key, {"rights": {"usage": "commercial"}})
        self.assertEqual(self.library.duplicates.resolve("folder:Mine")["removed"], 0)
        self.library.edit_source(key, {"rights": {"usage": "personal"}})
        self.library.duplicates.report()
        original = self.library.archive / "Presets/raw/pack.zip"
        original.chmod(0o644)
        original.write_bytes(b"damaged")
        self.assertEqual(self.library.duplicates.resolve("folder:Mine")["removed"], 0)
        with self.library.open(loose) as stream:
            self.assertEqual(stream.read(), b"<a/>")
