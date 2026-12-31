import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unicodedata
import unittest
from unittest.mock import patch
from zipfile import BadZipFile

from server.archives import convert, sha256_file
from support import LibraryCase


class ArchivesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_checksum_matches_the_known_value(self):
        self.assertEqual(sha256_file(io.BytesIO(b"abc")), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_a_missing_tool_is_explained(self):
        with patch("server.archives.shutil.which", return_value=None), self.assertRaisesRegex(BadZipFile, "bsdtar"):
            convert(self.folder / "a.rar", self.folder / "contents.zip")

    @unittest.skipUnless(shutil.which("bsdtar"), "bsdtar is not installed")
    def test_a_damaged_archive_leaves_nothing_behind(self):
        damaged = self.folder / "a.rar"
        damaged.write_bytes(b"not a RAR")
        with self.assertRaises(BadZipFile):
            convert(damaged, self.folder / "out" / "contents.zip")
        self.assertEqual(list((self.folder / "out").iterdir()), [])

    def test_an_archive_that_takes_too_long_is_given_up(self):
        with (patch("server.archives.shutil.which", return_value="bsdtar"),
              patch("server.archives.subprocess.run", side_effect=subprocess.TimeoutExpired("bsdtar", 1)),
              self.assertRaisesRegex(BadZipFile, "too long")):
            convert(self.folder / "a.rar", self.folder / "contents.zip")


class ArchivesInTheLibraryTest(LibraryCase):
    @unittest.skipUnless(shutil.which("bsdtar"), "bsdtar is not installed")
    def test_other_archive_formats_work_like_a_zip(self):
        folder = self.library.inbox / "source"
        (folder / "Pack/Größe").mkdir(parents=True)
        (folder / "Pack/Größe/a.xmp").write_text("<a/>")
        (folder / "Pack/b.xmp").write_text("<b/>")
        packed = Path(self.temp.name) / "pack.7z"
        subprocess.run(["bsdtar", "--format", "7zip", "-cf", packed, "-C", folder, "Pack"], check=True)
        data = packed.read_bytes()
        key, _ = self.library.add(io.BytesIO(data), len(data), "pack.7z")
        view = self.library.browse({"source": [key]})
        self.assertEqual({(item["name"], unicodedata.normalize("NFC", item["folder"])) for item in view["items"]},
                         {("a.xmp", "Größe"), ("b.xmp", "")})
        self.assertEqual((self.library.archive / "Presets/raw/pack.7z").read_bytes(), data)
        self.assertTrue((self.library.archive / "Presets/unpacked/pack/b.xmp").is_file())
        (self.library.directory(key) / "contents.zip").unlink()
        with self.library.open(view["items"][0]["id"]) as stream:
            self.assertIn(stream.read(), {b"<a/>", b"<b/>"})
        self.assertFalse(self.library.add(io.BytesIO(b"<a/>"), 4, "Loose/copy.xmp")[1])
        broken, _ = self.library.add(io.BytesIO(b"not a RAR"), 9, "broken.rar")
        self.assertIn("could not be read", self.library.source(broken)["warning"])

    def test_invalid_archive_is_preserved(self):
        data = b"not a ZIP"
        key, added = self.library.add(io.BytesIO(data), len(data), "broken.zip")
        self.assertTrue(added)
        self.assertTrue(self.library.detail(key)["source"]["warning"])
        with self.library.open(key) as stream:
            self.assertEqual(stream.read(), data)
