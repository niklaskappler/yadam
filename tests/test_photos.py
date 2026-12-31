import io
import random
import struct

from server.library import Library
from server.photos import describe_photo
from support import LibraryCase


def tiff(order="<", **extra):
    """A TIFF directory with a camera, and a second one with the settings."""
    def directory(at, tags):
        body, data = b"", b""
        after = at + 2 + len(tags) * 12 + 4
        for tag, kind, count, value in sorted(tags):
            if len(value) > 4:
                body += struct.pack(order + "HHII", tag, kind, count, after + len(data))
                data += value
            else:
                body += struct.pack(order + "HHI", tag, kind, count) + value.ljust(4, b"\0")
        return struct.pack(order + "H", len(tags)) + body + bytes(4) + data
    text = lambda value: value.encode() + b"\0"
    ratio = lambda above, below: struct.pack(order + "II", above, below)
    main = [(0x10F, 2, 6, text("Canon")), (0x110, 2, 13, text("Canon EOS R5")), (0x112, 3, 1, struct.pack(order + "H", extra.get("turn", 1))),
            (0x100, 4, 1, struct.pack(order + "I", 6000)), (0x101, 4, 1, struct.pack(order + "I", 4000)), (0x8769, 4, 1, bytes(4))]
    offset = 8 + len(directory(8, main))
    main[-1] = (0x8769, 4, 1, struct.pack(order + "I", offset))
    detail = [(0x829A, 5, 1, ratio(1, 250)), (0x829D, 5, 1, ratio(28, 10)), (0x8827, 3, 1, struct.pack(order + "H", 400)),
              (0x9003, 2, 20, text("2024:05:17 18:30:00")), (0x920A, 5, 1, ratio(35, 1)), (0xA434, 2, 9, text("RF 35mm!"))]
    return (b"II*\0" if order == "<" else b"MM\0*") + struct.pack(order + "I", 8) + directory(8, main) + directory(offset, detail)


def segment(marker, data):
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(data) + 2) + data


XMP = b"<x><dc:subject><rdf:Bag><rdf:li>Forest &amp; Fog</rdf:li><rdf:li>Norway</rdf:li></rdf:Bag></dc:subject></x>"
IPTC = b"Photoshop 3.0\0" + b"8BIM\x04\x04\0\0\0\0\0\x16" + b"\x1c\x02\x19\0\x06Norway" + b"\x1c\x02\x19\0\x04Lake"


def jpeg(**extra):
    return (b"\xff\xd8" + segment(0xE1, b"Exif\0\0" + tiff(**extra)) + segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + XMP)
            + segment(0xED, IPTC) + segment(0xC0, b"\x08" + struct.pack(">HH", 800, 1200) + b"\x03") + b"\xff\xda")


def read(ext, data):
    item = {"ext": ext}
    describe_photo(item, io.BytesIO(data))
    return item["photo"]


class PhotosTest(LibraryCase):
    def test_a_photo_tells_camera_settings_date_and_keywords(self):
        self.assertEqual(read("jpg", jpeg()), {
            "width": 1200, "height": 800, "camera": "Canon EOS R5", "lens": "RF 35mm!", "taken": "2024-05-17T18:30:00",
            "settings": "35 mm, f/2.8, 1/250 s, ISO 400", "keywords": ["Forest & Fog", "Norway", "Lake"]})
        turned = read("jpg", jpeg(turn=6))
        self.assertEqual((turned["width"], turned["height"]), (800, 1200))

    def test_other_formats(self):
        for order in "<>":
            photo = read("tif", tiff(order))
            self.assertEqual((photo["width"], photo["camera"], photo["taken"][:4]), (6000, "Canon EOS R5", "2024"))
        chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + bytes(4)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">II", 30, 20) + bytes(5)) + chunk(b"eXIf", tiff()) + chunk(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0" + XMP)
        self.assertEqual([read("png", png)[field] for field in ("width", "height", "camera", "keywords")], [30, 20, "Canon EOS R5", ["Forest & Fog", "Norway"]])
        webp = b"RIFF\0\0\0\0WEBPVP8X" + struct.pack("<I", 10) + bytes(4) + (99).to_bytes(3, "little") + (49).to_bytes(3, "little")
        self.assertEqual(read("webp", webp), {"width": 100, "height": 50})
        self.assertEqual(read("gif", b"GIF89a\x05\0\x06\0"), {"width": 5, "height": 6})

    def test_damaged_files_are_kept_without_details(self):
        random.seed(1)
        samples = {"jpg": jpeg(), "tif": tiff(), "png": b"\x89PNG\r\n\x1a\n" + bytes(20), "webp": b"RIFF\0\0\0\0WEBPVP8X"}
        for ext, data in samples.items():
            for _ in range(400):
                broken = bytearray(data[:random.randrange(len(data) + 1)])
                for _ in range(min(4, len(broken))):
                    broken[random.randrange(len(broken))] = random.randrange(256)
                read(ext, bytes(broken))
        self.assertEqual(read("jpg", b"text"), {})

    def test_photos_can_be_filtered_and_searched(self):
        photo, _ = self.add(jpeg(), "Trip/a.jpg")
        self.add(b"GIF89a\x05\0\x06\0", "Trip/b.gif")
        packed, _ = self.add_zip("photos.zip", {"c.jpg": jpeg() + b"other"})
        found = self.library.browse({})
        self.assertEqual((found["cameras"], found["years"]), ({"Canon EOS R5": 2}, {"2024": 2}))
        self.assertEqual(found["tags"]["Norway"], 2)
        for query in ({"camera": ["Canon EOS R5"]}, {"year": ["2024"]}, {"q": ["eos rf"]}, {"tag": ["Lake"]}):
            self.assertEqual(self.library.browse(query)["matches"], 2, query)
        self.assertEqual(self.library.browse({"year": ["2023"]})["matches"], 0)
        self.assertEqual(self.library.detail(packed + "~0")["photo"]["camera"], "Canon EOS R5")

    def test_photos_from_earlier_versions_are_read_later(self):
        photo, _ = self.add(jpeg(), "a.jpg")
        packed, _ = self.add_zip("photos.zip", {"c.jpg": jpeg() + b"other"})
        for key in (photo, packed):
            pack = self.library.packs[key]
            for item in (pack["root"], *pack["members"]):
                item.pop("photo", None)
            self.library.save(key, pack)
        library = Library(self.library.archive, self.library.inbox)
        library.prepare()
        self.assertEqual(library.browse({})["cameras"], {"Canon EOS R5": 2})
