import unittest

from server.fields import as_url, strings, text, web_address
from server.formats import FORMATS, asset, import_path


class FormatsTest(unittest.TestCase):
    def test_no_extension_belongs_to_two_types(self):
        extensions = " ".join(FORMATS.values()).split()
        self.assertEqual(len(extensions), len(set(extensions)))

    def test_files_are_described_by_their_path(self):
        item = asset("0" * 64, "Pack\\Example-Sans.OTF", 9, "pack.zip")
        self.assertEqual((item["name"], item["ext"], item["group"], item["preview"]), ("Example-Sans.OTF", "otf", "Fonts", "font"))
        self.assertEqual(item["inferred"], ["Sans serif"])
        self.assertEqual(asset("", "thing.xyz", 0, "")["group"], "Other")

    def test_rights_documents_are_recognized(self):
        for name, expected in {"LICENSE": True, "Font_EULA.pdf": True, "read-licence.txt": True, "notes.txt": False, "professional.txt": False}.items():
            self.assertEqual(asset("", name, 1, "")["rights"], expected, name)

    def test_import_paths_cannot_leave_the_archive(self):
        self.assertEqual(import_path("Fonts\\Example\\a.otf"), "Fonts/Example/a.otf")
        for path in ("", "/etc/passwd", "../a", "a/../b", "a//b", "a/./b", "a\\..\\b", "a\nb", "a\x00"):
            with self.assertRaises(ValueError, msg=repr(path)):
                import_path(path)


class FieldsTest(unittest.TestCase):
    def test_only_web_addresses_are_links(self):
        self.assertEqual(as_url("https://example.com/a"), "https://example.com/a")
        for value in ("javascript:alert(1)", "file:///etc/passwd", "example.com", "https://", "http://[", ""):
            self.assertEqual(as_url(value), "", value)
        self.assertEqual(web_address({}, "url", "link"), "")
        with self.assertRaisesRegex(ValueError, "complete link"):
            web_address({"url": "example.com"}, "url", "link")

    def test_values_are_trimmed_and_checked(self):
        self.assertEqual(text({"name": " a "}, "name"), "a")
        self.assertEqual(strings({"tags": [" a", "a ", "", "b"]}, "tags"), ["a", "b"])
        for check, value in ((text, 1), (strings, "a"), (strings, [1])):
            with self.assertRaises(ValueError):
                check({"field": value}, "field")
