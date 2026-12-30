import json

from server.library import Library
from support import LibraryCase


class TrashTest(LibraryCase):
    def names(self):
        return sorted(item["name"] for *_, item, _ in self.library.entries()[1])

    def trash(self, *refs):
        return self.library.trash.move({"items": list(refs)})

    def files(self, folder="raw"):
        """All originals, or all unpacked copies."""
        return sorted(path.relative_to(self.library.archive).as_posix() for path in self.library.archive.glob(f"[A-Z]*/{folder}/**/*") if path.is_file())

    def test_a_loose_file_can_be_restored_until_the_trash_is_emptied(self):
        key, _ = self.add(b"one", "Client/a.svg")
        self.add(b"two", "Client/b.svg")
        self.assertEqual(self.trash(key), {"items": [key], "kept": []})
        self.assertEqual((self.names(), self.files()), (["b.svg"], ["Vectors/raw/Client/a.svg", "Vectors/raw/Client/b.svg"]))
        self.assertEqual(self.library.overview()["trash"], 1)
        self.library = Library(self.library.archive, self.library.inbox)
        self.assertEqual(self.names(), ["b.svg"])
        self.assertEqual(self.library.trash.restore({"items": [key]}), {"restored": 1})
        self.assertEqual((self.names(), self.library.trash.report()), (["a.svg", "b.svg"], []))
        self.trash(key)
        self.assertEqual(self.library.trash.empty(), {"deleted": 1, "freed": 3, "kept": []})
        self.assertEqual(self.files(), ["Vectors/raw/Client/b.svg"])
        self.assertFalse(self.library.directory(key).exists())
        with self.assertRaises(KeyError):
            self.library.get(key)

    def test_a_file_inside_an_archive_is_hidden_and_the_archive_stays_the_same(self):
        pack, data = self.github_pack()
        self.assertIn("Presets/unpacked/someone/looks/Kodak/Gold.xmp", self.files("unpacked"))
        gold = next(item["id"] for *_, item, _ in self.library.entries()[1] if item["name"] == "Gold.xmp")
        self.assertEqual(self.trash(gold)["items"], [gold])
        self.assertNotIn("Gold.xmp", self.names())
        self.assertNotIn("Presets/unpacked/someone/looks/Kodak/Gold.xmp", self.files("unpacked"))
        self.assertEqual(self.library.trash.report()[0]["archive"], "someone/looks")
        self.assertEqual(self.library.trash.empty()["deleted"], 0)
        self.assertEqual((self.library.archive / "Presets/raw/looks-main.zip").read_bytes(), data)
        self.library.trash.restore({"items": [gold]})
        self.assertIn("Gold.xmp", self.names())
        self.assertIn("Presets/unpacked/someone/looks/Kodak/Gold.xmp", self.files("unpacked"))

    def test_a_whole_archive_moves_as_one(self):
        pack, _ = self.github_pack()
        self.assertEqual(self.trash("source:" + pack)["items"], [pack])
        self.assertEqual((self.names(), self.files("unpacked"), self.files()), ([], [], ["Presets/raw/looks-main.zip"]))
        self.assertEqual(self.library.trash.report()[0]["files"], 5)
        self.library.trash.restore({"items": [pack]})
        self.assertEqual((len(self.names()), len(self.files("unpacked"))), (5, 3))
        self.trash("source:" + pack)
        self.library.trash.empty(pack)
        self.assertEqual((self.files(), self.library.packs), ([], {}))

    def test_hiding_the_last_file_moves_the_archive(self):
        pack, _ = self.add_zip("two.zip", {"a.svg": "a", "b.svg": "b"})
        self.trash(pack + "~0")
        self.assertEqual(self.trash(pack + "~1")["items"], [pack])
        self.library.trash.restore({"items": [pack]})
        self.assertEqual(self.names(), ["b.svg"])

    def test_adding_a_file_again_takes_it_out_of_the_trash(self):
        key, _ = self.add(b"one", "a.svg")
        self.trash(key)
        self.assertEqual(self.add(b"one", "a.svg"), (key, True))
        self.assertEqual((self.names(), self.library.overview()["trash"]), (["a.svg"], 0))

    def test_files_in_the_trash_are_no_reason_to_skip_an_import(self):
        pack, _ = self.add_zip("pack.zip", {"a.svg": "same", "b.svg": "other"})
        self.trash(pack + "~0")
        key, added = self.add(b"same", "a.svg")
        self.assertTrue(added)
        self.trash("source:" + pack)
        self.assertEqual((self.library.duplicates.report(), self.names()), ([], ["a.svg"]))

    def test_proof_of_rights_and_changed_files_are_never_deleted(self):
        pack, _ = self.github_pack()
        proof, _ = self.add(b"receipt", "receipt.pdf")
        self.library.edit_source(pack, {"documents": [proof]})
        self.assertEqual((self.trash(proof)["items"], len(self.trash(proof)["kept"])), ([], 1))
        key, _ = self.add(b"one", "a.svg")
        self.trash(key)
        path = self.library.archive / "Vectors/raw/a.svg"
        path.chmod(0o644)
        path.write_bytes(b"new")
        result = self.library.trash.empty()
        self.assertEqual((result["deleted"], path.read_bytes()), (0, b"new"))
        self.assertIn("changed outside", result["kept"][0]["reason"])

    def test_collections_forget_only_what_is_deleted(self):
        one, _ = self.add(b"one", "a.svg")
        two, _ = self.add(b"two", "b.svg")
        key = self.library.add_collection({"name": "Best", "add": [one, two]})
        self.trash(one)
        self.assertEqual(self.library.overview()["collections"][0]["count"], 1)
        self.assertEqual(self.library.browse({"collection": [key]})["collection"]["count"], 1)
        self.assertEqual(self.library.collections[key]["items"], [one, two])
        self.library.trash.empty()
        self.assertEqual(json.loads(self.library.collections_file.read_text())[key]["items"], [two])
