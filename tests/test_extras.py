from support import LibraryCase

SVG = {f"{number}.svg": f"<svg>{number}</svg>" for number in range(3)}


class ExtrasTest(LibraryCase):
    def names(self, **query):
        return [item["name"] for item in self.library.browse({name: [value] for name, value in query.items()})["items"]]

    def setUp(self):
        super().setUp()
        self.add(b"mine", "mine.jpg")
        self.add(b"folder", "Stock/sea.jpg")
        self.fonts, _ = self.add_zip("Font.zip", {"Example.otf": "font", "sample.jpg": "sample", "alphabet.svg": "<svg/>", "intro.mp4": "clip"})

    def test_pictures_that_came_with_fonts_are_hidden_at_first(self):
        found = self.library.browse({"group": ["Images"]})
        self.assertEqual(([item["name"] for item in found["items"]], found["extras"]), (["mine.jpg", "sea.jpg"], 1))
        self.assertEqual(self.names(group="Images", extras="1"), ["mine.jpg", "sample.jpg", "sea.jpg"])
        self.assertEqual(self.library.browse({"area": ["Media"]})["extras"], 2)
        overview = self.library.overview()
        self.assertEqual((overview["groups"], overview["extras"]), ({"Images": 2, "Fonts": 1}, {"Images": 1, "Vectors": 1, "Video": 1}))
        # The font itself is no extra, and its source still counts all that is inside.
        self.assertEqual(self.names(group="Fonts"), ["Example.otf"])
        self.assertEqual(overview["sources"][0]["groups"], {"Fonts": 1, "Images": 1, "Vectors": 1, "Video": 1})

    def test_they_are_shown_to_whoever_asks_for_something_in_particular(self):
        self.assertIn("sample.jpg", self.names(source=self.fonts))
        self.assertEqual(self.names(source=self.fonts, group="Images"), ["sample.jpg"])
        self.assertEqual(self.names(group="Images", q="sample"), ["sample.jpg"])
        self.assertIn("sample.jpg", self.names())

    def test_a_star_or_a_collection_makes_a_picture_count(self):
        sample = next(item["id"] for item in self.library.packs[self.fonts]["members"] if item["name"] == "sample.jpg")
        self.library.edit_collection("favorites", {"add": [sample]})
        self.assertIn("sample.jpg", self.names(group="Images"))
        self.assertEqual(self.library.overview()["groups"]["Images"], 3)

    def test_packs_about_pictures_count(self):
        self.add_zip("Icons.zip", {**SVG, "a.png": "a", "b.png": "b", "c.png": "c", "d.png": "d", "source.psd": "source"} | {f"e{number}.png": str(number) for number in range(8)})
        self.assertEqual(len(self.names(group="Vectors")), 3)
        self.assertEqual(len(self.names(group="Images")), 14)

    def test_textures_of_a_model_are_extras(self):
        self.add_zip("Chair.zip", {"chair.obj": "chair", **{f"wood{number}.jpg": str(number) for number in range(6)}})
        self.assertEqual(self.names(group="Images"), ["mine.jpg", "sea.jpg"])
