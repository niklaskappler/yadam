"""Read what cameras and photo apps note inside an image: size, camera, settings, date and keywords. The position is left out on purpose."""

from contextlib import suppress
from datetime import datetime
from html import unescape
import re
import struct
from zipfile import BadZipFile

JPEG = {"jpg", "jpeg"}
# Most raw formats are TIFF files with a different name.
TIFF = {"tif", "tiff", "dng", "cr2", "nef", "arw"}
READ = {*JPEG, *TIFF, "png", "webp", "gif"}
MAX_BLOCK = 16 * 1024 * 1024
MAX_ENTRIES = 1000
MAX_KEYWORDS = 100
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8, 13: 4}
SUBJECT = re.compile(r"<dc:subject>(.*?)</dc:subject>", re.S)
ENTRY = re.compile(r"<rdf:li[^>]*>([^<]+)</rdf:li>")
UNREADABLE = (OSError, BadZipFile, RuntimeError, NotImplementedError, ValueError, IndexError, OverflowError, struct.error)


def undescribed_photo(item):
    """Whether nobody has looked for details in this image yet."""
    return item["ext"] in READ and "photo" not in item


def plain(value, limit=200):
    return " ".join("".join(char if char.isprintable() else " " for char in value).split())[:limit]


class Tiff:
    """The tags of a TIFF file. EXIF blocks in other formats are small TIFF files too."""

    def __init__(self, stream):
        self.stream = stream
        head = stream.read(8)
        self.order = {b"II*\0": "<", b"MM\0*": ">"}[head[:4]] if head[:4] in {b"II*\0", b"MM\0*"} else ""
        self.first = struct.unpack(self.order + "I", head[4:])[0] if self.order else 0

    def read(self, offset, length):
        self.stream.seek(offset)
        data = self.stream.read(length)
        if len(data) < length:
            raise ValueError("The image ends too early.")
        return data

    def tags(self, offset, wanted):
        """The wanted tags of one directory."""
        found = {}
        if not offset:
            return found
        count = min(MAX_ENTRIES, struct.unpack(self.order + "H", self.read(offset, 2))[0])
        entries = self.read(offset + 2, count * 12)
        for index in range(count):
            tag, kind, length, _ = struct.unpack(self.order + "HHII", entries[index * 12:index * 12 + 12])
            size = SIZES.get(kind, 0) * length
            if tag in wanted and 0 < size <= MAX_BLOCK:
                inline = entries[index * 12 + 8:index * 12 + 12]
                with suppress(ValueError, OSError, struct.error):
                    data = inline[:size] if size <= 4 else self.read(struct.unpack(self.order + "I", inline)[0], size)
                    found[tag] = self.value(kind, data)
        return found

    def value(self, kind, data):
        if kind == 2:
            return plain(data.split(b"\0")[0].decode("utf-8", errors="replace"))
        if kind in {5, 10}:
            above, below = struct.unpack(self.order + ("II" if kind == 5 else "ii"), data[:8])
            return above / below if below else 0
        if kind in {3, 4, 9, 13}:
            return struct.unpack(self.order + {3: "H", 4: "I", 9: "i", 13: "I"}[kind], data[:SIZES[kind]])[0]
        return data


def date_of(value):
    """Cameras write local time without a zone, so it is kept that way."""
    with suppress(ValueError, TypeError):
        return datetime.strptime(value[:19], "%Y:%m:%d %H:%M:%S").isoformat()
    return ""


def read_exif(stream):
    tiff = Tiff(stream)
    if not tiff.order:
        return {}
    main = tiff.tags(tiff.first, {0x100, 0x101, 0x10F, 0x110, 0x112, 0x132, 0x2BC, 0x83BB, 0x8769})
    detail = {}
    if isinstance(main.get(0x8769), int):
        detail = tiff.tags(main[0x8769], {0x829A, 0x829D, 0x8827, 0x9003, 0x920A, 0xA002, 0xA003, 0xA434})
    maker, model = (value if isinstance(value, str) else "" for value in (main.get(0x10F), main.get(0x110)))
    # "Canon Canon EOS R5" says nothing more than "Canon EOS R5".
    brand = maker.split(" ")[0]
    camera = model if model.casefold().startswith(brand.casefold()) else f"{brand.title() if brand.isupper() else brand} {model}".strip()
    # A damaged file can hold any kind of value under a tag.
    exposure, aperture, focal, speed = (value if isinstance(value, int | float) and value > 0 else 0
                                        for value in map(detail.get, (0x829A, 0x829D, 0x920A, 0x8827)))
    lens = detail.get(0xA434, "")
    settings = [f"{focal:g} mm" if focal else "", f"f/{aperture:.2g}" if aperture else "",
                (f"1/{round(1 / exposure)} s" if exposure < .5 else f"{exposure:.3g} s") if exposure else "",
                f"ISO {speed:g}" if speed else ""]
    return {"camera": camera, "lens": lens if isinstance(lens, str) else "", "taken": date_of(detail.get(0x9003)) or date_of(main.get(0x132)),
            "settings": ", ".join(filter(None, settings)), "turned": main.get(0x112) in {5, 6, 7, 8},
            "width": detail.get(0xA002) or main.get(0x100), "height": detail.get(0xA003) or main.get(0x101),
            "keywords": [*read_xmp(main.get(0x2BC)), *read_iptc(main.get(0x83BB))]}


def read_xmp(data):
    match = SUBJECT.search(data.decode("utf-8", errors="ignore")) if isinstance(data, bytes) else None
    return [plain(unescape(word)) for word in ENTRY.findall(match[1])] if match else []


def read_iptc(data):
    """The older place for keywords: record 2, dataset 25."""
    words = []
    at = data.find(b"\x1c\x02") if isinstance(data, bytes) else -1
    while at >= 0 and at + 5 <= len(data) and data[at] == 0x1C:
        length = int.from_bytes(data[at + 3:at + 5], "big")
        if data[at + 1:at + 3] == b"\x02\x19":
            words.append(plain(data[at + 5:at + 5 + length].decode("utf-8", errors="replace")))
        at += 5 + length
    return words


class Block:
    """A part of a file in memory, with the methods of a stream that Tiff needs."""

    def __init__(self, data):
        self.data, self.at = data, 0

    def seek(self, offset):
        self.at = offset

    def read(self, length):
        data = self.data[self.at:self.at + length]
        self.at += len(data)
        return data


def read_jpeg(stream):
    found, keywords, size = {}, [], {}
    if stream.read(2) != b"\xff\xd8":
        return {}
    while True:
        marker = stream.read(2)
        if len(marker) < 2 or marker[0] != 0xFF or marker[1] in {0xD9, 0xDA}:
            break
        length = int.from_bytes(stream.read(2), "big") - 2
        data = stream.read(max(0, length))
        if marker[1] == 0xE1 and data.startswith(b"Exif\0\0"):
            with suppress(*UNREADABLE):
                found = read_exif(Block(data[6:]))
        elif marker[1] == 0xE1 and data.startswith(b"http://ns.adobe.com/xap/1.0/\0"):
            keywords += read_xmp(data[29:])
        elif marker[1] == 0xED and data.startswith(b"Photoshop 3.0\0"):
            keywords += read_iptc(data)
        elif 0xC0 <= marker[1] <= 0xCF and marker[1] not in {0xC4, 0xC8, 0xCC} and len(data) >= 5:
            size = {"height": int.from_bytes(data[1:3], "big"), "width": int.from_bytes(data[3:5], "big")}
            # The pictures start here, so nothing of interest follows.
            break
    return {**found, **size, "keywords": [*keywords, *found.get("keywords", [])]}


def read_png(stream):
    found = {}
    if stream.read(8) != b"\x89PNG\r\n\x1a\n":
        return {}
    while len(head := stream.read(8)) == 8:
        length, kind = int.from_bytes(head[:4], "big"), head[4:]
        # Everything of interest is usually before the picture. Reading past a large one is not worth it.
        if kind in {b"IDAT", b"IEND"} or length > MAX_BLOCK:
            break
        data = stream.read(length)
        stream.read(4)
        if kind == b"IHDR":
            found.update(width=int.from_bytes(data[:4], "big"), height=int.from_bytes(data[4:8], "big"))
        elif kind == b"eXIf":
            found = {**read_exif(Block(data)), **found}
        elif kind == b"iTXt" and data.startswith(b"XML:com.adobe.xmp\0\0"):
            found["keywords"] = [*found.get("keywords", []), *read_xmp(data)]
    return found


def read_webp(stream):
    head = stream.read(12)
    if head[:4] != b"RIFF" or head[8:] != b"WEBP":
        return {}
    size, found, keywords = {}, {}, []
    while len(chunk := stream.read(8)) == 8:
        kind, length = chunk[:4], int.from_bytes(chunk[4:], "little")
        if length > MAX_BLOCK:
            break
        data = stream.read(length + length % 2)
        if kind == b"VP8X":
            size = {"width": 1 + int.from_bytes(data[4:7], "little"), "height": 1 + int.from_bytes(data[7:10], "little")}
        elif kind == b"VP8 " and not size:
            size = {"width": int.from_bytes(data[6:8], "little") & 0x3FFF, "height": int.from_bytes(data[8:10], "little") & 0x3FFF}
        elif kind == b"VP8L" and not size:
            bits = int.from_bytes(data[1:5], "little")
            size = {"width": 1 + (bits & 0x3FFF), "height": 1 + (bits >> 14 & 0x3FFF)}
        elif kind == b"EXIF":
            with suppress(*UNREADABLE):
                found = read_exif(Block(data.removeprefix(b"Exif\0\0")))
        elif kind == b"XMP ":
            keywords = read_xmp(data)
    return {**found, **size, "keywords": [*keywords, *found.get("keywords", [])]}


def read_gif(stream):
    head = stream.read(10)
    return {"width": int.from_bytes(head[6:8], "little"), "height": int.from_bytes(head[8:10], "little")} if head[:3] == b"GIF" else {}


def describe_photo(item, stream):
    """Without a stream the file could not be read, and is only described as far as that allows."""
    found = {}
    if stream:
        read = {**dict.fromkeys(JPEG, read_jpeg), **dict.fromkeys(TIFF, read_exif), "png": read_png, "webp": read_webp, "gif": read_gif}[item["ext"]]
        with suppress(*UNREADABLE):
            found = read(stream)
    width, height = (value if isinstance(value, int) and value > 0 else 0 for value in (found.get("width"), found.get("height")))
    # The first picture of a raw file is only its small preview.
    if item["ext"] in TIFF - {"tif", "tiff"} and max(width, height) < 1000:
        width = height = 0
    if found.get("turned"):
        width, height = height, width
    words = dict.fromkeys(word for word in found.get("keywords", []) if word)
    item["photo"] = {field: value for field, value in {
        "width": width, "height": height, "camera": found.get("camera"), "lens": found.get("lens"),
        "taken": found.get("taken"), "settings": found.get("settings"), "keywords": list(words)[:MAX_KEYWORDS]}.items() if value}
