from base64 import b64encode
import io
import struct
from unittest.mock import patch

from server.audio import describe_sound, read_art, read_key
from server.library import Library
from server.selection import change
from server.sounds import named, suggest
from support import LibraryCase

PNG = b"\x89PNG\r\n\x1a\n" + b"cover"
PEAKS = b64encode(bytes(240)).decode()


def measured(**changes):
    return {"duration": 12.5, "loudness": -14.2, "bpm": 100, "key": "C major", "peaks": PEAKS, **changes}


def id3(*, cover=True, **texts):
    frames = [(name.encode(), b"\3" + value.encode()) for name, value in texts.items()]
    if cover:
        frames.append((b"APIC", b"\0image/png\0\3\0" + PNG))
    body = b"".join(name + struct.pack(">I", len(data)) + b"\0\0" + data for name, data in frames)
    size = len(body)
    return b"ID3\3\0\0" + bytes([size >> 21 & 127, size >> 14 & 127, size >> 7 & 127, size & 127]) + body


def chunk(name, data, order="<"):
    return name + struct.pack(order + "I", len(data)) + data + bytes(len(data) % 2)


def wav(*chunks):
    return chunk(b"RIFF", b"WAVE" + b"".join(chunks))


def comments(*entries):
    return struct.pack("<II", 0, len(entries)) + b"".join(struct.pack("<I", len(entry.encode())) + entry.encode() for entry in entries)


def atom(name, *parts):
    return struct.pack(">I4s", 8 + sum(map(len, parts)), name) + b"".join(parts)


def read(ext, data):
    item = {"ext": ext}
    describe_sound(item, io.BytesIO(data))
    return item["sound"]


class NotesTest(LibraryCase):
    def test_mp3_files_tell_title_tempo_key_and_cover(self):
        data = id3(TIT2="Honey Baby", TPE1="Someone", TCON="(8)", TBPM="119", TKEY="F#m", TYER="2021-05-01")
        self.assertEqual(read("mp3", data), {"title": "Honey Baby", "artist": "Someone", "genre": "Jazz", "bpm": 119.0, "key": "F# minor", "year": "2021", "art": True})
        self.assertEqual(read_art("mp3", io.BytesIO(data)), [PNG])

    def test_wav_and_aiff_files_are_read(self):
        info = b"INFO" + chunk(b"INAM", b"Pad\0") + chunk(b"IGNR", b"Ambient")
        acid = struct.pack("<IHHfIHHf", 0, 60, 0, 0, 8, 4, 4, 127.5)
        self.assertEqual(read("wav", wav(chunk(b"data", bytes(9)), chunk(b"LIST", info), chunk(b"acid", acid))), {"title": "Pad", "genre": "Ambient", "bpm": 127.5})
        # A single hit has no tempo, even if one is noted.
        self.assertEqual(read("wav", wav(chunk(b"acid", b"\1" + acid[1:]))), {})
        self.assertEqual(read("aiff", chunk(b"FORM", b"AIFF" + chunk(b"NAME", b"Hit", ">") + chunk(b"ID3 ", id3(cover=False, TBPM="90"), ">"), ">")), {"title": "Hit", "bpm": 90.0})

    def test_flac_ogg_and_mp4_files_are_read(self):
        notes = comments("TITLE=Rain", "genre=Ambient", "GENRE=Field", "INITIALKEY=8A")
        expected = {"title": "Rain", "genre": "Ambient; Field", "key": "A minor"}
        self.assertEqual(read("flac", b"fLaC\x84" + len(notes).to_bytes(3, "big") + notes), expected)
        packets = [b"\x01vorbis", b"\x03vorbis" + notes + bytes(300)]
        sizes = b"".join(b"\xff" * (len(packet) // 255) + bytes([len(packet) % 255]) for packet in packets)
        self.assertEqual(read("ogg", b"OggS" + bytes(22) + bytes([len(sizes)]) + sizes + b"".join(packets)), expected)
        data = lambda value: atom(b"data", bytes(8), value)
        ilst = atom(b"ilst", atom(b"\xa9nam", data(b"Song")), atom(b"tmpo", data(b"\0\x78")), atom(b"covr", data(PNG)))
        self.assertEqual(read("m4a", atom(b"ftyp", b"M4A ") + atom(b"moov", atom(b"udta", atom(b"meta", bytes(4), ilst)))), {"title": "Song", "bpm": 120.0, "art": True})

    def test_broken_files_are_described_as_empty(self):
        whole = {"mp3": id3(TIT2="Name"), "wav": wav(chunk(b"LIST", b"INFO" + chunk(b"INAM", b"Name"))), "flac": b"fLaC\x84\0\0\x40" + comments("TITLE=x"),
                 "ogg": b"OggS" + bytes(22) + b"\2\7\xff", "m4a": atom(b"moov", atom(b"udta", bytes(5)))}
        for ext, data in whole.items():
            for end in range(len(data)):
                self.assertIsInstance(read(ext, data[:end]), dict)

    def test_keys_have_one_spelling(self):
        spellings = {"Am": "A minor", "8A": "A minor", "8B": "C major", "2A": "D# minor", "Bbmin": "A# minor", "g♭ major": "F# major", "C": "C major", "Dm": "D minor", "H": "", "Amazing": ""}
        self.assertEqual({value: read_key(value) for value in spellings}, spellings)


class SoundsTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self.sounds = self.library.sounds

    def names(self, **query):
        return [item["name"] for item in self.library.browse({key: [value] for key, value in query.items()})["items"]]

    def sound(self, asset_id):
        return self.library.detail(asset_id)["sound"]

    def test_names_suggest_categories_tempo_and_key(self):
        self.assertEqual(suggest("Ambience, Office, Designed, Busy Office"), {"genre": ("Ambience",), "mood": (), "instrument": (), "theme": ("Business",)})
        self.assertEqual(suggest("Drum and Bass/ElectricGuitar_Dark"), {"genre": ("Drum and Bass",), "mood": ("Dark",), "instrument": ("Electric Guitar",), "theme": ()})
        self.assertEqual(suggest("Popcorn Barking")["genre"], ())
        spellings = {"Pad_120bpm_Am.wav": (120, "A minor"), "BPM 95 Cmaj.wav": (95, "C major"), "Loop F#m.wav": (None, "F# minor"), "Here I Am.mp3": (None, ""), "track 1200.mp3": (None, "")}
        self.assertEqual({name: named(name) for name in spellings}, spellings)

    def test_people_come_before_the_file_its_name_and_measurements(self):
        key, _ = self.add(id3(TKEY="Am"), "Loop 128bpm.mp3")
        self.sounds.store(key, measured(bpm=64))
        self.assertEqual([self.sound(key)[field] for field in ("bpm", "key", "measured")], [128, "A minor", []])
        self.sounds.edit(key, {"bpm": "90,5", "key": "Dm", "genre": ["jazz", "Own"]})
        self.assertEqual([self.sound(key)[field] for field in ("bpm", "key", "genre")], [90.5, "D minor", ["Jazz", "Own"]])
        self.sounds.edit(key, {"bpm": "", "key": ""})
        self.assertEqual([self.sound(key)[field] for field in ("bpm", "key", "genre")], [128, "A minor", ["Jazz", "Own"]])
        for wrong in ({"bpm": "fast"}, {"key": "H"}, {"genre": "Jazz"}):
            with self.assertRaises(ValueError):
                self.sounds.edit(key, wrong)
        plain, _ = self.add(b"x", "plain.mp3")
        self.sounds.store(plain, measured())
        self.assertEqual(self.sound(plain)["measured"], ["bpm", "key"])

    def test_sounds_are_found_by_their_facets(self):
        jazz, _ = self.add(b"1", "Jazz Piano 80bpm.mp3")
        self.add(b"2", "Dark Techno 130bpm.mp3")
        self.sounds.store(jazz, measured())
        self.assertEqual(self.names(genre="Jazz"), ["Jazz Piano 80bpm.mp3"])
        self.assertEqual(self.names(tempo="120 to 139 BPM"), ["Dark Techno 130bpm.mp3"])
        self.assertEqual(self.names(length="10 to 60 seconds", key="C major", instrument="Piano"), ["Jazz Piano 80bpm.mp3"])
        self.assertEqual(self.names(genre="Jazz", mood="Dark"), [])
        facets = self.library.browse({"genre": ["Jazz"]})["sounds"]
        self.assertEqual((facets["genre"], facets["mood"]), ({"Jazz": 1, "Techno": 1}, {}))
        self.assertEqual(self.names(q="techno"), ["Dark Techno 130bpm.mp3"])

    def test_one_window_gets_a_sound_at_a_time_and_a_closed_one_loses_it(self):
        self.add(b"text", "notes.txt")
        keys = [self.add(name.encode(), name + ".mp3")[0] for name in ("one", "two")]
        with patch("server.background.time.monotonic", return_value=1000) as clock:
            first, second = self.sounds.next(), self.sounds.next()
            self.assertEqual(sorted(first + second), sorted(keys))
            self.assertEqual(self.sounds.next(), [])
            self.sounds.store(first[0], measured())
            clock.return_value = 1000 + self.sounds.lease
            self.assertEqual(self.sounds.next(), second)
            clock.return_value += self.sounds.lease
            self.assertEqual(self.sounds.next(), [])
        self.assertNotIn(second[0], self.sounds.looks)
        self.sounds.save()
        library = Library(self.library.archive, self.library.inbox)
        self.assertEqual(library.detail(first[0])["sound"]["loudness"], -14.2)
        self.assertEqual(library.sounds.next(), second)

    def test_only_valid_measurements_of_sounds_are_kept(self):
        key, _ = self.add(b"1", "one.mp3")
        for wrong in ({"duration": "1"}, {"loudness": float("nan")}, {"bpm": 5000}, {"key": "Am"}, {"peaks": "AAAA"}, {"peaks": None}):
            with self.assertRaises(ValueError):
                self.sounds.store(key, measured(**wrong))
        image, _ = self.add(b"2", "two.jpg")
        with self.assertRaises(ValueError):
            self.sounds.store(image, measured())

    def test_many_sounds_get_categories_and_keep_their_own(self):
        keys = [self.add(name.encode(), name + ".mp3")[0] for name in ("Jazz", "Rock")]
        image, _ = self.add(b"i", "a.jpg")
        change(self.library, {"items": [*keys, image], "sound": {"genre": ["Live"], "mood": [], "instrument": [], "theme": []}})
        self.assertEqual([self.sound(key)["genre"] for key in keys], [["Jazz", "Live"], ["Rock", "Live"]])

    def test_sounds_in_archives_and_from_earlier_versions_are_read(self):
        packed, _ = self.add_zip("Pack.zip", {"Drums/a.mp3": id3(TIT2="Kick"), "b.txt": "b"})
        sound = self.sound(packed + "~0")
        self.assertEqual((sound["title"], sound["instrument"], sound["art"]), ("Kick", ["Drums"], True))
        self.assertEqual(self.library.cover(packed + "~0"), PNG)
        with self.library.lock:
            pack = self.library.packs[packed]
            for item in pack["members"]:
                item.pop("sound", None)
            self.library.save(packed, pack)
        library = Library(self.library.archive, self.library.inbox)
        library.prepare_contents(packed, library.packs[packed])
        self.assertEqual(library.detail(packed + "~0")["sound"]["title"], "Kick")
