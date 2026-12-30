"""Helpers shared by the tests."""

import io
from pathlib import Path
import struct
import tempfile
import time
import unittest
from zipfile import ZipFile

from server.library import Library


def named_font(family, style, *, variable=False):
    strings = bytearray()
    records = bytearray()
    fields = ((1, family + " " + style), (2, "Regular"), (16, family), (17, style),
              (9, "Example Designer"), (13, "Example license"))
    for key, label in fields:
        text = label.encode("utf-16-be")
        records.extend(struct.pack(">HHHHHH", 3, 1, 1033, key, len(text), len(strings)))
        strings.extend(text)
    names = struct.pack(">HHH", 0, len(fields), 6 + len(records)) + records + strings
    table_count = 2 if variable else 1
    offset = 12 + table_count * 16
    header = b"OTTO" + struct.pack(">H", table_count) + bytes(6)
    tables = struct.pack(">4sIII", b"name", 0, offset, len(names))
    if variable:
        tables += struct.pack(">4sIII", b"fvar", 0, offset + len(names), 0)
    return header + tables + names


class LibraryCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.library = Library(base / "archive", base / "input")

    def scan_inbox(self):
        self.library.scan()
        deadline = time.monotonic() + 5
        while self.library.scan_state["running"] and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertFalse(self.library.scan_state["running"], "The inbox scan timed out.")

    def add_zip(self, name, files):
        source = io.BytesIO()
        with ZipFile(source, "w") as archive:
            for path, content in files.items():
                archive.writestr(path, content)
        data = source.getvalue()
        return self.library.add(io.BytesIO(data), len(data), name)[0], data

    def github_pack(self):
        return self.add_zip("looks-main.zip", {
            "looks-main/README.md": "Get it at https://github.com/someone/looks and https://github.com/other/tool",
            "looks-main/LICENSE": "Creative Commons Attribution 4.0 International",
            "looks-main/presets/Leica/Color/M9.xmp": "<xmp/>",
            "looks-main/presets/Leica/Mono.xmp": "<mono/>",
            "looks-main/presets/Kodak/Gold.xmp": "<gold/>",
        })

    def add(self, content, path, **options):
        return self.library.add(io.BytesIO(content), len(content), path, **options)
