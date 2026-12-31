import json

from server.library import Library
from support import LibraryCase


class NewTypesTest(LibraryCase):
    def test_add_ons_are_found_by_what_they_are(self):
        for name in ("Ink.abr", "Paper.pat", "Sky.grd", "Brand.ase", "chair.obj"):
            self.add(name.encode(), name)
        self.assertEqual(self.library.overview()["groups"], {"Add-ons": 4, "3D": 1})
        self.assertEqual(self.library.browse({"group": ["Add-ons"]})["apps"], {"Brushes": 1, "Gradients": 1, "Patterns": 1, "Swatches": 1})
        self.assertEqual([item["name"] for item in self.library.browse({"group": ["Add-ons"], "app": ["Brushes"]})["items"]], ["Ink.abr"])

    def test_types_that_became_known_later_are_sorted_and_unpacked_at_start(self):
        packed, _ = self.add_zip("Kit.zip", {"a/chair.fbx": "chair", "a/ink.abr": "ink", "a/notes.txt": "notes"})
        path = self.library.directory(packed) / "metadata.json"
        pack = json.loads(path.read_text())
        for item in pack["members"]:
            item["group"] = "Other" if item["ext"] != "txt" else item["group"]
        for copy in pack.pop("extracted").values():
            (self.library.archive / copy).unlink()
        path.write_text(json.dumps({**pack, "extracted": {}}))
        library = Library(self.library.archive, self.library.inbox)
        library.prepare()
        self.assertEqual(library.overview()["groups"], {"3D": 1, "Add-ons": 1, "Documents": 1})
        self.assertEqual(sorted(library.packs[packed]["extracted"].values()), ["3D/unpacked/Kit/chair.fbx", "Add-ons/unpacked/Kit/ink.abr"])

    def test_folders_of_the_storage_itself_are_not_imported(self):
        for name in ("#recycle/old.svg", "Icons/@eaDir/a.svg", "Icons/a.svg"):
            path = self.library.inbox / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        self.scan_inbox()
        self.assertEqual([item["name"] for item in self.library.browse({})["items"]], ["a.svg"])
        self.assertEqual(self.library.scan_state["added"], 1)
