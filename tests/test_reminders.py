from datetime import date, timedelta

from server.library import Library
from server.reminders import restrictions
from support import LibraryCase


class RemindersTest(LibraryCase):
    def test_licenses_that_end_soon_are_listed(self):
        for name, days in (("late", 90), ("soon", 10), ("over", -5)):
            key, _ = self.add(name.encode(), name + ".svg")
            self.library.edit_source(key, {"rights": {"usage": "commercial", "expires": (date.today() + timedelta(days=days)).isoformat()}})
        self.add(b"free", "free.svg")
        self.assertEqual([entry["name"] for entry in self.library.overview()["expiring"]], ["over", "soon"])

    def test_a_collection_tells_what_is_not_free(self):
        keys = [self.add(name.encode(), name + ".svg")[0] for name in ("a", "b", "c")]
        self.library.edit_source(keys[0], {"rights": {"usage": "commercial"}})
        self.library.edit_source(keys[1], {"rights": {"usage": "personal"}})
        collection = self.library.add_collection({"name": "Work", "add": keys})
        self.assertEqual(self.library.browse({"collection": [collection]})["collection"]["restrictions"], {"personal": 1, "none": 1})
        self.assertEqual(restrictions([("commercial", "2020-01-01"), ("commercial", "")]), {"expired": 1})

    def test_favorites_and_saved_searches(self):
        self.assertEqual(self.library.browse({"collection": ["favorites"]})["matches"], 0)
        key, _ = self.add(b"one", "a.svg")
        self.add(b"two", "b.svg")
        self.library.edit_collection("favorites", {"add": [key]})
        search = self.library.searches.add({"name": "Best", "query": "group=Vectors&collection=favorites&page=3&other=1"})
        library = Library(self.library.archive, self.library.inbox)
        overview = library.overview()
        self.assertEqual((overview["favorites"], overview["collections"][0]["name"]), ([key], "Favorites"))
        self.assertEqual(overview["searches"], [{"id": search, "name": "Best", "query": "group=Vectors&collection=favorites"}])
        self.assertEqual(library.browse({"collection": ["favorites"], "group": ["Vectors"]})["matches"], 1)
        for fields in ({"name": "best", "query": "q=a"}, {"name": "Empty", "query": "page=2"}, {"name": "", "query": "q=a"}):
            with self.assertRaises(ValueError):
                library.searches.add(fields)
        library.searches.delete(search)
        self.assertEqual(library.overview()["searches"], [])
        with self.assertRaises(KeyError):
            library.edit_collection("missing", {"add": [key]})
