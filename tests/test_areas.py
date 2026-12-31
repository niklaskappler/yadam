from support import LibraryCase


class AreasTest(LibraryCase):
    def setUp(self):
        super().setUp()
        for name in ("a.svg", "Ink.abr", "intro.aep", "film.cube", "soft.xmp", "poster.psd", "clip.mp4", "notes.txt"):
            self.add(name.encode(), name)

    def names(self, **query):
        return [item["name"] for item in self.library.browse({name: [value] for name, value in query.items()})["items"]]

    def test_an_area_shows_all_of_its_types(self):
        self.assertEqual(self.names(area="Graphics"), ["a.svg", "Ink.abr"])
        self.assertEqual(self.names(area="Templates"), ["poster.psd", "intro.aep"])
        self.assertEqual(self.names(area="Media"), ["clip.mp4"])
        self.assertEqual(self.names(area="Graphics", group="Vectors"), ["a.svg"])
        self.assertEqual(self.names(area="Graphics", q="ink"), ["Ink.abr"])
        self.assertEqual(len(self.names(area="Unknown")), 8)

    def test_files_are_told_apart_by_app(self):
        self.assertEqual(self.names(group="Presets", app="LUTs"), ["film.cube"])
        self.assertEqual(self.names(group="Presets", app="Presets"), ["soft.xmp"])
        self.assertEqual(self.names(group="Files"), ["notes.txt"])
        self.assertEqual(self.library.overview()["apps"], {"Brushes": 1, "After Effects": 1, "LUTs": 1, "Presets": 1, "Photoshop": 1})

    def test_the_newest_sources_with_something_to_show_come_first(self):
        packed, _ = self.add_zip("Icons.zip", {"b.svg": "<svg/>", "c.svg": "<svg>c</svg>"})
        self.add_zip("Texts.zip", {"d.txt": "d", "e.txt": "e"})
        recent = self.library.overview()["recent"]
        self.assertEqual([(entry["name"], entry["item"]["name"]) for entry in recent], [("Icons", "b.svg"), ("clip", "clip.mp4"), ("a", "a.svg")])
        self.assertEqual(recent[0]["id"], packed)
