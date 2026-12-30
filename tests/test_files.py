import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server.files import free_path, write_json


class FilesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_a_failed_write_keeps_the_previous_file(self):
        target = self.folder / "new" / "data.json"
        write_json(target, {"name": "Größe"})
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"name": "Größe"})
        with self.assertRaises(TypeError):
            write_json(target, {"name": object()})
        with patch.object(Path, "replace", side_effect=OSError), self.assertRaises(OSError):
            write_json(target, {"name": "other"})
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"name": "Größe"})
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_a_different_file_is_never_overwritten(self):
        staged, desired = self.folder / "staged", self.folder / "a.xmp"
        staged.write_bytes(b"new")
        self.assertEqual(free_path(staged, desired, "0123456789"), desired)
        desired.write_bytes(b"new")
        self.assertEqual(free_path(staged, desired, "0123456789"), desired)
        desired.write_bytes(b"old")
        marked = free_path(staged, desired, "0123456789")
        self.assertEqual(marked.name, "a (01234567).xmp")
        marked.write_bytes(b"older")
        self.assertEqual(free_path(staged, desired, "0123456789").name, "a (01234567-2).xmp")
