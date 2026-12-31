import os
from unittest.mock import patch

from server.folders import list_folder
from server.library import Library
from support import LibraryCase, named_font


class OperationsTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.logo, _ = self.add(b"logo", "Client/logo.svg")
        self.icon, _ = self.add(b"icon", "Client/Icons/icon.svg")
        self.brief, _ = self.add(b"brief", "Client/brief.txt")
        self.font, _ = self.add(named_font("Example", "Bold"), "Bold.otf")
        self.pack, _ = self.github_pack()
        self.work = self.library.operations

    def files(self, top="Vectors/raw"):
        root = self.library.archive / top
        return sorted(path.relative_to(root).as_posix() + ("/" if path.is_dir() else "") for path in root.rglob("*") if path.is_file() or not any(path.iterdir()))

    def shown(self, path):
        found = list_folder(self.library, {"path": [path]})
        return [entry["name"] for entry in (*found["folders"], *found["items"])]

    def refuse(self, action, message, **fields):
        before = self.files("."), {key: pack.get("placements") for key, pack in self.library.packs.items()}
        with self.assertRaisesRegex(ValueError, message):
            action(fields)
        self.assertEqual(before, (self.files("."), {key: pack.get("placements") for key, pack in self.library.packs.items()}))

    def move(self, *paths, to):
        return self.work.transfer({"paths": list(paths), "to": to}, copy=False)

    def copy(self, *paths, to):
        return self.work.transfer({"paths": list(paths), "to": to}, copy=True)

    def intact(self):
        """The records match the disk, also after a restart."""
        library = Library(self.library.archive, self.library.inbox)
        library.integrity.run(list(library.packs))
        self.assertEqual(library.integrity.report()["problems"], [])
        for pack in library.packs.values():
            for place in pack["placements"].values():
                self.assertTrue((library.archive / place).is_file(), place)

    def test_new_folders(self):
        self.assertEqual(self.work.create({"path": "Vectors/raw", "name": " Logos "}), {"path": "Vectors/raw/Logos"})
        self.assertEqual(self.shown("Vectors/raw"), ["Client", "Logos"])
        self.refuse(self.work.create, "already exists", path="Vectors/raw", name="Logos")
        for name in ("a/b", "..", ".hidden", "a:b", ""):
            self.refuse(self.work.create, "name", path="Vectors/raw", name=name)
        for path in ("Vectors", "Presets/unpacked", "Presets/unpacked/someone"):
            self.refuse(self.work.create, "inside raw", path=path, name="New")
        self.refuse(self.work.create, "not part of the library", path=".yadam", name="New")
        self.refuse(self.work.create, "Invalid", path="Vectors/raw/../..", name="New")

    def test_files_and_folders_move_with_everything_inside(self):
        self.work.create({"path": "Vectors/raw", "name": "Archive"})
        self.work.create({"path": "Vectors/raw/Client", "name": "Empty"})
        result = self.move("Vectors/raw/Client", "Vectors/raw/Client/logo.svg", to="Vectors/raw/Archive")
        self.assertEqual(result, {"paths": ["Vectors/raw/Archive/Client"], "kept": []})
        self.assertEqual(self.files(), ["Archive/Client/Empty/", "Archive/Client/Icons/icon.svg", "Archive/Client/brief.txt", "Archive/Client/logo.svg"])
        self.move("Vectors/raw/Archive/Client/logo.svg", to="Vectors/raw")
        self.assertEqual(self.shown("Vectors/raw"), ["Archive", "logo.svg"])
        # Rights and collections belong to the source, so moving does not change them.
        self.assertEqual(self.library.detail(self.logo)["source"]["id"], "folder:Client")
        self.intact()

    def test_adding_a_moved_file_again_does_not_bring_it_back_to_the_old_place(self):
        self.work.create({"path": "Vectors/raw", "name": "New"})
        self.move("Vectors/raw/Client/logo.svg", to="Vectors/raw/New")
        self.add(b"logo", "Client/logo.svg", keep=True)
        self.assertEqual(self.files(), ["Client/Icons/icon.svg", "Client/brief.txt", "New/logo.svg"])

    def test_nothing_is_overwritten(self):
        self.add(b"other", "logo.svg")
        result = self.move("Vectors/raw/Client/logo.svg", to="Vectors/raw")
        self.assertEqual(result["paths"], ["Vectors/raw/logo 2.svg"])
        self.assertEqual((self.library.archive / "Vectors/raw/logo.svg").read_bytes(), b"other")
        self.assertEqual(self.copy("Vectors/raw/Client", to="Vectors/raw")["paths"], ["Vectors/raw/Client 2"])
        self.intact()

    def test_the_structure_of_the_library_stays(self):
        for path in ("Vectors", "Vectors/raw", "Presets/unpacked"):
            self.refuse(lambda fields: self.work.transfer(fields, copy=False), "structure", paths=[path], to="Fonts/raw")
            self.refuse(self.work.remove, "structure", paths=[path])
            self.refuse(self.work.rename, "structure", path=path, name="New")
        self.refuse(lambda fields: self.work.transfer(fields, copy=False), "unpacked from an archive", paths=["Presets/unpacked/someone/looks/Kodak/Gold.xmp"], to="Presets/raw")
        self.refuse(lambda fields: self.work.transfer(fields, copy=True), "inside raw", paths=["Presets/raw/looks-main.zip"], to="Presets/unpacked")
        self.refuse(lambda fields: self.work.transfer(fields, copy=False), "into itself", paths=["Vectors/raw/Client"], to="Vectors/raw/Client/Icons")
        self.refuse(lambda fields: self.work.transfer(fields, copy=False), "no longer exists", paths=["Vectors/raw/missing.svg"], to="Vectors/raw")

    def test_files_stay_with_their_type_but_documents_can_go_anywhere(self):
        self.refuse(lambda fields: self.work.transfer(fields, copy=False), "belongs to Vectors", paths=["Vectors/raw/Client/brief.txt", "Vectors/raw/Client/logo.svg"], to="Fonts/raw")
        self.assertEqual(self.move("Vectors/raw/Client/brief.txt", to="Fonts/raw")["paths"], ["Fonts/raw/brief.txt"])
        self.intact()

    def test_a_copy_is_the_same_file_in_two_places(self):
        self.work.create({"path": "Vectors/raw", "name": "Best"})
        self.copy("Vectors/raw/Client/logo.svg", to="Vectors/raw/Best")
        self.copy("Vectors/raw/Client/logo.svg", to="Vectors/raw/Client")
        self.assertEqual(self.files(), ["Best/logo.svg", "Client/Icons/icon.svg", "Client/brief.txt", "Client/logo 2.svg", "Client/logo.svg"])
        self.assertEqual(self.library.overview()["groups"]["Vectors"], 2)
        self.intact()
        result = self.work.remove({"paths": ["Vectors/raw/Client/logo.svg", "Vectors/raw/Client/logo 2.svg"]})
        self.assertEqual((result["items"], result["copies"]), ([], 2))
        self.intact()
        self.assertEqual(self.work.remove({"paths": ["Vectors/raw/Best/logo.svg"]})["items"], [self.logo])
        self.assertTrue((self.library.archive / "Vectors/raw/Best/logo.svg").is_file())

    def test_a_copy_is_only_deleted_if_the_other_one_is_intact(self):
        # Without hard links, the two copies are separate files.
        with patch("os.link", side_effect=OSError):
            self.copy("Vectors/raw/Client/logo.svg", to="Vectors/raw")
        other = self.library.archive / "Vectors/raw/logo.svg"
        other.chmod(0o644)
        other.write_bytes(b"damaged")
        result = self.work.remove({"paths": ["Vectors/raw/Client/logo.svg"]})
        self.assertIn("damaged", result["kept"][0]["reason"])
        self.assertIn("outside Yadam", self.work.remove({"paths": ["Vectors/raw/logo.svg"]})["kept"][0]["reason"])
        self.assertIn("Client/logo.svg", self.files())

    def test_deleting_a_folder_puts_its_files_in_the_trash(self):
        self.work.create({"path": "Vectors/raw/Client", "name": "Empty"})
        (self.library.archive / "Vectors/raw/Client/Empty/.DS_Store").write_bytes(b"x")
        result = self.work.remove({"paths": ["Vectors/raw/Client"]})
        self.assertEqual((sorted(result["items"]), result["kept"]), (sorted([self.logo, self.icon, self.brief]), []))
        self.assertEqual(self.shown("Vectors/raw"), [])
        self.assertFalse((self.library.archive / "Vectors/raw/Client/Empty").exists())
        self.refuse(self.work.create, "in the trash", path="Vectors/raw", name="Client")
        self.library.trash.restore({"items": result["items"]})
        self.assertEqual(self.shown("Vectors/raw/Client"), ["Icons", "brief.txt", "logo.svg"])

    def test_files_that_are_not_from_yadam_are_never_deleted(self):
        mine = self.library.archive / "Vectors/raw/Client/mine.sketch"
        mine.write_text("mine")
        result = self.work.remove({"paths": ["Vectors/raw/Client"]})
        self.assertIn("1 file that is not from Yadam", result["kept"][0]["reason"])
        self.assertEqual(mine.read_text(), "mine")

    def test_deleting_an_unpacked_file_hides_it_and_an_archive_goes_as_a_whole(self):
        result = self.work.remove({"paths": ["Presets/unpacked/someone/looks/Kodak"]})
        self.assertEqual(result["items"], [self.pack + "~4"])
        self.assertEqual(self.shown("Presets/unpacked/someone/looks"), ["Leica"])
        self.assertTrue((self.library.archive / "Presets/raw/looks-main.zip").is_file())
        self.assertEqual(self.work.remove({"paths": ["Presets/raw/looks-main.zip"]})["items"], [self.pack])
        self.assertEqual(self.files("Presets"), ["raw/looks-main.zip"])

    def test_renaming(self):
        self.assertEqual(self.work.rename({"path": "Vectors/raw/Client/logo.svg", "name": "Mark"}), {"path": "Vectors/raw/Client/Mark.svg"})
        self.assertEqual(self.library.detail(self.logo)["name"], "Mark.svg")
        self.add(b"second", "Client/second.svg")
        self.refuse(self.work.rename, "already exists", path="Vectors/raw/Client/second.svg", name="Mark.svg")
        self.assertEqual(self.work.rename({"path": "Vectors/raw/Client", "name": "Customer"}), {"path": "Vectors/raw/Customer"})
        self.assertEqual(self.files(), ["Customer/Icons/icon.svg", "Customer/Mark.svg", "Customer/brief.txt", "Customer/second.svg"])
        self.intact()

    def test_only_the_case_of_a_name_can_change(self):
        self.work.rename({"path": "Vectors/raw/Client", "name": "CLIENT"})
        self.work.rename({"path": "Vectors/raw/CLIENT/logo.svg", "name": "LOGO.svg"})
        self.assertIn("CLIENT", os.listdir(self.library.archive / "Vectors/raw"))
        self.assertIn("LOGO.svg", os.listdir(self.library.archive / "Vectors/raw/CLIENT"))
        self.intact()

    def test_links_do_not_lead_out_of_the_library(self):
        outside = self.library.archive.parent / "outside"
        (outside / "empty").mkdir(parents=True)
        (self.library.archive / "Vectors/raw/link").symlink_to(outside)
        self.refuse(self.work.create, "leads out", path="Vectors/raw/link", name="New")
        self.refuse(lambda fields: self.work.transfer(fields, copy=False), "leads out", paths=["Vectors/raw/Client/logo.svg"], to="Vectors/raw/link")
        self.refuse(self.work.remove, "no longer exists", paths=["Vectors/raw/link"])
        self.refuse(self.work.remove, "leads out", paths=["Vectors/raw/link/empty"])
        self.assertTrue((outside / "empty").is_dir())

    def test_a_failed_move_leaves_everything_in_place(self):
        with patch.object(self.library, "save", side_effect=OSError("The disk is full.")):
            result = self.move("Vectors/raw/Client/logo.svg", to="Vectors/raw")
        self.assertEqual((result["paths"], result["kept"][0]["reason"]), ([], "The disk is full."))
        self.assertEqual(self.files(), ["Client/Icons/icon.svg", "Client/brief.txt", "Client/logo.svg"])
        self.intact()

    def test_a_file_that_moves_during_a_check_is_not_reported_as_missing(self):
        check = self.library.integrity.check

        def moving(key, pack):
            if "Vectors/raw/Client/logo.svg" in self.library.packs[self.logo]["placements"].values():
                self.move("Vectors/raw/Client/logo.svg", to="Vectors/raw")
            return check(key, pack)
        with patch.object(self.library.integrity, "check", moving):
            self.library.integrity.run([self.logo])
        self.assertEqual(self.library.integrity.report()["problems"], [])
