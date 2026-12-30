from server.folders import PAGE_SIZE, below, list_folder
from tests.support import LibraryCase


class FoldersTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.pack, _ = self.github_pack()
        self.add(b"one", "Client/Logo/a.svg")
        self.add(b"three", "Client/brief.pdf")
        self.add(b"loose", "poster.psd")

    def open(self, **query):
        return list_folder(self.library, {key: [value] for key, value in query.items()})

    def names(self, **query):
        found = self.open(**query)
        return [entry["name"] for entry in found["folders"]], [item["name"] for item in found["items"]]

    def test_the_top_shows_sources_as_folders_and_loose_files(self):
        self.assertEqual(self.names(), (["Client", "someone/looks"], ["poster.psd"]))
        top = self.open()
        self.assertEqual((top["files"], top["source"], [entry["count"] for entry in top["folders"]]), (8, None, [2, 5]))
        self.assertEqual(self.library.overview()["files"], 8)

    def test_folders_keep_the_structure_of_the_original(self):
        self.assertEqual(self.names(source=self.pack), (["looks-main"], []))
        self.assertEqual(self.names(source=self.pack, path="looks-main"), (["presets"], ["LICENSE", "README.md"]))
        self.assertEqual(self.names(source=self.pack, path="looks-main/presets/Leica"), (["Color"], ["Mono.xmp"]))
        self.assertEqual(self.open(source=self.pack, path="looks-main/presets")["folders"][0],
                         {"source": self.pack, "path": "looks-main/presets/Kodak", "name": "Kodak", "count": 1, "size": 7})
        self.assertEqual(self.names(source="folder:Client"), (["Logo"], ["brief.pdf"]))
        self.assertEqual(self.names(source="folder:Client", path="Logo"), ([], ["a.svg"]))

    def test_everything_below_a_folder_can_be_listed_at_once(self):
        folders, files = self.names(deep="1")
        self.assertEqual((folders, len(files)), ([], 8))
        self.assertEqual(self.names(source=self.pack, path="looks-main/presets/Leica", deep="1"), ([], ["Mono.xmp", "M9.xmp"]))

    def test_types_and_search_narrow_folders_and_files(self):
        self.assertEqual(self.names(group="Presets"), (["someone/looks"], []))
        self.assertEqual(self.open(group="Presets")["groups"], self.open()["groups"])
        self.assertEqual(self.names(q="leica"), ([], ["Mono.xmp", "M9.xmp"]))
        self.assertEqual(self.names(q="client logo"), ([], ["a.svg"]))
        self.assertEqual(self.names(q="missing"), ([], []))

    def test_files_can_be_sorted(self):
        self.assertEqual(self.names(source="folder:Client", deep="1", sort="size")[1], ["brief.pdf", "a.svg"])
        self.assertEqual(self.names(source="folder:Client", deep="1", sort="type")[1], ["brief.pdf", "a.svg"])
        self.assertEqual(self.names(deep="1", sort="added")[1][0], "poster.psd")
        self.assertEqual(self.names(deep="1", sort="unknown"), self.names(deep="1"))

    def test_similar_folder_names_are_kept_apart(self):
        self.assertEqual([below(folder, "Logo") for folder in ("Logo", "Logo/a", "Logos", "Other")], ["", "a", None, None])
        self.assertEqual(self.names(source="folder:Client", path="Log"), ([], []))
        with self.assertRaises(KeyError):
            self.open(source="missing")

    def test_long_folders_come_in_pages(self):
        for index in range(PAGE_SIZE + 1):
            self.add(b"%d" % index, f"Many/{index}.txt")
        first, second = (self.open(source="folder:Many", page=page) for page in ("1", "2"))
        self.assertEqual((first["pages"], len(first["items"]), len(second["items"]), first["files"]), (2, PAGE_SIZE, 1, PAGE_SIZE + 1))
        self.assertEqual(first["items"][10]["name"], "10.txt")
