"""What sounds are like: measured by a browser, noted in the file, suggested by names, or set by people."""

from base64 import b64decode
from functools import lru_cache
import re

from .audio import NOTES, read_key, read_tempo
from .background import Findings
from .fields import strings

PEAKS = 240
# Browsers unpack a sound to measure it. An hour of music then takes more than a gigabyte of memory.
MAX_SIZE = 200 * 1024 * 1024
MAX_COMPRESSED = 40 * 1024 * 1024
CATEGORIES = ("genre", "mood", "instrument", "theme")
FACETS = (*CATEGORIES, "tempo", "key", "length")
TEMPOS = (("Under 90 BPM", 0), ("90 to 119 BPM", 90), ("120 to 139 BPM", 120), ("140 BPM and up", 140))
LENGTHS = (("Under 10 seconds", 0), ("10 to 60 seconds", 10), ("1 to 5 minutes", 60), ("Over 5 minutes", 300))

# The words that suggest each entry. They are looked up in names, folders and notes.
WORDS = {
    "genre": {
        "Acoustic": "acoustic", "Ambient": "ambient|drone", "Ambience": "ambience|ambiance|atmo|atmos|atmosphere|room tone|field recording", "Blues": "blues", "Cinematic": "cinematic|film score|soundtrack|trailer|score",
        "Classical": "classical|orchestral|orchestra|symphony|baroque", "Country": "country|bluegrass", "Drum and Bass": "drum and bass|drum n bass|dnb|jungle", "Electronic": "electronic|electro|edm|synthwave|idm",
        "Folk": "folk|singer songwriter", "Funk": "funk|funky|disco", "Hip Hop": "hip hop|hiphop|trap|boom bap|rap|drill", "House": "house|deep house", "Indie": "indie|alternative", "Jazz": "jazz|swing|bebop",
        "Latin": "latin|bossa nova|bossa|salsa|reggaeton|samba", "Lofi": "lofi|lo fi|chillhop", "Metal": "metal", "Pop": "pop", "R&B": "rnb|r b|soul|neo soul", "Reggae": "reggae|dub|dancehall", "Rock": "rock|punk|grunge",
        "Sound effect": "sfx|sound effect|sound effects|fx|foley|whoosh|swoosh|riser|impact|explosion|glitch", "Techno": "techno|trance", "Voice": "voiceover|voice over|speech|podcast|interview|narration", "World": "world|ethnic|tribal",
    },
    "mood": {
        "Aggressive": "aggressive|angry|hard hitting", "Calm": "calm|peaceful|relaxed|relaxing|chill|soothing|gentle|mellow|soft", "Carefree": "carefree|laid back|easygoing", "Dark": "dark|ominous|sinister|scary|horror|creepy",
        "Dramatic": "dramatic|intense|tense|tension|suspense|suspenseful", "Dreamy": "dreamy|ethereal|floating", "Energetic": "energetic|upbeat|driving|energy|powerful", "Epic": "epic|heroic|triumphant|majestic",
        "Groovy": "groovy|grooving|groove", "Happy": "happy|cheerful|joyful|fun|sunny|positive", "Hopeful": "hopeful|uplifting|inspiring|inspirational|motivational", "Mysterious": "mysterious|mystery|eerie",
        "Playful": "playful|quirky|funny|comedy|bouncy", "Romantic": "romantic|love|sensual|sexy", "Sad": "sad|melancholic|melancholy|emotional|somber", "Serious": "serious",
    },
    "instrument": {
        "Acoustic Guitar": "acoustic guitar", "Electric Guitar": "electric guitar|distorted guitar", "Guitar": "guitar|guitars", "Bass": "bass|808|sub bass", "Bells": "bell|bells|chime|chimes|glockenspiel|marimba|vibraphone|xylophone",
        "Brass": "brass|horn|horns|trumpet|trombone|tuba", "Drums": "drum|drums|kick|snare|hihat|hi hat|hihats|breakbeat|cymbal|tom|toms", "Harmonica": "harmonica", "Harp": "harp", "Keys": "keys|keyboard|rhodes|electric piano|wurlitzer|clavinet",
        "Organ": "organ", "Percussion": "percussion|perc|shaker|conga|congas|bongo|bongos|tambourine|clap|claps|cowbell|timpani", "Piano": "piano", "Saxophone": "sax|saxophone", "Strings": "strings|violin|viola|cello|fiddle",
        "Synth": "synth|synths|synthesizer|pad|pads|arp|arpeggio|pluck", "Ukulele": "ukulele", "Vocals": "vocal|vocals|vox|choir|acapella|a cappella|singing", "Woodwinds": "flute|clarinet|oboe|bassoon|woodwind|woodwinds", "Whistle": "whistle|whistling",
    },
    "theme": {
        "Business": "business|corporate|office", "City": "city|urban|street|traffic|subway", "Education": "education|tutorial|explainer|documentary", "Fashion": "fashion|runway", "Food": "food|cooking|kitchen|restaurant",
        "Games": "game|games|gaming|8bit|8 bit|arcade|chiptune", "Holidays": "christmas|xmas|holiday|holidays|halloween|new year", "Interface": "ui|interface|notification|button|click|beep|alert", "Kids": "kids|children|childrens|toy",
        "Nature": "nature|forest|birds|bird|rain|ocean|wind|water|river|thunder|sea", "Party": "party|club|celebration", "Sport": "sport|sports|workout|fitness|action", "Summer": "summer|beach|tropical",
        "Technology": "technology|tech|futuristic|sci fi|scifi|space|robot", "Travel": "travel|road trip|roadtrip|adventure|vacation|vlog", "Wedding": "wedding",
    },
}
FINDERS = {category: [(name, re.compile(rf" (?:{words}) ")) for name, words in entries.items()] for category, entries in WORDS.items()}
KNOWN = {category: {name.casefold(): name for name in entries} for category, entries in WORDS.items()}
# A more exact name makes the general one superfluous.
COVERS = {"Acoustic Guitar": "Guitar", "Electric Guitar": "Guitar"}
NAME_TEMPO = re.compile(r"(?<![\d.])(\d{2,3}(?:[.,]\d)?)[ _-]?bpm(?![a-z])|(?<![a-z])bpm[ _-]?(\d{2,3})(?!\d)", re.I)
NAME_KEY = re.compile(r"(?:^|[ _\-\[(.])([A-G][#b]?)[ _-]?(min|minor|maj|major|m)(?=$|[ _\-\]).])")


def words_of(value):
    """Lowercase words with spaces around them. "RoadTrip_Guitar" is three words."""
    value = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)
    return " " + re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip() + " "


@lru_cache(maxsize=50000)
def suggest(value):
    found = {}
    words = words_of(value)
    for category, finders in FINDERS.items():
        # "Drum and bass" is a genre, not two instruments.
        inside = re.sub(r" (?:drum (?:and|n) bass|electric piano|room tone) ", " keys " if " electric piano " in words else " ", words) if category == "instrument" else words
        names = [name for name, finder in finders if finder.search(inside)]
        found[category] = tuple(name for name in names if not any(COVERS.get(other) == name for other in names))
    return found


@lru_cache(maxsize=50000)
def named(name):
    """Sample packs often write tempo and key into the name, as in "Pad_120bpm_Am.wav"."""
    stem = name.rpartition(".")[0] or name
    tempo = NAME_TEMPO.search(stem)
    key = NAME_KEY.search(stem)
    # "Am" is also a word, so a short form only counts next to a tempo.
    if key and key[2] == "m" and not tempo and "#" not in key[1]:
        key = None
    return read_tempo(tempo[1] or tempo[2]) if tempo else None, read_key(key[1] + " " + key[2]) if key else ""


def entries_of(category, values):
    """The usual spelling for what is known, and everything else as it was written."""
    return list(dict.fromkeys(KNOWN[category].get(value.casefold(), value) for value in values))


class Sounds(Findings):
    name = "sounds"
    version = 1
    batch = 1
    # The app may be open in several windows, and any of them can close.
    lease = 180

    def concerns(self, item):
        return item["preview"] == "audio" and not item.get("locked") and item["size"] <= (MAX_SIZE if item["ext"] in {"wav", "flac"} else MAX_COMPRESSED)

    def give_up(self, asset_id):
        """Closing a window says nothing about the file, so it gets another chance after the next start."""

    def store(self, asset_id, fields):
        _, _, item = self.library.get(asset_id)
        if not self.concerns(item):
            raise ValueError("This is not a sound.")
        look = {"failed": True}
        if not fields.get("failed"):
            duration, loudness, bpm, key, peaks = (fields.get(name) for name in ("duration", "loudness", "bpm", "key", "peaks"))
            def number(value, low, high):
                return isinstance(value, int | float) and not isinstance(value, bool) and low <= value <= high
            if (not number(duration, 0, 1e6) or not (loudness is None or number(loudness, -200, 100)) or not (bpm is None or number(bpm, 20, 400))
                    or not (key is None or isinstance(key, str) and read_key(key) == key) or not isinstance(peaks, str) or len(b64decode(peaks, validate=True)) != PEAKS):
                raise ValueError("Invalid description of a sound.")
            look = {"duration": duration, "loudness": loudness, "bpm": bpm, "key": key, "peaks": peaks}
        self.keep(asset_id, look)

    def details(self, pack, item):
        """Everything about a sound. What people set comes first, then the notes in the file, its name, and what was measured."""
        noted = item.get("sound", {})
        look = self.looks.get(item["id"], {})
        chosen = pack.get("sounds", {}).get(item["id"], {})
        place = pack["origins"][0] if not pack["members"] else item["path"]
        hints = suggest(" / ".join([place.rpartition(".")[0], item["name"].rpartition(".")[0], *(noted.get(field, "") for field in ("title", "album", "genre", "mood", "instrument", "comment"))]))
        name_bpm, name_key = named(item["name"])
        given_bpm, given_key = chosen.get("bpm") or noted.get("bpm") or name_bpm, chosen.get("key") or noted.get("key") or name_key
        result = {field: noted.get(field, "") for field in ("title", "artist", "album", "year")}
        for category in CATEGORIES:
            written = [value.strip() for value in noted.get(category, "").split(";") if value.strip() and not suggest(value)[category]]
            result[category] = chosen[category] if category in chosen else entries_of(category, [*hints[category], *written])
        return {**result, "bpm": given_bpm or look.get("bpm"), "key": given_key or look.get("key") or "",
                "measured": [field for field, given in (("bpm", given_bpm), ("key", given_key)) if not given and look.get(field)],
                "duration": look.get("duration"), "loudness": look.get("loudness"), "peaks": look.get("peaks", ""), "art": bool(noted.get("art"))}

    @staticmethod
    def facets(details):
        """What a sound can be found by."""
        def step(steps, value):
            return [] if value is None else [[name for name, least in steps if value >= least][-1]]
        return {**{category: details[category] for category in CATEGORIES}, "tempo": step(TEMPOS, details["bpm"]),
                "key": [details["key"]] if details["key"] else [], "length": step(LENGTHS, details["duration"])}

    @staticmethod
    def order(facet, names):
        """Tempo, key and length have an order of their own."""
        fixed = {"tempo": [name for name, _ in TEMPOS], "length": [name for name, _ in LENGTHS], "key": [f"{note} {mode}" for note in NOTES for mode in ("major", "minor")]}
        return sorted(names, key=(lambda name: fixed[facet].index(name)) if facet in fixed else str.casefold)

    def edit(self, asset_id, fields):
        """Set what is given. An empty tempo or key returns to what was found."""
        key, pack, item = self.library.get(asset_id)
        if item["group"] != "Audio":
            raise ValueError("This is not a sound.")
        changes = {category: entries_of(category, strings(fields, category)) for category in CATEGORIES if category in fields}
        if "bpm" in fields:
            changes["bpm"] = read_tempo(fields["bpm"]) if str(fields["bpm"]).strip() else None
            if str(fields["bpm"]).strip() and not changes["bpm"]:
                raise ValueError("Enter a tempo between 20 and 400 BPM.")
        if "key" in fields:
            changes["key"] = read_key(str(fields["key"]))
            if str(fields["key"]).strip() and not changes["key"]:
                raise ValueError("Enter a key such as A minor, F# or Bbm.")
        with self.library.lock:
            pack = self.library.packs[key]
            known = pack.get("sounds", {})
            self.library.save(key, {**pack, "sounds": {**known, asset_id: {**known.get(asset_id, {}), **changes}}})

    def add_entries(self, rows, fields):
        """Add categories to many sounds, and keep what they have."""
        added = {category: strings(fields, category) for category in CATEGORIES if fields.get(category)}
        if not added:
            return
        for _, _, pack, item, _ in rows:
            if item["group"] == "Audio":
                own = self.details(pack, item)
                self.edit(item["id"], {category: [*own[category], *values] for category, values in added.items()})
