from base64 import b64encode

from server.library import Library
from support import LibraryCase


def look(level=0, small=None, **colors):
    return {"colors": colors, "layout": b64encode(bytes([level]) * 192).decode(), "thumbnail": small and b64encode(small).decode()}


class PicturesTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.pictures = self.library.pictures
        self.keys = [self.add(name.encode(), f"Client/{name}.jpg")[0] for name in ("one", "two", "three")]

    def names(self, **query):
        return [item["name"] for item in self.library.browse({key: [value] for key, value in query.items()})["items"]]

    def test_the_worker_gets_every_picture_once_and_what_is_on_screen_first(self):
        self.add(b"text", "notes.txt")
        packed, _ = self.add_zip("pack.zip", {"a.png": "a", "b.pdf": "b"})
        self.assertIsNone(self.pictures.small(self.keys[2]))
        order = self.pictures.next()
        self.assertEqual((order[0], sorted(order)), (self.keys[2], sorted([*self.keys, packed + "~0"])))
        for asset_id in order:
            self.pictures.store(asset_id, look())
        self.assertEqual(self.pictures.next(), [])
        new, _ = self.add(b"four", "four.jpg")
        self.assertEqual(self.pictures.next(), [new])

    def test_a_picture_that_stops_the_worker_is_skipped(self):
        for _ in range(2):
            self.assertEqual(len(self.pictures.next()), 3)
        self.assertEqual(self.pictures.next(), [])
        self.assertEqual(self.pictures.looks[self.keys[0]], {"failed": True})

    def test_small_previews_are_kept_and_made_again_if_they_are_gone(self):
        self.pictures.store(self.keys[0], look(small=b"webp"))
        self.pictures.save()
        library = Library(self.library.archive, self.library.inbox)
        self.assertEqual(library.pictures.small(self.keys[0]), b"webp")
        for asset_id in self.keys[1:]:
            library.pictures.store(asset_id, look())
        library.pictures.path(self.keys[0]).unlink()
        self.assertIsNone(library.pictures.small(self.keys[0]))
        self.assertEqual(library.pictures.next(), [self.keys[0]])

    def test_pictures_are_found_by_color_with_the_strongest_first(self):
        for asset_id, colors in zip(self.keys, ({"blue": .3}, {"blue": .9, "white": .1}, {"red": .9, "blue": .05})):
            self.pictures.store(asset_id, look(**colors))
        self.assertEqual(self.names(color="blue"), ["two.jpg", "one.jpg"])
        self.assertEqual(self.library.browse({})["colors"], {"red": 1, "blue": 2, "white": 1})
        self.assertEqual(self.library.detail(self.keys[2])["colors"], {"red": .9})

    def test_similar_pictures_are_ordered_by_distance(self):
        for asset_id, level in zip(self.keys, (100, 120, 110)):
            self.pictures.store(asset_id, look(level))
        far, _ = self.add(b"far", "far.jpg")
        self.pictures.store(far, look(250))
        self.assertEqual(self.names(similar=self.keys[0]), ["one.jpg", "three.jpg", "two.jpg"])
        self.assertEqual(self.library.browse({"similar": [self.keys[0]]})["similar"], {"id": self.keys[0], "name": "one.jpg"})
        with self.assertRaises(KeyError):
            self.names(similar="0" * 64)

    def test_invalid_answers_are_refused(self):
        for fields in ({**look(), "layout": "AAAA"}, {**look(), "colors": {"mauve": 1}}, {**look(), "colors": []}):
            with self.assertRaises(ValueError):
                self.pictures.store(self.keys[0], fields)
        self.assertEqual(self.pictures.looks, {})

    def test_deleted_files_leave_nothing_behind(self):
        self.pictures.store(self.keys[0], look(small=b"webp"))
        self.library.trash.move({"items": [self.keys[0]]})
        self.library.trash.empty()
        self.assertFalse(self.pictures.path(self.keys[0]).exists())
        self.pictures.changed = True
        self.pictures.save()
        self.assertNotIn(self.keys[0], self.pictures.looks)
