import shutil

from server.integrity import Integrity
from support import LibraryCase


class IntegrityTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.key, _ = self.add(b"one", "Client/a.svg")
        self.add(b"two", "b.svg")
        self.path = self.library.archive / "Vectors/raw/Client/a.svg"

    def check(self):
        self.library.integrity.run(list(self.library.packs))
        return [(entry["path"], entry["problem"]) for entry in self.library.integrity.report()["problems"]]

    def damage(self):
        self.path.chmod(0o644)
        self.path.write_bytes(b"bad")

    def test_damage_is_found_and_remembered(self):
        self.assertEqual((self.check(), self.library.integrity.report()["checked"]), ([], 2))
        self.damage()
        self.assertEqual(self.check(), [("Vectors/raw/Client/a.svg", "changed")])
        self.assertEqual(Integrity(self.library).problem(self.key), "changed")
        self.path.unlink()
        self.assertEqual(self.check(), [("Vectors/raw/Client/a.svg", "missing")])
        self.assertEqual(self.library.integrity.due(), [])

    def test_adding_the_file_again_repairs_it(self):
        for path in ("Client/a.svg", "Again/a.svg"):
            self.path = self.library.original(self.key, self.library.packs[self.key])
            self.damage()
            self.check()
            self.add(b"one", path)
            self.assertEqual(self.check(), [])
            with self.library.open(self.key) as stream:
                self.assertEqual(stream.read(), b"one")
            # Nothing is overwritten, whatever it is.
            self.assertEqual(self.path.read_bytes(), b"bad")

    def test_a_disconnected_disk_is_no_damage(self):
        shutil.move(self.library.archive / "Vectors", self.library.archive / "Away")
        self.assertEqual(self.check(), [])
        self.assertFalse(self.library.integrity.running)
