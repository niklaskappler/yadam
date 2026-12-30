"""Design apps save pictures of the document inside their files. These serve as previews, so nothing has to be rendered."""

from base64 import b64decode
from contextlib import contextmanager, suppress
import re
import shutil
import tempfile
from zipfile import BadZipFile, ZipFile

from .archives import CHUNK

# ZIP containers. The best picture comes first.
COVERS = {
    **dict.fromkeys(("fig", "jam", "deck"), ("thumbnail.png",)),
    "xd": ("preview.png", "thumbnail.png"),
    "sketch": ("previews/preview.png",),
    **dict.fromkeys(("pptx", "potx", "ppsx"), ("docProps/thumbnail.jpeg", "docProps/thumbnail.png")),
    "key": ("preview.jpg", "preview-web.jpg"),
    "procreate": ("QuickLook/Thumbnail.png",),
    "mogrt": ("thumb.png",),
    "3mf": ("Metadata/thumbnail.png",),
}
INDESIGN = {"indd", "indt"}
ILLUSTRATOR = {"ai", "ait"}
READ = {*COVERS, *INDESIGN, *ILLUSTRATOR}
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
UNREADABLE = (OSError, BadZipFile, RuntimeError, NotImplementedError, ValueError)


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


def read_pages(ext, stream):
    """The pictures inside a design file. Empty if there are none, as in files from old versions of an app."""
    with suppress(*UNREADABLE):
        if ext in COVERS:
            return read_container(ext, stream)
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
    pages = []
    if stream:
        # Illustrator files are usually also PDFs, with every artboard as a page.
        if item["ext"] in ILLUSTRATOR and stream.read(5) == b"%PDF-":
            item["pdf"] = True
        stream.seek(0)
        pages = read_pages(item["ext"], stream)
    item["cover"] = bool(pages)
    item["preview"] = "image" if pages else ""
    if len(pages) > 1:
        item["pages"] = len(pages)
