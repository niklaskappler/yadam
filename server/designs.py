"""Design apps save pictures of the document inside their files. These serve as previews, so nothing has to be rendered."""

from base64 import b64decode
from contextlib import contextmanager, suppress
from gzip import GzipFile
import re
import shutil
import struct
import tempfile
from zipfile import BadZipFile, ZipFile

from . import photoshop
from .archives import CHUNK
from .raster import png

# ZIP containers. The best picture comes first.
COVERS = {
    **dict.fromkeys(("fig", "jam", "deck"), ("thumbnail.png",)),
    "xd": ("preview.png", "thumbnail.png"),
    "sketch": ("previews/preview.png",),
    **dict.fromkeys(("pptx", "potx", "ppsx"), ("docProps/thumbnail.jpeg", "docProps/thumbnail.png")),
    "key": ("preview.jpg", "preview-web.jpg"),
    "procreate": ("QuickLook/Thumbnail.png",),
    "mogrt": ("thumb.png",),
}
INDESIGN = {"indd", "indt"}
ILLUSTRATOR = {"ai", "ait"}
DRAWN = {*photoshop.DOCUMENTS, *photoshop.ADD_ONS}
READ = {*COVERS, *INDESIGN, *ILLUSTRATOR, *DRAWN, "blend"}
BLOCK = 4096
MAX_XMP = 64 * CHUNK
MAX_PAGES = 500
PACKET = re.compile(rb"<\?xpacket begin.*?<\?xpacket end", re.S)
PAGES = re.compile(rb"<xmp:PageInfo>(.*?)</xmp:PageInfo>", re.S)
THUMBNAILS = re.compile(rb"<xmp:Thumbnails>(.*?)</xmp:Thumbnails>", re.S)
IMAGE = re.compile(rb"<xmpGImg:image>(.*?)</xmpGImg:image>", re.S)
SPACE = re.compile(rb"&#x[aAdD];|\s")
MAX_COVER = 32 * CHUNK
SIGNATURES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}
UNREADABLE = (OSError, BadZipFile, RuntimeError, NotImplementedError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, struct.error)


def cover_type(data):
    return next((mime for start, mime in SIGNATURES.items() if data.startswith(start)), "")


def read_container(ext, stream):
    with ZipFile(stream) as container:
        names = set(container.namelist())
        for name in COVERS[ext]:
            if name in names and container.getinfo(name).file_size <= MAX_COVER:
                data = container.read(name)
                if cover_type(data):
                    return [data]
    return []


def read_metadata(stream):
    """The pictures in Adobe's metadata: one for each page if there are any, or else a single one."""
    for packet in PACKET.finditer(stream.read(MAX_XMP)):
        for section, limit in ((PAGES, MAX_PAGES), (THUMBNAILS, 1)):
            found = []
            for block in section.findall(packet[0]):
                for image in IMAGE.findall(block):
                    with suppress(ValueError):
                        data = b64decode(SPACE.sub(b"", image), validate=True)
                        if cover_type(data):
                            found.append(data)
            if found:
                return found[:limit]
    return []


def read_indesign(stream):
    """The document is a database that may hold outdated metadata. The current one follows after its last block."""
    headers = [stream.read(BLOCK), stream.read(BLOCK)]
    if any(len(header) < BLOCK or header[:4] != b"\x06\x06\xed\xf5" for header in headers):
        return []
    current = max(headers, key=lambda header: int.from_bytes(header[264:272], "little"))
    stream.seek(int.from_bytes(current[280:284], "little") * BLOCK)
    return read_metadata(stream)


def read_blender(stream):
    """Blender writes a small picture near the start. Newer versions compress the file in a way that cannot be read here."""
    data = stream.read(BLOCK)
    if data[:2] == b"\x1f\x8b":
        stream.seek(0)
        stream = GzipFile(fileobj=stream)
        data = stream.read(BLOCK)
    if data[:7] != b"BLENDER" or data[7:8] not in {b"_", b"-"}:
        return []
    data += stream.read(CHUNK)
    order = "<" if data[8:9] == b"v" else ">"
    head = 20 if data[7:8] == b"_" else 24
    at = 12
    while at + head <= len(data):
        name, size = data[at:at + 4], struct.unpack_from(order + "I", data, at + 4)[0]
        if name == b"TEST":
            width, height = struct.unpack_from(order + "2i", data, at + head)
            pixels = data[at + head + 8:at + head + size]
            row = width * 4
            # The lowest row comes first.
            return [png(width, height, b"".join(pixels[y * row:(y + 1) * row] for y in range(height - 1, -1, -1)), 4)]
        if name not in {b"REND", b"GLOB"}:
            return []
        at += head + size
    return []


def read_pages(ext, stream):
    """The pictures inside a design file. Empty if there are none, as in files from old versions of an app."""
    with suppress(*UNREADABLE):
        if ext in COVERS:
            return read_container(ext, stream)
        if ext in DRAWN:
            return photoshop.draw_pictures(ext, stream)
        if ext == "blend":
            return read_blender(stream)
        return read_indesign(stream) if ext in INDESIGN else read_metadata(stream)
    return []


@contextmanager
def unpacked(stream):
    """A file inside an archive has to be unpacked first, since most of these formats are not read from start to end."""
    with tempfile.TemporaryFile() as copy:
        shutil.copyfileobj(stream, copy, CHUNK)
        copy.seek(0)
        yield copy


def undescribed_design(item):
    """Whether nobody has looked for pictures in this file yet."""
    return item["ext"] in READ and "cover" not in item


def describe_design(item, stream):
    """Without a stream the file could not be read, and is only described as far as that allows."""
    count = 0
    if stream:
        # Illustrator files are usually also PDFs, with every artboard as a page.
        if item["ext"] in ILLUSTRATOR and stream.read(5) == b"%PDF-":
            item["pdf"] = True
        stream.seek(0)
        if item["ext"] in DRAWN:
            # Drawing takes a while, so it waits until someone looks.
            with suppress(*UNREADABLE):
                count = photoshop.count_pictures(item["ext"], stream)
        else:
            count = len(read_pages(item["ext"], stream))
    item["cover"] = count > 0
    item["preview"] = "image" if count else ""
    if count > 1:
        item["pages"] = count
