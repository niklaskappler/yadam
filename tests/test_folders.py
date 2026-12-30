from server.folders import PAGE_SIZE, list_folder
from support import LibraryCase, named_font


class FoldersTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.pack, _ = self.github_pack()
        self.add(b"one", "Client/Logo/a.svg")
        self.add(b"three", "Client/brief.pdf")
        self.add(b"loose", "poster.psd")

    def open(self, path="", **query):
        return list_folder(self.library, {key: [value] for key, value in {"path": path, **query}.items()})

    def names(self, path="", **query):
        found = self.open(path, **query)
        return [entry["name"] for entry in found["folders"]], [item["name"] for item in found["items"]]

    def test_the_top_holds_the_types_in_the_usual_order(self):
        top = self.open()
        self.assertEqual([entry["name"] for entry in top["folders"]], ["Presets", "Vectors", "Design"])
        self.assertEqual((top["area"], top["writable"], top["items"]), ("", False, []))
        self.assertEqual({(entry["movable"], entry["removable"], entry["writable"]) for entry in top["folders"]}, {(False, False, False)})

    def test_folders_are_those_on_disk(self):
        self.assertEqual(self.names("Presets"), (["raw", "unpacked"], []))
        self.assertEqual(self.names("Presets/raw"), ([], ["looks-main.zip"]))
        self.assertTrue(self.open("Presets/raw")["items"][0]["archive"])
        self.assertEqual(self.names("Presets/unpacked/someone/looks"), (["Kodak", "Leica"], []))
        self.assertEqual(self.names("Vectors/raw/Client"), (["Logo"], ["brief.pdf"]))
        (self.library.archive / "Vectors/raw/Empty/Inside").mkdir(parents=True)
        folders = {entry["name"]: entry for entry in self.open("Vectors/raw")["folders"]}
        self.assertEqual({name: (entry["count"], entry["nested"], entry["writable"]) for name, entry in folders.items()},
                         {"Client": (2, True, True), "Empty": (0, True, True)})
        self.assertEqual(self.names("Vectors/raw/Empty/Inside"), ([], []))

    def test_each_area_has_its_own_rules(self):
        def rules(path, kind="folders"):
            return {entry["name"]: (entry["movable"], entry["removable"]) for entry in self.open(path)[kind]}
        self.assertEqual(rules("Presets"), {"raw": (False, False), "unpacked": (False, False)})
        self.assertEqual(rules("Vectors/raw"), {"Client": (True, True)})
        self.assertEqual(rules("Presets/raw", "items"), {"looks-main.zip": (True, True)})
        self.assertEqual(rules("Presets/unpacked"), {"someone": (False, True)})
        self.assertEqual(rules("Presets/unpacked/someone/looks/Kodak", "items"), {"Gold.xmp": (False, True)})

    def test_a_folder_previews_what_is_inside(self):
        for index in range(6):
            self.add(b"%d" % index, f"Photos/{index}.jpg")
        samples = self.open("Images/raw")["folders"][0]["samples"]
        self.assertEqual([item["name"] for item in samples], ["0.jpg", "1.jpg", "2.jpg", "3.jpg"])

    def test_paths_outside_the_library_do_not_exist(self):
        (self.library.archive / "Vectors/raw/link").symlink_to(self.library.archive.parent)
        self.assertEqual(self.names("Vectors/raw")[0], ["Client"])
        for path in ("..", "Vectors/../..", ".yadam", "Vectors/other", "Vectors/raw/missing", "/etc", "Vectors/raw/Cli"):
            with self.subTest(path), self.assertRaises(KeyError):
                self.open(path)

    def test_everything_below_a_folder_can_be_listed_filtered_and_searched(self):
        self.assertEqual(sorted(self.names(deep="1")[1]), ["Gold.xmp", "M9.xmp", "Mono.xmp", "a.svg", "brief.pdf", "looks-main.zip", "poster.psd"])
        self.assertEqual(self.names(deep="1", group="Documents")[1], ["brief.pdf"])
        self.assertEqual(sorted(self.names(q="leica")[1]), ["M9.xmp", "Mono.xmp"])
        self.assertEqual(self.names("Vectors", q="client logo")[1], ["a.svg"])
        self.assertEqual(self.names(q="missing"), ([], []))

    def test_files_can_be_sorted(self):
        self.assertEqual(self.names("Vectors", deep="1", sort="size")[1], ["brief.pdf", "a.svg"])
        self.assertEqual(self.names("Vectors", deep="1", sort="type")[1], ["brief.pdf", "a.svg"])
        self.assertEqual(self.names(deep="1", sort="added")[1][0], "poster.psd")
        self.assertEqual(self.names(deep="1", sort="unknown"), self.names(deep="1"))

    def test_long_folders_come_in_pages(self):
        for index in range(PAGE_SIZE + 1):
            self.add(b"%d" % index, f"Many/{index}.txt")
        first, second = (self.open("Documents/raw/Many", page=page) for page in ("1", "2"))
        self.assertEqual((first["pages"], len(first["items"]), len(second["items"]), first["files"]), (2, PAGE_SIZE, 1, PAGE_SIZE + 1))
        self.assertEqual(first["items"][10]["name"], "10.txt")
        self.assertEqual(self.open("Documents/raw/Many", only="folders")["items"], [])

    def test_folders_that_only_hold_trash_are_hidden(self):
        key, _ = self.add(b"gone", "Old/gone.svg")
        self.library.trash.move({"items": [key]})
        self.assertEqual(self.names("Vectors/raw")[0], ["Client"])
        with self.assertRaises(KeyError):
            self.open("Vectors/raw/Old")
        self.library.trash.restore({"items": [key]})
        self.assertEqual(self.names("Vectors/raw")[0], ["Client", "Old"])

    def test_fonts_unpacked_from_two_archives_are_listed_once(self):
        for name in ("One", "Two"):
            self.add_zip(name + ".zip", {"Bold.otf": named_font("Example", "Bold"), name + ".txt": name})
        self.assertEqual(self.names("Fonts/unpacked/Example")[1], ["Bold.otf"])
