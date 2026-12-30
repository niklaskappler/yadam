"""Read names and classification from font files without installing or activating them, and group fonts by family."""

from pathlib import PurePosixPath
import re
import struct
import zlib

from .archives import CHUNK

MAX_FONT = 16 * CHUNK
MAX_TABLE = 256 * 1024
MAX_OFFSET = 16 * 1024 * 1024
WEIGHTS = r"extra\s*light|ultra\s*light|semi\s*bold|demi\s*bold|extra\s*bold|ultra\s*bold|hairline|thin|light|book|regular|roman|normal|medium|bold|black|heavy|ultra|screen|variable"
STYLE_END = re.compile(rf"(?:(?:\b(?:{WEIGHTS}))(?:\s+(?:italic|oblique))?|\b(?:italic|oblique))$", re.I)
TRIAL_END = re.compile(r"\s+(?:unlicensed\s+trial|trial|demo)$", re.I)
DETAIL_NAMES = {
    0: "Copyright", 5: "Version", 6: "PostScript name", 8: "Manufacturer",
    9: "Designer", 11: "Foundry website", 12: "Designer website", 13: "License",
    14: "License website",
}


def table(stream, record, woff):
    tag = record[:4]
    if woff:
        offset, stored, length = struct.unpack_from(">III", record, 4)
    else:
        offset, length = struct.unpack_from(">II", record, 8)
        stored = length
    if tag != b"name" or not 0 < stored <= length <= MAX_TABLE or offset > MAX_OFFSET:
        return b""
    stream.seek(offset)
    buffer = stream.read(stored)
    if stored != length:
        buffer = zlib.decompressobj().decompress(buffer, length + 1)
    return buffer if len(buffer) == length else b""


def names(stream):
    stream.seek(0)
    header = stream.read(12)
    start = 0
    if header.startswith(b"ttcf"):
        position = stream.read(4)
        if len(position) != 4:
            return {}, False
        start = int.from_bytes(position, "big")
        if start > MAX_OFFSET:
            return {}, False
        stream.seek(start)
        header = stream.read(12)
    woff = header.startswith(b"wOFF")
    if len(header) != 12 or header[:4] not in {b"\x00\x01\x00\x00", b"OTTO", b"true", b"wOFF"}:
        return {}, False
    if woff:
        stream.seek(12)
        count = int.from_bytes(stream.read(2), "big")
        stream.seek(44)
    else:
        count = int.from_bytes(header[4:6], "big")
        stream.seek(start + 12)
    record_size = 20 if woff else 16
    directory = stream.read(min(count, 256) * record_size)
    records = [directory[i:i + record_size] for i in range(0, len(directory) - record_size + 1, record_size)]
    name_record = next((record for record in records if record.startswith(b"name")), None)
    if name_record is None:
        return {}, False
    data = table(stream, name_record, woff)
    if len(data) < 6:
        return {}, False
    _, number, offset = struct.unpack_from(">HHH", data)
    labels = {}
    for index in range(min(number, (len(data) - 6) // 12)):
        platform, _, language, key, length, start = struct.unpack_from(">HHHHHH", data, 6 + index * 12)
        if (key not in {1, 2, 16, 17} and key not in DETAIL_NAMES
                or platform not in {0, 1, 3} or offset + start + length > len(data)):
            continue
        priority = 3 if platform == 3 and language == 1033 else 2 if platform in {0, 3} else 1
        value = data[offset + start:offset + start + length]
        label = " ".join(value.decode("mac_roman" if platform == 1 else "utf-16-be", errors="ignore").split())
        if label and priority > labels.get(key, (0, ""))[0]:
            labels[key] = (priority, label)
    return {key: label for key, (_, label) in labels.items()}, any(entry.startswith(b"fvar") for entry in records)


def font_identity(path, stream=None):
    filename = PurePosixPath(path).stem
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", filename)
    words = " ".join(re.sub(r"[-_]+", " ", words).split())
    trial = TRIAL_END.search(words)
    stem = words[:trial.start()] if trial else words
    suffix = STYLE_END.search(stem)
    fallback_family = stem[:suffix.start()].strip() if suffix else stem
    if trial and fallback_family:
        fallback_family += trial.group()
    labels, variable = {}, False
    if stream is not None:
        try:
            labels, variable = names(stream)
        except (OSError, EOFError, ValueError, zlib.error):
            pass
    family = labels.get(16) or labels.get(1) or fallback_family or filename
    style = labels.get(17) or labels.get(2) or (suffix.group().title() if suffix else "Regular")
    variable |= bool(re.search(r"\bvariable\b", stem, re.I))
    if variable:
        family = re.sub(r"\s+Variable(?=\s*(?:Unlicensed Trial|Trial|Demo)?$)", "", family, flags=re.I)
        if style.casefold() in {"normal", "regular", "roman"}:
            style = "Variable"
        elif "variable" not in style.casefold():
            style += " · Variable"
    details = {label: labels[key] for key, label in DETAIL_NAMES.items() if key in labels}
    return family, style, details


def family_key(name):
    return "".join(char for char in name.casefold() if char.isalnum()) or name.casefold()


def font_tags(value):
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)
    words = " " + re.sub(r"[^a-z]+", " ", words.lower()) + " "
    categories = {
        "Sans serif": ("sans", "sansserif", "grotesk", "gothic"),
        "Serif": ("serif", "slab", "antiqua"),
        "Rounded": ("round", "rounded", "soft"),
        "Squared": ("square", "squared", "techno"),
        "Handwritten": ("handwritten", "handwriting", "hand", "script", "brush"),
        "Monospace": ("mono", "monospace", "fixed"),
        "Condensed": ("condensed", "narrow", "compressed"),
        "Display": ("display", "decorative", "poster"),
    }
    return [tag for tag, clues in categories.items()
            if any(f" {clue} " in words for clue in clues)
            and not (tag == "Serif" and " sans serif " in words)]


def font_metadata_tags(stream):
    header = stream.read(12)
    if len(header) != 12 or header[:4] not in {b"\x00\x01\x00\x00", b"OTTO"}:
        return []
    count = int.from_bytes(header[4:6], "big")
    for _ in range(min(count, 256)):
        record = stream.read(16)
        if len(record) != 16:
            break
        tag, _, offset, length = struct.unpack(">4sIII", record)
        if tag != b"OS/2" or length < 42 or offset > MAX_FONT:
            continue
        stream.seek(offset + 32)
        panose = stream.read(10)
        if len(panose) == 10 and panose[0] == 2:
            tags = ["Monospace"] if panose[3] == 9 else []
            if 2 <= panose[1] <= 10:
                tags.append("Serif")
            elif 11 <= panose[1] <= 15:
                tags.append("Sans serif")
            return tags
        if panose and panose[0] in {3, 4}:
            return ["Handwritten" if panose[0] == 3 else "Display"]
        break
    return []


def describe_font(item, stream=None):
    family, style, details = font_identity(item["name"], stream)
    item.update(fontFamily=family, fontStyle=style, fontDetails=details)
    if stream is not None and item["ext"] in {"ttf", "otf"}:
        stream.seek(0)
        item["inferred"] = sorted(set(item["inferred"] + font_metadata_tags(stream)))


def describe_family(key, variants, candidates):
    representative = min(candidates, key=lambda item: (
        not item["preview"], item["fontStyle"].casefold() not in {"regular", "roman", "normal"},
        item["fontStyle"].casefold(), item["name"].casefold(),
    ))
    variants = sorted(variants, key=lambda item: (item["fontStyle"].casefold(), item["name"].casefold()))
    return {**representative, "family": {
        "key": key, "name": representative["fontFamily"], "variants": [
            {field: item[field] for field in ("id", "name", "fontStyle", "pack", "ext", "preview")} for item in variants
        ],
    }}
