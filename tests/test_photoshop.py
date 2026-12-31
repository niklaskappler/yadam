import io
import struct
import zlib

from server.designs import describe_design, read_pages
from support import LibraryCase

RED, GREEN, BLUE, WHITE = b"\xff\0\0", b"\0\xff\0", b"\0\0\xff", b"\xff\xff\xff"
JPEG = b"\xff\xd8\xffsmall"


def pack(layout, *values):
    return struct.pack(">" + layout, *values)


def pixels(data):
    """Width, height and rows of a PNG that Yadam wrote."""
    width, height, _, color = struct.unpack(">IIBB", data[16:26])
    raw = zlib.decompress(data[41:41 + struct.unpack(">I", data[33:37])[0]])
    row = width * {0: 1, 2: 3, 6: 4}[color] + 1
    return width, height, [raw[at + 1:at + row] for at in range(0, len(raw), row)]


def document(mode, planes, width, height, *, depth=8, packed=False, resources=b"", palette=b"", version=1):
    """Planes hold the rows of each channel."""
    head = b"8BPS" + pack("H6xHIIHH", version, len(planes), height, width, depth, mode)
    if packed:
        rows = [bytes([len(row) - 1]) + row for plane in planes for row in plane]
        body = b"".join(pack("I" if version == 2 else "H", len(row)) for row in rows) + b"".join(rows)
    else:
        body = b"".join(row for plane in planes for row in plane)
    return head + pack("I", len(palette)) + palette + pack("I", len(resources)) + resources + pack("Q" if version == 2 else "I", 0) + pack("H", packed) + body


def resource(kind, data):
    return b"8BIM" + pack("H", kind) + b"\0\0" + pack("I", len(data)) + data + bytes(len(data) % 2)


def text(value):
    return pack("I", len(value) + 1) + value.encode("utf-16-be") + b"\0\0"


def tip(width, height, rows, packed=False):
    body = b"".join(pack("H", len(row) + 1) for row in rows) + b"".join(bytes([len(row) - 1]) + row for row in rows) if packed else b"".join(rows)
    return pack("IIIIHB", 5, 7, 5 + height, 7 + width, 8, packed) + body


def descriptor(kind, **entries):
    result = text("") + pack("I", 0) + kind
    items = b"".join(pack("I", 0) + name.encode().ljust(4) + value for name, value in entries.items())
    return result + pack("I", len(entries)) + items


class PhotoshopTest(LibraryCase):
    def draw(self, ext, data):
        item = {"ext": ext}
        describe_design(item, io.BytesIO(data))
        pages = read_pages(ext, io.BytesIO(data))
        self.assertEqual(item.get("pages", int(item["cover"])), len(pages))
        self.assertEqual(item["preview"], "image" if pages else "")
        return [pixels(page) for page in pages]

    def test_documents_in_several_color_modes(self):
        rgb = [[b"\xff\0"], [b"\0\0"], [b"\0\xff"]]
        expected = [(2, 1, [RED + BLUE])]
        self.assertEqual(self.draw("psd", document(3, rgb, 2, 1)), expected)
        self.assertEqual(self.draw("psd", document(3, [*rgb, [b"\xff\xff"]], 2, 1, packed=True)), expected)
        self.assertEqual(self.draw("psb", document(3, rgb, 2, 1, packed=True, version=2)), expected)
        self.assertEqual(self.draw("psd", document(3, [[bytes([value for byte in row for value in (byte, 9)]) for row in plane] for plane in rgb], 2, 1, depth=16)), expected)
        self.assertEqual(self.draw("psd", document(1, [[b"\x10\x20"]], 2, 1)), [(2, 1, [b"\x10\x10\x10\x20\x20\x20"])])
        # Full magenta and yellow without black is red.
        self.assertEqual(self.draw("psd", document(4, [[b"\xff"], [b"\0"], [b"\0"], [b"\xff"]], 1, 1)), [(1, 1, [RED])])
        palette = bytes([0, 255]).ljust(256, b"\0") + bytes(512)
        self.assertEqual(self.draw("psd", document(2, [[b"\1\0"]], 2, 1, palette=palette)), [(2, 1, [RED + b"\0\0\0"])])

    def test_a_document_without_a_picture_shows_its_thumbnail(self):
        blank = resource(1057, pack("IB", 1, 0)) + resource(1036, bytes(28) + JPEG)
        self.assertEqual(read_pages("psd", io.BytesIO(document(3, [[b"\xff"]] * 3, 1, 1, resources=blank))), [JPEG])
        self.assertEqual(self.draw("psd", document(3, [[b"\xff"]] * 3, 1, 1, resources=resource(1057, pack("IB", 1, 0)))), [])

    def test_large_documents_are_reduced(self):
        width, height, rows = self.draw("psd", document(1, [[bytes(5000)] * 3], 5000, 3))[0]
        self.assertEqual((width, height, len(rows[0])), (1667, 1, 1667 * 3))

    def test_brushes_of_every_version(self):
        first, second = tip(2, 1, [b"\0\xff"]), tip(1, 2, [b"\xff", b"\0"], packed=True)
        # Ink is dark on a light ground.
        expected = [(2, 1, [WHITE + b"\0\0\0"]), (1, 2, [b"\0\0\0", WHITE])]
        for version in (1, 2):
            name = text("Ink") if version == 2 else b""
            brushes = [pack("HI", 1, 14) + bytes(14), *(pack("HI", 2, 15 + len(name) + len(brush)) + bytes(6) + name + bytes(9) + brush for brush in (first, second))]
            pages = self.draw("abr", pack("HH", version, 3) + b"".join(brushes))
            self.assertEqual((len(pages), pages[1:]), (3, expected), version)
        for kind, skipped in ((1, 47), (2, 301)):
            samples = b"".join(pack("I", skipped + len(brush)) + bytes(skipped) + brush + bytes(-(skipped + len(brush)) % 4) for brush in (first, second))
            strange = pack("I", skipped + 24) + b"\xff" * (skipped + 24) + bytes(-(skipped + 24) % 4)
            data = pack("HH", 6, kind) + b"8BIMsamp" + pack("I", len(samples) + len(strange)) + samples + strange + b"8BIMdesc" + pack("I", 0)
            self.assertEqual(self.draw("abr", data)[1:], expected, kind)

    def test_patterns(self):
        def pattern(mode, *rows, palette=b""):
            channels = b"".join(pack("II", 1, 23 + len(row)) + pack("I4IHB", 8, 0, 0, 1, len(row), 8, 0) + row for row in rows)
            inner = pack("4II", 0, 0, 1, len(rows[0]), 24) + channels + pack("I", 0) * (26 - len(rows))
            return pack("IIHH", 1, mode, 1, len(rows[0])) + text("Paper") + b"\2id" + palette + pack("II", 3, len(inner)) + inner
        data = b"8BPT" + pack("HI", 1, 2) + pattern(3, b"\xff\0", b"\0\0", b"\0\xff") + pattern(2, b"\1", palette=bytes(3) + GREEN + bytes(766))
        pages = self.draw("pat", data)
        self.assertEqual(pages[1:], [(2, 1, [RED + BLUE]), (1, 1, [GREEN])])
        # The pattern repeats to fill its place in the overview.
        width, _, rows = pages[0]
        self.assertEqual((width, rows[20][16 * 3:20 * 3]), (528, RED + BLUE + RED + BLUE))

    def test_gradients(self):
        def stop(place, red, blue):
            color = descriptor(b"RGBC", **{"Rd": b"doub" + pack("d", red), "Grn": b"doub" + pack("d", 0), "Bl": b"doub" + pack("d", blue)})
            return b"Objc" + descriptor(b"Clrt", Clr=b"Objc" + color, Type=b"enum" + pack("I", 0) + b"Clry" + pack("I", 0) + b"UsrS", Lctn=b"long" + pack("i", place))
        gradient = descriptor(b"Grdn", Nm=b"TEXT" + text("Sky"), Clrs=b"VlLs" + pack("I", 2) + stop(4096, 0, 255) + stop(0, 255, 0))
        data = b"8BGR" + pack("HI", 5, 16) + descriptor(b"null", GrdL=b"VlLs" + pack("I", 1) + b"Objc" + descriptor(b"Grdn", Grad=b"Objc" + gradient))
        [(_, _, rows)] = self.draw("grd", data)
        self.assertEqual((rows[0][:3], rows[0][-3:]), (RED, BLUE))
        self.assertAlmostEqual(rows[0][240 * 3], 127, delta=2)

    def test_swatches(self):
        def color(model, *values):
            data = pack("H", 2) + "a\0".encode("utf-16-be") + model + pack(f"{len(values)}f", *values) + pack("H", 0)
            return pack("HI", 1, len(data)) + data
        ase = b"ASEF" + pack("HHI", 1, 0, 5) + pack("HI", 0xC001, 4) + pack("HH", 1, 0) + color(b"RGB ", 1, 0, 0) + color(b"CMYK", 0, 0, 0, 0) + color(b"Gray", 0) + color(b"LAB ", 1, 0, 0)
        [(_, _, rows)] = self.draw("ase", ase)
        self.assertEqual((rows[0][:3], rows[0][-3:], rows[-1][:3], rows[-1][-3:]), (RED, WHITE, b"\0\0\0", WHITE))
        aco = pack("HH", 1, 2) + pack("5H", 0, 65535, 0, 0, 0) + pack("5H", 2, 65535, 65535, 65535, 65535)
        [(_, _, rows)] = self.draw("aco", aco)
        self.assertEqual((rows[0][:3], rows[0][-3:]), (RED, WHITE))

    def test_blender_files_show_the_picture_they_hold(self):
        picture = struct.pack("<2i", 1, 2) + RED + b"\xff" + BLUE + b"\xff"
        block = lambda name, data: name + struct.pack("<IQII", len(data), 0, 0, 1) + data
        self.assertEqual(self.draw("blend", b"BLENDER-v279" + block(b"REND", bytes(8)) + block(b"TEST", picture) + block(b"DATA", b"")), [(1, 2, [BLUE + b"\xff", RED + b"\xff"])])
        self.assertEqual(self.draw("blend", b"BLENDER-v279" + block(b"DATA", b"")), [])

    def test_damaged_files_are_kept_without_a_preview(self):
        whole = {"psd": document(3, [[b"\xff\0"]] * 3, 2, 1, packed=True, resources=resource(1036, bytes(28) + JPEG)),
                 "abr": pack("HH", 6, 1) + b"8BIMsamp" + pack("II", 80, 76) + bytes(47) + tip(2, 1, [b"\0\xff"]),
                 "pat": b"8BPT" + pack("HI", 1, 1) + bytes(60), "grd": b"8BGR" + pack("HI", 5, 16) + descriptor(b"null", GrdL=b"VlLs" + pack("I", 1)),
                 "ase": b"ASEF" + bytes(3) + b"\1" + pack("I", 9), "blend": b"BLENDER-v279TEST" + bytes(20)}
        for ext, data in whole.items():
            for end in range(len(data)):
                item = {"ext": ext}
                describe_design(item, io.BytesIO(data[:end]))
                read_pages(ext, io.BytesIO(data[:end]))
                self.assertIn(item["preview"], {"", "image"})

    def test_add_ons_in_the_library_have_pages(self):
        brush = tip(2, 1, [b"\0\xff"])
        entry = pack("HI", 2, 15 + len(brush)) + bytes(15) + brush
        packed, _ = self.add_zip("Brushes.zip", {"ink.abr": pack("HH", 1, 2) + entry * 2})
        item = self.library.browse({"group": ["Add-ons"]})["items"][0]
        self.assertEqual((item["preview"], item["pages"]), ("image", 3))
        self.assertEqual(pixels(self.library.cover(packed + "~0", 2))[:2], (2, 1))
        self.assertEqual(self.library.pictures.next(), [packed + "~0"])
