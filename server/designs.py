"""Design files are ZIP containers. Their app saves a picture of the document inside, which serves as the preview."""

from contextlib import suppress
import shutil
import tempfile
from zipfile import BadZipFile, ZipFile

from .archives import CHUNK

# The best picture comes first.
COVERS = {
    **dict.fromkeys(("fig", "jam", "deck"), ("thumbnail.png",)),
    "xd": ("preview.png", "thumbnail.png"),
    "sketch": ("previews/preview.png",),
}
MAX_COVER = 32 * CHUNK
SIGNATURES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}
UNREADABLE = (OSError, BadZipFile, RuntimeError, NotImplementedError, ValueError)


def cover_type(data):
    return next((mime for start, mime in SIGNATURES.items() if data.startswith(start)), "")


def read_cover(ext, stream):
    """The picture inside a design file. Empty if there is none, as in files from old versions of an app."""
    with suppress(*UNREADABLE), ZipFile(stream) as container:
        names = set(container.namelist())
        for name in COVERS[ext]:
            if name in names and container.getinfo(name).file_size <= MAX_COVER:
                data = container.read(name)
                if cover_type(data):
                    return data
    return b""


def read_archived_cover(ext, stream):
    """A file inside an archive has to be unpacked first, since a container is read from its end."""
    with suppress(*UNREADABLE), tempfile.TemporaryFile() as copy:
        shutil.copyfileobj(stream, copy, CHUNK)
        return read_cover(ext, copy)
    return b""


def without_cover(item):
    """Whether nobody has looked for a picture in this file yet."""
    return item["ext"] in COVERS and "cover" not in item


def describe_design(item, data):
    item["cover"] = bool(data)
    item["preview"] = "image" if data else ""
