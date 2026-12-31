"""Read what is noted inside sound files: title, artist, album, genre, tempo, key and the cover."""

from base64 import b64decode
from contextlib import suppress
import re
import struct

from .designs import cover_type
from .photos import UNREADABLE, plain

READ = {"mp3", "wav", "aif", "aiff", "m4a", "aac", "flac", "ogg", "opus"}
MAX_TAGS = 32 * 1024 * 1024
MAX_CHUNKS = 1000
FIELDS = ("title", "artist", "album", "year", "genre", "mood", "instrument", "comment", "bpm", "key")
NOTES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E", "E#": "F", "B#": "C"}
# DJ programs write keys as positions on a wheel, where 8B is C major and 8A is A minor.
WHEEL = re.compile(r"(1[0-2]|[1-9])([ABab])\Z")
KEY = re.compile(r"([A-Ga-g])([#b♯♭]?)\s*(m|min|minor|maj|major)?\Z")
# The numbers that early MP3 files use for genres.
GENRES = """Blues|Classic Rock|Country|Dance|Disco|Funk|Grunge|Hip-Hop|Jazz|Metal|New Age|Oldies|Other|Pop|R&B|Rap|Reggae|Rock|Techno|Industrial|Alternative|Ska|Death Metal
Pranks|Soundtrack|Euro-Techno|Ambient|Trip-Hop|Vocal|Jazz+Funk|Fusion|Trance|Classical|Instrumental|Acid|House|Game|Sound Clip|Gospel|Noise|Alternative Rock|Bass|Soul|Punk|Space
Meditative|Instrumental Pop|Instrumental Rock|Ethnic|Gothic|Darkwave|Techno-Industrial|Electronic|Pop-Folk|Eurodance|Dream|Southern Rock|Comedy|Cult|Gangsta|Top 40|Christian Rap
Pop/Funk|Jungle|Native American|Cabaret|New Wave|Psychedelic|Rave|Showtunes|Trailer|Lo-Fi|Tribal|Acid Punk|Acid Jazz|Polka|Retro|Musical|Rock & Roll|Hard Rock""".replace("\n", "|").split("|")
ID3 = {"TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist", "TALB": "album", "TAL": "album", "TCON": "genre", "TCO": "genre", "TBPM": "bpm", "TBP": "bpm",
       "TKEY": "key", "TKE": "key", "TDRC": "year", "TYER": "year", "TYE": "year", "TMOO": "mood", "COMM": "comment", "COM": "comment"}
VORBIS = {"TITLE": "title", "ARTIST": "artist", "ALBUM": "album", "GENRE": "genre", "BPM": "bpm", "TEMPO": "bpm", "KEY": "key", "INITIALKEY": "key", "INITIAL_KEY": "key",
          "DATE": "year", "MOOD": "mood", "INSTRUMENT": "instrument", "COMMENT": "comment", "DESCRIPTION": "comment"}
MP4 = {b"\xa9nam": "title", b"\xa9ART": "artist", b"\xa9alb": "album", b"\xa9gen": "genre", b"\xa9day": "year", b"\xa9cmt": "comment", b"tmpo": "bpm"}
INFO = {b"INAM": "title", b"IART": "artist", b"IPRD": "album", b"IGNR": "genre", b"ICRD": "year", b"ICMT": "comment"}
AIFF = {b"NAME": "title", b"AUTH": "artist", b"ANNO": "comment"}


def undescribed_sound(item):
    return item["ext"] in READ and "sound" not in item


def read_key(value):
    """One spelling for every key, such as "A minor". A note alone is major."""
    value = value.strip()
    if match := WHEEL.match(value):
        root = (int(match[1]) * 7 + (4 if match[2] in "Bb" else 1)) % 12
        return f"{NOTES[root]} {'major' if match[2] in 'Bb' else 'minor'}"
    match = KEY.match(value)
    if not match:
        return ""
    note = match[1].upper() + match[2].replace("♯", "#").replace("♭", "b")
    note = FLATS.get(note, note)
    return f"{note} {'minor' if (match[3] or '').startswith('mi') or match[3] == 'm' else 'major'}" if note in NOTES else ""


def read_tempo(value):
    with suppress(ValueError):
        tempo = round(float(str(value).replace(",", ".")), 1)
        if 20 <= tempo <= 400:
            return tempo
    return None


class Notes:
    def __init__(self):
        self.fields = {}
        self.pictures = []

    def add(self, name, value):
        if isinstance(value, str) and (value := plain(value.replace("\0", "; "), 500).strip("; ")):
            self.fields[name] = f"{self.fields[name]}; {value}" if name in {"genre", "mood", "instrument"} and name in self.fields else self.fields.get(name) or value

    def picture(self, data):
        if cover_type(data):
            self.pictures.append(data)


def take(stream, length):
    if length > MAX_TAGS:
        raise ValueError("The notes in this file are too large.")
    data = stream.read(length)
    if len(data) < length:
        raise ValueError("The file ends too early.")
    return data


def id3_text(data):
    encoding = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(data[0], "latin-1") if data else "latin-1"
    return data[1:].decode(encoding, errors="ignore")


def after_text(data, wide):
    """What follows a text that ends with a zero."""
    if not wide:
        return data[data.index(b"\0") + 1:]
    end = next(at for at in range(0, len(data) - 1, 2) if data[at:at + 2] == b"\0\0")
    return data[end + 2:]


def read_id3(stream, notes):
    head = stream.read(10)
    if head[:3] != b"ID3" or len(head) < 10:
        return
    version, flags = head[3], head[5]

    def safe(part):
        return part[0] << 21 | part[1] << 14 | part[2] << 7 | part[3]
    data = take(stream, safe(head[6:10]))
    if flags & 0x80 and version < 4:
        data = data.replace(b"\xff\0", b"\xff")
    at = 0
    if flags & 0x40 and version > 2:
        at = safe(data[:4]) if version == 4 else 4 + int.from_bytes(data[:4], "big")
    short = version == 2
    while at + (6 if short else 10) <= len(data) and data[at]:
        name = data[at:at + (3 if short else 4)].decode("latin-1")
        size = int.from_bytes(data[at + 3:at + 6], "big") if short else safe(data[at + 4:at + 8]) if version == 4 else int.from_bytes(data[at + 4:at + 8], "big")
        at += 6 if short else 10
        body = data[at:at + size]
        at += size
        # One broken entry does not spoil the others.
        with suppress(ValueError, IndexError, StopIteration):
            if name in {"APIC", "PIC"}:
                rest = body[5:] if short else after_text(body[1:], False)[1:]
                notes.picture(after_text(rest, body[0] in {1, 2}))
            elif name in {"COMM", "COM"}:
                rest = body[4:]
                notes.add("comment", id3_text(body[:1] + after_text(rest, body[0] in {1, 2})))
            elif name in ID3:
                notes.add(ID3[name], id3_text(body))


def read_chunks(stream, notes):
    """WAV and AIFF files are lists of chunks."""
    head = stream.read(12)
    little = head[:4] in {b"RIFF", b"RF64"} and head[8:] == b"WAVE"
    if not little and not (head[:4] == b"FORM" and head[8:] in {b"AIFF", b"AIFC"}):
        return
    order = "little" if little else "big"
    at = 12
    for _ in range(MAX_CHUNKS):
        stream.seek(at)
        head = stream.read(8)
        if len(head) < 8:
            return
        name, size = head[:4], int.from_bytes(head[4:], order)
        at += 8 + size + size % 2
        if name in {b"id3 ", b"ID3 "}:
            read_id3(stream, notes)
        elif name in AIFF and not little:
            notes.add(AIFF[name], take(stream, size).decode("latin-1").rstrip("\0"))
        elif name == b"acid" and little and size >= 24:
            # Loops made for Acid note their tempo. A single hit has the first bit set.
            flags, _, _, _, _, _, _, tempo = struct.unpack("<IHHfIHHf", take(stream, 24))
            if not flags & 1 and tempo:
                notes.add("bpm", str(round(tempo, 1)))
        elif name == b"LIST" and little:
            data = take(stream, size)
            inner = 4
            while data[:4] == b"INFO" and inner + 8 <= len(data):
                length = int.from_bytes(data[inner + 4:inner + 8], "little")
                if data[inner:inner + 4] in INFO:
                    value = data[inner + 8:inner + 8 + length].split(b"\0")[0]
                    try:
                        notes.add(INFO[data[inner:inner + 4]], value.decode())
                    except UnicodeDecodeError:
                        notes.add(INFO[data[inner:inner + 4]], value.decode("latin-1"))
                inner += 8 + length + length % 2


def read_flac_picture(data, notes):
    at = 4
    for _ in range(2):
        at += 4 + int.from_bytes(data[at:at + 4], "big")
    at += 16
    notes.picture(data[at + 4:at + 4 + int.from_bytes(data[at:at + 4], "big")])


def read_comments(data, notes):
    at = 4 + int.from_bytes(data[:4], "little")
    count = int.from_bytes(data[at:at + 4], "little")
    at += 4
    for _ in range(min(count, MAX_CHUNKS)):
        size = int.from_bytes(data[at:at + 4], "little")
        name, _, value = data[at + 4:at + 4 + size].partition(b"=")
        at += 4 + size
        name = name.decode("latin-1").upper()
        if name == "METADATA_BLOCK_PICTURE":
            with suppress(ValueError):
                read_flac_picture(b64decode(value), notes)
        elif name in VORBIS:
            notes.add(VORBIS[name], value.decode(errors="ignore"))


def read_flac(stream, notes):
    if stream.read(4) != b"fLaC":
        return
    last = False
    while not last:
        head = take(stream, 4)
        last, kind, size = head[0] & 0x80, head[0] & 0x7F, int.from_bytes(head[1:], "big")
        data = take(stream, size)
        if kind == 4:
            read_comments(data, notes)
        elif kind == 6:
            read_flac_picture(data, notes)


def read_ogg(stream, notes):
    """The second packet holds the notes. A large cover spreads it over many pages."""
    packets, packet, total = 0, b"", 0
    while total < MAX_TAGS:
        head = take(stream, 27)
        if head[:4] != b"OggS":
            return
        sizes = take(stream, head[26])
        for size in sizes:
            packet += take(stream, size)
            total += size
            if size == 255:
                continue
            packets += 1
            if packets == 2:
                start = {b"\x03vor": 7, b"Opus": 8, b"\x7fFLA": 0}.get(packet[:4], 0)
                if start:
                    read_comments(packet[start:], notes)
                return
            packet = b""


def atoms(stream, start, end):
    at = start
    for _ in range(MAX_CHUNKS):
        if at + 8 > end:
            return
        stream.seek(at)
        head = take(stream, 8)
        size, name, skip = int.from_bytes(head[:4], "big"), head[4:], 8
        if size == 1:
            size, skip = int.from_bytes(take(stream, 8), "big"), 16
        elif size == 0:
            size = end - at
        if size < skip:
            return
        yield name, at + skip, min(at + size, end)
        at += size


def read_mp4(stream, notes):
    stream.seek(0, 2)
    place = (0, stream.tell())
    for step, skip in ((b"moov", 0), (b"udta", 0), (b"meta", 4), (b"ilst", 0)):
        found = next(((start + skip, end) for name, start, end in atoms(stream, *place) if name == step), None)
        if not found:
            return
        place = found
    for name, start, end in list(atoms(stream, *place)):
        for kind, inner, stop in list(atoms(stream, start, end)):
            if kind != b"data" or (name not in MP4 and name != b"covr"):
                continue
            stream.seek(inner + 8)
            data = take(stream, stop - inner - 8)
            if name == b"covr":
                notes.picture(data)
            else:
                notes.add(MP4[name], str(int.from_bytes(data, "big")) if name == b"tmpo" else data.decode(errors="ignore"))


READERS = {"mp3": read_id3, "aac": read_id3, "wav": read_chunks, "aif": read_chunks, "aiff": read_chunks, "flac": read_flac, "ogg": read_ogg, "opus": read_ogg, "m4a": read_mp4}


def read_notes(ext, stream):
    notes = Notes()
    if ext in READERS:
        with suppress(*UNREADABLE):
            READERS[ext](stream, notes)
    return notes


def genre_names(value):
    """"(17)Rock", "17" and "Rock; Blues" are all in use."""
    names = []
    for part in re.split(r"[;,]|\s/\s", re.sub(r"\((\d+)\)", r"\1;", value)):
        part = part.strip()
        if part.isdecimal():
            part = GENRES[int(part)] if int(part) < len(GENRES) else ""
        if part and part not in names:
            names.append(part)
    return names


def describe_sound(item, stream):
    """An empty note says that someone has looked."""
    item["sound"] = {}
    if stream is None:
        return
    notes = read_notes(item["ext"], stream)
    found = notes.fields
    if "genre" in found:
        found["genre"] = "; ".join(genre_names(found["genre"]))
    if "year" in found:
        year = re.search(r"\b(19|20)\d\d\b", found["year"])
        found["year"] = year[0] if year else ""
    if "key" in found:
        found["key"] = read_key(found["key"])
    if "bpm" in found:
        found["bpm"] = read_tempo(found["bpm"])
    item["sound"] = {**{field: found[field] for field in FIELDS if found.get(field)}, **({"art": True} if notes.pictures else {})}


def read_art(ext, stream):
    return read_notes(ext, stream).pictures[:1]
