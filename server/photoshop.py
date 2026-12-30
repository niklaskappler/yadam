"""Pictures from Photoshop documents, patterns, brushes, gradients and swatches."""

from colorsys import hsv_to_rgb
from functools import partial
import struct

from .raster import join, png, sheet

DOCUMENTS = {"psd", "psb"}
ADD_ONS = {"pat", "abr", "grd", "ase", "aco"}
MAX_EDGE = 2400
# Separated colors have to be mixed one by one, which takes longer.
MAX_SEPARATED = 1200
MAX_ITEM_EDGE = 800
MAX_ADD_ON = 256 * 1024 * 1024
MAX_ITEMS = 60
MAX_SIDE = 300000
MAX_TIP = 16384
MAX_DEPTH = 40


class Reader:
    def __init__(self, data):
        self.data = data
        self.at = 0

    def take(self, length):
        if length < 0 or self.at + length > len(self.data):
            raise ValueError("The file ends too early.")
        self.at += length
        return self.data[self.at - length:self.at]

    def read(self, layout):
        values = struct.unpack(">" + layout, self.take(struct.calcsize(">" + layout)))
        return values if len(values) > 1 else values[0]

    def text(self):
        return self.take(self.read("I") * 2).decode("utf-16-be", errors="ignore").rstrip("\0")


def unpack_bits(data, length):
    """Runs of the same value are stored once, with their length."""
    result = bytearray()
    at, end = 0, len(data)
    while at < end and len(result) < length:
        code = data[at]
        if code < 128:
            result += data[at + 1:at + 2 + code]
            at += 2 + code
        else:
            if code > 128:
                result += data[at + 1:at + 2] * (257 - code)
            at += 2 if code > 128 else 1
    return bytes(result[:length]).ljust(length, b"\0")


def plane(read_at, start, compression, width, height, depth, step, counts=None):
    """One channel, reduced by leaving out rows and columns. read_at(place, length) gets the data."""
    if depth not in {8, 16} or not 0 < width <= MAX_SIDE or not 0 < height <= MAX_SIDE:
        raise ValueError("This kind of picture is not supported.")
    row = width * depth // 8
    # The first byte of a 16-bit value is its 8-bit value.
    pick = slice(0, None, step * depth // 8)
    if compression == 0:
        return b"".join(read_at(start + y * row, row).ljust(row, b"\0")[pick] for y in range(0, height, step))
    if compression != 1:
        raise ValueError("This compression is not supported.")
    if counts is None:
        counts = struct.unpack(f">{height}H", read_at(start, height * 2))
        start += height * 2
    places = [start]
    for count in counts:
        places.append(places[-1] + count)
    return b"".join(unpack_bits(read_at(places[y], counts[y]), row)[pick] for y in range(0, height, step))


def reduced(width, height, edge):
    step = max(1, -(-max(width, height) // edge))
    return step, -(-width // step), -(-height // step)


def mix_inks(planes, inverted=True):
    """Cyan, magenta, yellow and black, where 255 is no ink."""
    black = planes[3]
    rows = [bytes([color * key // 255 for color, key in zip(ink, black)]) for ink in planes[:3]]
    return join(rows if inverted else [bytes([255 - value for value in row]) for row in rows])


def to_color(planes, mode, palette=b""):
    if mode == 3:
        return join(planes[:3])
    if mode == 4:
        return mix_inks(planes)
    if mode == 2:
        return b"".join(palette[value * 3:value * 3 + 3] for value in planes[0])
    if mode in {1, 8}:
        return join([planes[0]] * 3)
    raise ValueError("These colors are not supported.")


def read_document(stream):
    """The document as Photoshop saved it for other apps, or else its thumbnail. Returns what draws it, or None."""
    head = stream.read(26)
    if len(head) < 26 or head[:4] != b"8BPS":
        return None
    version, channels, height, width, depth, mode = struct.unpack(">H6xHIIHH", head[4:])
    long = "Q" if version == 2 else "I"

    def number(layout):
        return struct.unpack(">" + layout, stream.read(struct.calcsize(">" + layout)))[0]
    colors = stream.read(min(number("I"), MAX_ADD_ON))
    end = number("I") + stream.tell()
    thumbnail, complete = b"", True
    while stream.tell() + 12 <= end and stream.read(4) in {b"8BIM", b"MeSa"}:
        kind = number("H")
        name = stream.read(1)[0]
        stream.seek(name + (name + 1) % 2, 1)
        size = number("I")
        after = stream.tell() + size + size % 2
        if kind == 1036 and size < MAX_ADD_ON:
            thumbnail = stream.read(size)[28:]
        elif kind == 1057:
            # Without "Maximize Compatibility", the saved picture is blank.
            complete = stream.read(5)[4:] != b"\0"
        stream.seek(after)
    stream.seek(end)
    stream.seek(number(long), 1)
    compression = number("H")
    start = stream.tell()
    needed = {1: 1, 2: 1, 3: 3, 4: 4, 8: 1}.get(mode, 0)
    if complete and needed and channels >= needed and depth in {8, 16} and compression in {0, 1} and 0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE:
        return partial(draw_document, stream, start, compression, version, channels, height, width, depth, mode, colors, needed)
    return (lambda: thumbnail) if thumbnail.startswith(b"\xff\xd8\xff") else None


def draw_document(stream, start, compression, version, channels, height, width, depth, mode, colors, needed):
    def read_at(place, length):
        stream.seek(place)
        return stream.read(length)
    step, shown_width, shown_height = reduced(width, height, MAX_SEPARATED if mode == 4 else MAX_EDGE)
    planes = []
    if compression:
        layout = "I" if version == 2 else "H"
        size = struct.calcsize(">" + layout)
        counts = struct.unpack(f">{height * channels}{layout}", read_at(start, height * channels * size))
        place = start + height * channels * size
        for channel in range(needed):
            own = counts[channel * height:(channel + 1) * height]
            planes.append(plane(read_at, place, 1, width, height, depth, step, own))
            place += sum(own)
    else:
        planes = [plane(read_at, start + channel * width * height * depth // 8, 0, width, height, depth, step) for channel in range(needed)]
    # Palettes of documents list all red values first.
    palette = join([colors[:256], colors[256:512], colors[512:768]]) if mode == 2 else b""
    return png(shown_width, shown_height, to_color(planes, mode, palette))


def draw_planes(data, parts, mode, palette=b"", invert=False):
    """Parts are (start, compression, width, height, depth) for each channel."""
    _, _, width, height, _ = parts[0]
    step, shown_width, shown_height = reduced(width, height, MAX_ITEM_EDGE)
    planes = [plane(lambda place, length: data[place:place + length], *part, step) for part in parts]
    if invert:
        planes = [bytes(255 - value for value in own) for own in planes]
    return shown_width, shown_height, to_color(planes, mode, palette)


def read_patterns(data):
    source = Reader(data)
    if source.take(4) != b"8BPT":
        return []
    _, count = source.read("HI")
    found = []
    for _ in range(min(count, MAX_ITEMS)):
        _, mode, _, _ = source.read("IIHH")
        source.text()
        source.take(source.read("B"))
        palette = source.take(772)[:768] if mode == 2 else b""
        _, length = source.read("II")
        end = source.at + length
        source.read("4I")
        parts = []
        for _ in range(source.read("I") + 2):
            if source.at + 4 > end:
                break
            if not source.read("I"):
                continue
            size = source.read("I")
            after = source.at + size
            if size > 23:
                _, top, left, bottom, right, depth, compression = source.read("IIIIIHB")
                parts.append((source.at, compression, right - left, bottom - top, depth))
            source.at = after
        source.at = end
        needed = {1: 1, 2: 1, 3: 3, 4: 4, 8: 1}.get(mode, 0)
        if needed and len(parts) >= needed:
            found.append(partial(draw_planes, data, parts[:needed], mode, palette))
    return found


def read_brushes(data):
    source = Reader(data)
    version, count = source.read("HH")
    if version in {1, 2}:
        return read_old_brushes(source, version, count)
    if version not in {6, 7, 8, 9, 10}:
        return []
    found = []
    while source.at + 12 <= len(data) and source.take(4) == b"8BIM":
        name, size = source.take(4), source.read("I")
        end = source.at + size
        while name == b"samp" and source.at + 4 < end and len(found) < MAX_ITEMS:
            length = source.read("I")
            after = source.at + length + -length % 4
            # An ID comes first, and then settings whose size depends on the version.
            source.at += 47 if count == 1 else 301
            found += brush_tip(source)
            source.at = after
        source.at = end
    return found


def read_old_brushes(source, version, count):
    found = []
    for _ in range(min(count, MAX_ITEMS)):
        kind, size = source.read("HI")
        end = source.at + size
        # The others are round and only described by numbers.
        if kind == 2:
            source.take(6)
            if version == 2:
                source.text()
            source.take(9)
            found += brush_tip(source)
        source.at = end
    return found


def brush_tip(source):
    """One tip, or nothing if a newer version of Photoshop arranged it in another way."""
    top, left, bottom, right, depth, compression = source.read("IIIIHB")
    width, height = right - left, bottom - top
    if not 0 < width <= MAX_TIP or not 0 < height <= MAX_TIP or depth not in {8, 16} or compression not in {0, 1}:
        return []
    return [partial(draw_planes, source.data, [(source.at, compression, width, height, depth)], 1, invert=True)]


def read_descriptor(source, depth=0):
    """How Photoshop writes down nearly everything since version 6: names with values of many types."""
    if depth > MAX_DEPTH:
        raise ValueError("This file is nested too deeply.")

    def key():
        return source.take(source.read("I") or 4)

    def value(kind):
        if kind in {b"Objc", b"GlbO"}:
            return read_descriptor(source, depth + 1)
        if kind == b"VlLs":
            return [value(source.take(4)) for _ in range(min(source.read("I"), 100000))]
        if kind == b"doub":
            return source.read("d")
        if kind == b"UntF":
            source.take(4)
            return source.read("d")
        if kind == b"TEXT":
            return source.text()
        if kind == b"enum":
            return key(), key()
        if kind == b"long":
            return source.read("i")
        if kind == b"bool":
            return bool(source.read("B"))
        if kind in {b"tdta", b"alis"}:
            return source.take(source.read("I"))
        if kind in {b"type", b"GlbC"}:
            return source.text(), key()
        raise ValueError("This value is not known.")
    source.text()
    result = {b"class": key()}
    for _ in range(source.read("I")):
        name = key()
        result[name] = value(source.take(4))
    return result


def as_bytes(red, green, blue):
    return bytes(max(0, min(255, round(value * 255))) for value in (red, green, blue))


def from_inks(cyan, magenta, yellow, black):
    """From 0 to 1, where 1 is full ink."""
    return as_bytes(*((1 - ink) * (1 - black) for ink in (cyan, magenta, yellow)))


def from_lab(lightness, a, b):
    """Lab with the white of D50, as Adobe uses it, to sRGB."""
    y = (lightness + 16) / 116
    x, y, z = (white * (value ** 3 if value > 6 / 29 else (value - 4 / 29) * 3 * (6 / 29) ** 2) for white, value in zip((.9642, 1, .8249), (y + a / 500, y, y - b / 200)))
    linear = (3.1338561 * x - 1.6168667 * y - .4906146 * z, -.9787684 * x + 1.9161415 * y + .033454 * z, .0719453 * x - .2289914 * y + 1.4052427 * z)
    return as_bytes(*(12.92 * value if value <= .0031308 else 1.055 * value ** (1 / 2.4) - .055 for value in linear))


def described_color(color):
    kind = color[b"class"]
    if kind == b"RGBC":
        return as_bytes(*(color[name] / 255 for name in (b"Rd  ", b"Grn ", b"Bl  ")))
    if kind == b"HSBC":
        return as_bytes(*hsv_to_rgb(color[b"H   "] / 360 % 1, color[b"Strt"] / 100, color[b"Brgh"] / 100))
    if kind == b"CMYC":
        return from_inks(*(color[name] / 100 for name in (b"Cyn ", b"Mgnt", b"Ylw ", b"Blck")))
    if kind == b"Grsc":
        return as_bytes(*[1 - color[b"Gry "] / 100] * 3)
    if kind == b"LbCl":
        return from_lab(color[b"Lmnc"], color[b"A   "], color[b"B   "])
    raise ValueError("This color is not known.")


def read_gradients(data):
    source = Reader(data)
    if source.take(4) != b"8BGR" or source.read("H") != 5:
        return []
    source.read("I")
    found = []
    for entry in read_descriptor(source).get(b"GrdL", [])[:MAX_ITEMS]:
        gradient = entry.get(b"Grad", {})
        stops = []
        for stop in gradient.get(b"Clrs", []):
            # Stops can also stand for the current colors of the app, which are black and white at first.
            use = stop.get(b"Type", (b"", b""))[1]
            stops.append((stop[b"Lctn"] / 4096, b"\0\0\0" if use == b"FrgC" else b"\xff\xff\xff" if use == b"BckC" else described_color(stop[b"Clr "])))
        if stops:
            found.append(partial(draw_gradient, sorted(stops)))
    return found


def draw_gradient(stops, width=480, height=240):
    row = bytearray()
    for x in range(width):
        place = x / (width - 1)
        after = next((stop for stop in stops if stop[0] >= place), stops[-1])
        before = next((stop for stop in reversed(stops) if stop[0] <= place), stops[0])
        mix = (place - before[0]) / (after[0] - before[0]) if after[0] > before[0] else 0
        row += bytes(round(left + (right - left) * mix) for left, right in zip(before[1], after[1]))
    return width, height, bytes(row) * height


def read_swatches(data):
    source = Reader(data)
    colors = []
    if data[:4] == b"ASEF":
        source.take(8)
        for _ in range(source.read("I")):
            kind, size = source.read("HI")
            end = source.at + size
            if kind == 1:
                source.take(source.read("H") * 2)
                model = source.take(4)
                if model == b"RGB ":
                    colors.append(as_bytes(*source.read("3f")))
                elif model == b"CMYK":
                    colors.append(from_inks(*source.read("4f")))
                elif model == b"LAB ":
                    lightness, a, b = source.read("3f")
                    colors.append(from_lab(lightness * 100, a, b))
                elif model == b"Gray":
                    colors.append(as_bytes(*[source.read("f")] * 3))
            source.at = end
    elif source.read("H") == 1:
        for _ in range(source.read("H")):
            space, *values = source.read("5H")
            one, two, three, four = values
            if space == 0:
                colors.append(as_bytes(*(value / 65535 for value in values[:3])))
            elif space == 1:
                colors.append(as_bytes(*hsv_to_rgb(one / 65535 % 1, two / 65535, three / 65535)))
            elif space == 2:
                colors.append(from_inks(*(1 - value / 65535 for value in values)))
            elif space == 7:
                colors.append(from_lab(one / 100, *((value - 65536 if value > 32767 else value) / 100 for value in (two, three))))
            elif space == 8:
                colors.append(as_bytes(*[1 - one / 10000] * 3))
    return [partial(draw_swatches, colors[:2000])] if colors else []


def draw_swatches(colors, edge=960):
    """Tiles of the same size, as square as the number of colors allows."""
    columns = next(number for number in range(1, 100) if number * number >= len(colors))
    cell = edge // columns
    rows = -(-len(colors) // columns)
    result = bytearray()
    for start in range(0, len(colors), columns):
        row = b"".join(color * cell for color in colors[start:start + columns]).ljust(columns * cell * 3, b"\xff")
        result += row * cell
    return columns * cell, rows * cell, bytes(result)


ITEMS = {"pat": read_patterns, "abr": read_brushes, "grd": read_gradients, "ase": read_swatches, "aco": read_swatches}


def count_pictures(ext, stream):
    if ext in DOCUMENTS:
        return 1 if read_document(stream) else 0
    count = len(ITEMS[ext](stream.read(MAX_ADD_ON)))
    return count + 1 if count > 1 else count


def draw_pictures(ext, stream):
    """An overview first, and then each one on its own."""
    if ext in DOCUMENTS:
        draw = read_document(stream)
        return [draw()] if draw else []
    pictures = []
    for draw in ITEMS[ext](stream.read(MAX_ADD_ON)):
        try:
            pictures.append(draw())
        except (ValueError, IndexError, struct.error):
            # A damaged one leaves an empty place, so the others keep their number.
            pictures.append((1, 1, b"\xff\xff\xff"))
    pages = [png(*picture) for picture in pictures]
    return [sheet(pictures, repeat=ext == "pat"), *pages] if len(pages) > 1 else pages
