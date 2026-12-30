import io
import unittest
from zipfile import ZipFile

from server.formats import asset
from server.sources import default_name, detect_license, github_repository, read_text, safe_name, safe_part, tidy_folders


def pack(files):
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        for path, content in files.items():
            archive.writestr(path, content)
    archive = ZipFile(data)
    return [asset(f"{'0' * 64}~{index}", info.filename, info.file_size, "pack.zip") for index, info in enumerate(archive.infolist())], archive


class SourcesTest(unittest.TestCase):
    def test_wrapper_folders_are_left_out_for_each_type(self):
        members, _ = pack({"pack/presets/Leica/a.xmp": "", "pack/presets/Kodak/b.xmp": "", "pack/docs/readme.txt": ""})
        self.assertEqual(list(tidy_folders(members).values()), ["Leica", "Kodak", ""])

    def test_names_are_safe_on_every_file_system(self):
        self.assertEqual(safe_part('a/b\\c:d*?"<>|\x00'), "a-b-c-d-------")
        self.assertEqual((safe_part(".."), safe_part(" . "), safe_part("name.")), ("Untitled", "Untitled", "name"))
        self.assertLessEqual(len(safe_part("ü" * 300).encode()), 200)
        self.assertEqual(safe_name("owner/../repo//"), "owner/Untitled/repo")
        self.assertEqual(safe_name("/"), "Untitled")

    def test_a_repository_must_match_the_wrapper_folder(self):
        for wrapper, expected in {"looks-main": "someone/looks", "looks": "someone/looks", "other-main": ""}.items():
            self.assertEqual(github_repository(*pack({f"{wrapper}/README.md": "https://github.com/someone/looks.git"})), expected, wrapper)
        self.assertEqual(github_repository(*pack({"looks-main/README.md": "https://github.com/someone/looks", "b/c.txt": ""})), "")

    def test_licenses_are_suggested_from_documents(self):
        for text, expected in {
            "Creative Commons Attribution-NonCommercial 4.0 International": "CC BY-NC 4.0",
            "Creative Commons Attribution 3.0": "CC BY 3.0",
            "SIL OPEN FONT\nLICENSE Version 1.1": "SIL Open Font License",
            "MIT License": "MIT",
            "Free for personal use": "Personal use only",
        }.items():
            self.assertEqual(detect_license(*pack({"LICENSE.txt": text}))["license"], expected)
        self.assertEqual(detect_license(*pack({"LICENSE.txt": "All rights reserved."})), {})
        self.assertEqual(detect_license(*pack({"notes.txt": "MIT License"})), {})

    def test_a_license_file_goes_before_a_readme(self):
        self.assertEqual(detect_license(*pack({"README.md": "Uses code under the MIT License", "docs/LICENSE": "Apache License"}))["license"], "Apache 2.0")

    def test_locked_files_are_not_read(self):
        members, archive = pack({"LICENSE": "MIT License"})
        self.assertEqual(read_text(archive, members[0]), "MIT License")
        self.assertEqual(read_text(archive, {**members[0], "locked": True}), "")

    def test_download_suffixes_are_removed_from_names(self):
        self.assertEqual([default_name(name) for name in ("looks-main.zip", "Warm.xmp.zip", "Pack 1.2.zip")], ["looks", "Warm", "Pack 1.2"])
