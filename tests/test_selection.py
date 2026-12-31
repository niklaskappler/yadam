from server.selection import change, describe
from support import LibraryCase, named_font


class SelectionTest(LibraryCase):
    def test_tags_reach_everything_in_a_selection(self):
        pack, _ = self.github_pack()
        loose, _ = self.add(b"one", "a.svg")
        self.library.edit(loose, {"tags": ["Old"]})
        result = change(self.library, {"items": ["set:" + pack, loose], "addTags": ["Film"], "removeTags": ["Old"]})
        self.assertEqual((result["files"], result["tags"]), (4, {"Film": 4}))
        self.assertEqual(self.library.browse({"tag": ["Film"]})["found"], 4)
        change(self.library, {"items": [loose], "removeTags": ["Film"]})
        self.assertEqual(self.library.packs[loose]["tags"], [])

    def test_a_font_family_stands_for_its_styles(self):
        for style in ("Bold", "Light"):
            self.add(named_font("Example", style), f"Fonts/{style}.otf")
        self.assertEqual(describe(self.library, {"items": ["family:example"]})["files"], 2)

    def test_rights_change_whole_sources_and_keep_what_is_left_empty(self):
        pack, _ = self.github_pack()
        loose, _ = self.add(b"one", "a.svg")
        self.library.edit_source(pack, {"rights": {"usage": "personal", "holder": "Someone"}})
        result = change(self.library, {"items": [pack + "~2", loose], "rights": {"usage": "commercial", "license": "", "expires": "2030-01-31"}})
        self.assertEqual([source["name"] for source in result["sources"]], ["a", "someone/looks"])
        rights = self.library.packs[pack]["rights"]
        self.assertEqual((rights["usage"], rights["holder"], rights["expires"]), ("commercial", "Someone", "2030-01-31"))
        self.assertEqual(self.library.packs[loose]["rights"]["usage"], "commercial")

    def test_wrong_input_changes_nothing(self):
        loose, _ = self.add(b"one", "a.svg")
        for fields in ({"rights": {"usage": "maybe"}, "addTags": ["New"]}, {"rights": "all"}, {"rights": {"expires": "soon"}, "addTags": ["New"]}, {"addTags": "New"}):
            with self.assertRaises(ValueError):
                change(self.library, {"items": [loose], **fields})
        with self.assertRaises(KeyError):
            change(self.library, {"items": ["missing"], "addTags": ["New"]})
        self.assertEqual(self.library.packs[loose]["tags"], [])
