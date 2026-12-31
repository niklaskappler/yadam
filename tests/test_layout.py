from server.layout import kind_of, raw_place
from server.library import Library
from support import LibraryCase, named_font


class LayoutTest(LibraryCase):
    def files(self):
        return sorted(path.relative_to(self.library.archive).as_posix() for path in self.library.archive.glob("[A-Z]*/**/*") if path.is_file())

    def test_a_font_archive_is_stored_and_unpacked_under_fonts(self):
        self.add_zip("Example.zip", {"Example/Bold.otf": named_font("Example", "Bold"), "Example/License.txt": "Free", "Example/a.png": "1", "Example/b.png": "2"})
        self.assertEqual(self.files(), ["Fonts/raw/Example.zip", "Fonts/unpacked/Example/Bold.otf", "Images/unpacked/Example/a.png", "Images/unpacked/Example/b.png"])

    def test_loose_files_go_by_type_and_documents_stay_with_them(self):
        for path in ("Fonts/Bold.otf", "Client/logo.svg", "Client/License.txt", "notes.txt"):
            self.add(path.encode(), path)
        self.assertEqual(self.files(), ["Documents/raw/notes.txt", "Fonts/raw/Bold.otf", "Vectors/raw/Client/License.txt", "Vectors/raw/Client/logo.svg"])

    def test_an_archive_goes_by_what_it_mostly_contains(self):
        def kind(**groups):
            return kind_of({"root": {"group": "Archives"}, "members": [{"group": group, "name": "a"} for group, count in groups.items() for _ in range(count)]})
        self.assertEqual(kind(Presets=83, Images=178, Documents=10), "Presets")
        self.assertEqual(kind(Fonts=2, Images=500), "Images")
        self.assertEqual((kind(Documents=3), kind(), kind(Unknown=1)), ("Documents", "Archives", "Other"))
        self.assertEqual(raw_place("Fonts", "fonts/a/b.otf").as_posix(), "Fonts/raw/a/b.otf")
        self.assertEqual(raw_place("Fonts", "Fonts").as_posix(), "Fonts/raw/Fonts")

    def to_old_folders(self):
        """The library as an earlier version would have left it."""
        for key, pack in list(self.library.packs.items()):
            moved = {}
            for field, old in (("placements", "Files"), ("extracted", "Assets")):
                moved[field] = {}
                for name, place in pack.get(field, {}).items():
                    kind, _, rest = place.split("/", 2)
                    path = self.library.archive / old / (rest if old == "Files" else f"{kind}/{rest}")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    (self.library.archive / place).replace(path)
                    moved[field][name] = path.relative_to(self.library.archive).as_posix()
            self.library.save(key, {**pack, **moved})
        self.library = Library(self.library.archive, self.library.inbox)

    def test_old_folders_keep_working_and_can_be_sorted(self):
        pack, data = self.github_pack()
        loose, _ = self.add(b"one", "Client/a.svg")
        before = self.files()
        self.to_old_folders()
        self.assertIn("Files/looks-main.zip", self.files())
        self.assertEqual(self.library.layout.report()["left"], 2)
        with self.library.open(pack + "~2") as stream:
            self.assertEqual(stream.read(), b"<xmp/>")
        self.library.layout.sort()
        self.assertEqual(self.files(), before)
        self.assertEqual({field: self.library.layout.report()[field] for field in ("running", "done", "left", "kept")}, {"running": False, "done": 2, "left": 0, "kept": []})
        self.assertFalse((self.library.archive / "Files").exists() or (self.library.archive / "Assets").exists())
        library = Library(self.library.archive, self.library.inbox)
        library.integrity.run(list(library.packs))
        self.assertEqual(library.integrity.report()["problems"], [])

    def test_sorting_never_overwrites_and_keeps_what_it_cannot_find(self):
        first, _ = self.add(b"first", "Client/a.svg")
        gone, _ = self.add(b"gone", "Client/gone.svg")
        self.to_old_folders()
        (self.library.archive / "Files/Client/gone.svg").unlink()
        (self.library.archive / "Files/Client/mine.txt").write_text("not from Yadam")
        self.add(b"second", "Client/a.svg")
        self.library.layout.sort()
        contents = sorted(path.read_bytes() for path in (self.library.archive / "Vectors/raw/Client").iterdir())
        self.assertEqual(contents, [b"first", b"second"])
        report = self.library.layout.report()
        self.assertEqual((report["left"], len(report["kept"])), (1, 1))
        self.assertEqual((self.library.archive / "Files/Client/mine.txt").read_text(), "not from Yadam")

    def test_a_link_does_not_lead_out_of_the_library(self):
        outside = self.library.archive.parent / "outside"
        outside.mkdir()
        (self.library.archive / "Vectors").symlink_to(outside)
        with self.assertRaises(ValueError):
            self.add(b"one", "a.svg")
        self.assertEqual(list(outside.iterdir()), [])
