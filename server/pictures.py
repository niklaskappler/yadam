"""Small previews, and what pictures look like: their colors and layout. A separate process makes them, and all can be made again."""

from base64 import b64decode
from contextlib import suppress
from math import dist

from .background import Findings
from .files import write_bytes

COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "brown", "black", "gray", "white")
MIN_SHARE = .1
LAYOUT = 192
# In sample photos, one scene in different styles stayed below 400. Different scenes started at about 700.
MAX_DISTANCE = 600


def is_picture(item):
    return item["preview"] == "image" and not item.get("locked")


class Pictures(Findings):
    name = "pictures"

    def concerns(self, item):
        return is_picture(item)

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
        self.keep(asset_id, look)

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
