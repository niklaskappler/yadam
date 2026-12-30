import io
import json
import struct
import unittest
from zipfile import ZipFile
import zlib

from server.fonts import describe_family, family_key, font_identity, font_metadata_tags, font_tags, names
from server.library import Library
from support import LibraryCase, named_font


def as_woff(font):
    """Repack the single table of a test font the way WOFF stores it."""
    tag, checksum, offset, length = struct.unpack(">4sIII", font[12:28])
    data = font[offset:offset + length]
    packed = zlib.compress(data)
    return (b"wOFF" + font[:4] + bytes(4) + struct.pack(">H", 1) + bytes(30)
            + struct.pack(">4sIIII", tag, 64, len(packed), length, checksum) + packed)


class FontsTest(unittest.TestCase):
    def test_names_come_from_the_file_before_its_filename(self):
        family, style, details = font_identity("wrong-Bold.otf", io.BytesIO(named_font("Example", "Light")))
        self.assertEqual((family, style), ("Example", "Light"))
        self.assertEqual(details, {"Designer": "Example Designer", "License": "Example license"})

    def test_compressed_web_fonts_are_read(self):
        font = as_woff(named_font("Example with a long name " * 4, "Light"))
        self.assertEqual(names(io.BytesIO(font))[0][17], "Light")

    def test_filenames_are_split_into_family_and_style(self):
        for path, expected in {
            "Example-Regular.otf": ("Example", "Regular"),
            "ExampleMono-SemiBoldItalic.otf": ("Example Mono", "Semi Bold Italic"),
            "Example-Bold-Trial.otf": ("Example Trial", "Bold"),
            "Example.ttf": ("Example", "Regular"),
            "Example-Variable.ttf": ("Example", "Variable"),
        }.items():
            self.assertEqual(font_identity(path)[:2], expected, path)

    def test_damaged_fonts_fall_back_to_the_filename(self):
        font = named_font("Example", "Light")
        for data in (b"", b"OTTO", b"ttcf\xff", b"wOFF" + bytes(8), b"ttcf" + bytes(8) + b"\xff" * 4, font[:40], font[:-200]):
            self.assertEqual(font_identity("Fallback-Bold.otf", io.BytesIO(data))[:2], ("Fallback", "Bold"), data[:12])
            font_metadata_tags(io.BytesIO(data))

    def test_family_keys_ignore_case_and_punctuation(self):
        self.assertEqual(family_key("ABC Re-pro"), family_key("abc repro"))
        self.assertEqual(family_key("★"), "★")

    def test_tags_are_guessed_from_words(self):
        self.assertEqual(font_tags("ExampleSansMono"), ["Sans serif", "Monospace"])
        self.assertEqual(font_tags("Sans Serif"), ["Sans serif"])
        self.assertEqual(font_tags("Example Slab Condensed"), ["Serif", "Condensed"])
        self.assertEqual(font_tags("Monolith"), [])

    def test_a_family_is_represented_by_a_previewable_regular(self):
        def font(name, style, preview):
            return {"id": name, "name": name, "fontFamily": "Example", "fontStyle": style, "pack": "", "ext": "otf", "preview": preview}
        fonts = [font("a", "Bold", "font"), font("b", "Regular", ""), font("c", "Regular", "font")]
        family = describe_family("example", fonts, fonts)
        self.assertEqual(family["id"], "c")
        self.assertEqual([variant["id"] for variant in family["family"]["variants"]], ["a", "b", "c"])


class FontsInTheLibraryTest(LibraryCase):
    def test_font_panose_tags(self):
        header = b"OTTO" + struct.pack(">H", 1) + bytes(6)
        table = struct.pack(">4sIII", b"OS/2", 0, 28, 42)
        panose = bytes([2, 11, 5, 9]) + bytes(6)
        self.assertEqual(font_metadata_tags(io.BytesIO(header + table + bytes(32) + panose)),
                         ["Monospace", "Sans serif"])

    def test_font_families_group_existing_zip_members_and_keep_all_styles_searchable(self):
        source = io.BytesIO()
        with ZipFile(source, "w") as archive:
            archive.writestr("a.otf", named_font("Example Trial", "Regular"))
            archive.writestr("b.otf", named_font("Example Trial", "Black Italic"))
            archive.writestr("c.ttf", named_font("Example Variable Trial", "Regular", variable=True))
            archive.writestr("d.otf", named_font("Example Mono Trial", "Regular"))
        original = source.getvalue()
        key, _ = self.library.add(io.BytesIO(original), len(original), "Fonts/Example.zip")
        manifest = self.library.directory(key) / "metadata.json"
        pack = json.loads(manifest.read_text())
        for item in pack["members"]:
            del item["fontFamily"], item["fontStyle"], item["fontDetails"]
        manifest.write_text(json.dumps(pack))
        library = Library(self.library.archive, self.library.inbox)
        result = library.browse({"group": ["Fonts"]})
        self.assertEqual(result["matches"], 2)
        by_family = {item["family"]["name"]: item for item in result["items"]}
        self.assertEqual(by_family["Example Trial"]["fontStyle"], "Regular")
        self.assertEqual([variant["fontStyle"] for variant in by_family["Example Trial"]["family"]["variants"]],
                         ["Black Italic", "Regular", "Variable"])
        self.assertEqual(len(by_family["Example Mono Trial"]["family"]["variants"]), 1)
        direct = library.font_family(by_family["Example Trial"]["family"]["key"])
        self.assertEqual(direct["id"], by_family["Example Trial"]["id"])
        self.assertEqual(direct["family"], by_family["Example Trial"]["family"])
        with self.assertRaises(KeyError):
            library.font_family("unknown-family")
        found = library.browse({"q": ["black italic"]})["items"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["fontStyle"], "Black Italic")
        self.assertEqual(len(found[0]["family"]["variants"]), 3)
        self.assertNotIn("fontDetails", found[0])
        self.assertEqual(library.detail(found[0]["id"])["fontDetails"],
                         {"Designer": "Example Designer", "License": "Example license"})
        self.assertEqual(library.browse({"group": ["Fonts"], "source": [key]})["matches"], 2)
