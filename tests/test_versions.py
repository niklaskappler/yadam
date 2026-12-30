from server.versions import split_name
from support import LibraryCase


class VersionsTest(LibraryCase):
    def names(self, **query):
        return [(item["name"], item.get("versions")) for item in self.library.browse({key: [value] for key, value in query.items()})["items"]]

    def test_names_tell_the_version(self):
        self.assertEqual(split_name("Logo_V02.svg"), ("logo", (2,)))
        self.assertEqual(split_name("logo version 2.1.svg"), ("logo", (2, 1)))
        for name in ("rev2.svg", "v2.svg", "photo_2024.jpg", "canv4.svg"):
            self.assertEqual(split_name(name)[1], (), name)

    def test_versions_appear_once_with_the_newest_first(self):
        keys = {name: self.add(name.encode(), "Client/" + name)[0] for name in ("logo.svg", "logo_v2.svg", "logo_v10.svg", "icon.svg")}
        self.add(b"elsewhere", "Client/Old/logo_v1.svg")
        self.assertEqual(self.names(), [("icon.svg", None), ("logo_v1.svg", None), ("logo_v10.svg", 3)])
        self.assertEqual(self.names(q="logo_v2"), [("logo_v2.svg", 3)])
        self.assertEqual(self.library.overview()["groups"], {"Vectors": 3})
        self.assertEqual([entry["name"] for entry in self.library.detail(keys["logo.svg"])["versions"]], ["logo_v10.svg", "logo_v2.svg", "logo.svg"])
        self.library.trash.move({"items": [keys["logo_v10.svg"]]})
        self.assertIn(("logo_v2.svg", 2), self.names())

    def test_people_can_separate_and_join(self):
        keys = [self.add(name.encode(), "Client/" + name)[0] for name in ("logo_v1.svg", "logo_v2.svg", "final.svg")]
        self.library.versions.split({"items": [keys[0]]})
        self.assertEqual(self.names(), [("final.svg", None), ("logo_v1.svg", None), ("logo_v2.svg", None)])
        self.assertEqual(self.library.versions.join({"items": keys}), {"versions": 3})
        self.assertEqual(self.names(), [("logo_v2.svg", 3)])
        self.library.versions.split({"items": [keys[2]]})
        self.assertEqual(len(self.names()), 3)
        with self.assertRaises(ValueError):
            self.library.versions.join({"items": [keys[0]]})

    def test_equal_names_in_one_folder_are_not_versions(self):
        self.add_zip("pack.zip", {"a/logo.svg": "1", "a/Logo.svg": "2"})
        self.assertEqual(len(self.names()), 2)

    def test_a_group_follows_a_file_into_an_archive(self):
        one, _ = self.add(b"one", "Mine/one.svg")
        two, _ = self.add(b"two", "Mine/two.svg")
        self.library.versions.join({"items": [one, two]})
        pack, _ = self.add_zip("pack.zip", {"one.svg": "one", "two.svg": "two"})
        self.library.duplicates.resolve("folder:Mine")
        self.assertEqual(next(iter(self.library.versions.groups.values())), [pack + "~0", pack + "~1"])
