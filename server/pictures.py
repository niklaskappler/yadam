"""Small previews, and what pictures look like: their colors and layout. A separate process makes them, and all can be made again."""

from base64 import b64decode
from contextlib import suppress
import json
from math import dist
from threading import Lock
import time

from .files import write_bytes, write_json

COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "brown", "black", "gray", "white")
# Raise this when the worker changes how it describes pictures, and they are all described again.
VERSION = 1
BATCH = 8
ATTEMPTS = 2
SAVE_EVERY = 10
MIN_SHARE = .1
LAYOUT = 192
# In sample photos, one scene in different styles stayed below 400. Different scenes started at about 700.
MAX_DISTANCE = 600


def is_picture(item):
    return item["preview"] == "image" and not item.get("locked")


class Pictures:
    def __init__(self, library):
        self.library = library
        self.file = library.archive / ".yadam" / "pictures.json"
        self.looks = {}
        with suppress(OSError, ValueError, AttributeError):
            saved = json.loads(self.file.read_text(encoding="utf-8"))
            if saved.get("version") == VERSION:
                self.looks = saved["looks"]
        self.lock = Lock()
        self.wanted = {}
        self.attempts = {}
        self.complete = None
        self.saved = time.monotonic()
        self.changed = False

    def path(self, asset_id):
        key, _, member = asset_id.partition("~")
        return self.library.directory(key) / "small" / f"{member or 'root'}.webp"

    def small(self, asset_id):
        """The small preview, or None. What someone is looking at right now is made first."""
        path = self.path(asset_id)
        with suppress(OSError):
            return path.read_bytes()
        look = self.looks.get(asset_id)
        if look is None or look.get("small"):
            with self.lock:
                self.wanted[asset_id] = True
        return None

    def next(self):
        """What the worker should do now."""
        revision = self.library.revision
        with self.lock:
            wanted, self.wanted = list(self.wanted), {}
        if not wanted and self.complete == revision:
            self.save()
            return []
        pictures = {item["id"]: True for *_, item, _ in self.library.entries()[1] if is_picture(item)}
        # The latest request is what is on the screen.
        first = [asset_id for asset_id in reversed(wanted) if asset_id in pictures]
        found = []
        for asset_id in dict.fromkeys([*first, *(asset_id for asset_id in pictures if asset_id not in self.looks)]):
            if len(found) == BATCH:
                break
            self.attempts[asset_id] = self.attempts.get(asset_id, 0) + 1
            if self.attempts[asset_id] > ATTEMPTS:
                # The worker never answered, so this picture probably stopped it.
                self.looks[asset_id] = {"failed": True}
                self.changed = True
                continue
            found.append(asset_id)
        if not found:
            self.complete = revision
        return found

    def store(self, asset_id, fields):
        self.library.get(asset_id)
        look = {"failed": True}
        if not fields.get("failed"):
            colors, layout, small = fields["colors"], fields["layout"], fields.get("thumbnail")
            if (not isinstance(colors, dict) or not all(name in COLORS and isinstance(share, int | float) for name, share in colors.items())
                    or len(b64decode(layout, validate=True)) != LAYOUT):
                raise ValueError("Invalid description of a picture.")
            look = {"colors": colors, "layout": layout}
            if small:
                write_bytes(self.path(asset_id), b64decode(small, validate=True))
                look["small"] = True
        with self.lock:
            self.looks[asset_id] = look
            self.attempts.pop(asset_id, None)
            self.changed = True
        if time.monotonic() - self.saved > SAVE_EVERY:
            self.save()

    def save(self):
        if not self.changed:
            return
        with self.library.lock:
            keys = set(self.library.packs)
        with self.lock:
            self.looks = {asset_id: look for asset_id, look in self.looks.items() if asset_id.partition("~")[0] in keys}
            write_json(self.file, {"version": VERSION, "looks": self.looks})
            self.changed = False
            self.saved = time.monotonic()

    def colors(self, asset_id):
        """The main colors of a picture, and how much of it they cover."""
        return {name: share for name, share in self.looks.get(asset_id, {}).get("colors", {}).items() if share >= MIN_SHARE}

    def similar(self, asset_id):
        """Pictures with similar colors in similar places, with their distance."""
        own = self.looks.get(asset_id, {}).get("layout")
        if not own:
            return {}
        own = b64decode(own)
        distances = {other: dist(own, b64decode(look["layout"])) for other, look in list(self.looks.items()) if "layout" in look}
        return {other: distance for other, distance in distances.items() if distance <= MAX_DISTANCE}
