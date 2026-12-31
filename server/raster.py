"""Draw simple pictures and write them as PNG, without another library."""

import struct
import zlib

CELL = 240
GAP = 16
COLUMNS = 6
WHITE = b"\xff"


def png(width, height, pixels, channels=3):
    """Pixels are 8 bits per channel: 1 for gray, 3 for color, 4 with transparency."""
    row = width * channels
    if len(pixels) != row * height or not width or not height:
        raise ValueError("The picture does not have the size it claims.")
    raw = b"".join(b"\0" + pixels[at:at + row] for at in range(0, len(pixels), row))

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    head = struct.pack(">IIBBBBB", width, height, 8, {1: 0, 3: 2, 4: 6}[channels], 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b"")


def join(planes):
    """Separate channels become one picture."""
    result = bytearray(len(planes[0]) * len(planes))
    for index, plane in enumerate(planes):
        result[index::len(planes)] = plane
    return bytes(result)


def sheet(pictures, repeat=False):
    """An overview of color pictures, given as (width, height, pixels). Patterns repeat to fill their cell."""
    columns = min(COLUMNS, len(pictures))
    rows = -(-len(pictures) // columns)
    width, height = columns * (CELL + GAP) + GAP, rows * (CELL + GAP) + GAP
    result = bytearray(WHITE * (width * height * 3))
    for index, (own_width, own_height, pixels) in enumerate(pictures):
        scale = max(own_width, own_height, 1 if repeat else 0) / CELL
        if repeat:
            scale = max(1, scale)
            shown_width = shown_height = CELL
        else:
            scale = max(.25, scale)
            shown_width, shown_height = max(1, min(CELL, round(own_width / scale))), max(1, min(CELL, round(own_height / scale)))
        left = GAP + index % columns * (CELL + GAP) + (CELL - shown_width) // 2
        top = GAP + index // columns * (CELL + GAP) + (CELL - shown_height) // 2
        places = [int(x * scale) % own_width * 3 for x in range(shown_width)]
        for y in range(shown_height):
            start = int(y * scale) % own_height * own_width * 3
            row = pixels[start:start + own_width * 3]
            at = ((top + y) * width + left) * 3
            result[at:at + shown_width * 3] = b"".join([row[place:place + 3] for place in places])
    return png(width, height, bytes(result))
