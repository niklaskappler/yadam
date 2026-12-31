"""3D models: which files belong to one, and what a browser found out about it."""

from base64 import b64decode
from contextlib import suppress
from math import isfinite
import re

from .background import Findings
from .files import write_bytes
from .trash import is_hidden

SHOWN = {"glb", "gltf", "obj", "fbx", "stl", "ply", "3mf", "dae", "usdz", "usd", "usda", "usdc", "3ds"}
# Larger ones open when someone asks for them, but are not drawn in the background.
MAX_SIZE = 60 * 1024 * 1024
MAX_PICTURE = 2 * 1024 * 1024
MAX_PARTS = 5000
MAX_COVERS = 4
PICTURE = re.compile(r"(preview|render|screenshot|thumb|cover)", re.I)
# Materials, geometry and textures that models keep in files of their own.
PARTS = {"mtl", "bin", "jpg", "jpeg", "png", "webp", "gif", "bmp", "tga", "dds", "tif", "tiff", "avif", "usd", "usda", "usdc"}
COUNTS = ("triangles", "vertices", "materials", "animations")


class Models(Findings):
    name = "models"
    version = 1
    batch = 1
    # Any window of the app can draw them, and any of them can close.
    lease = 180

    def concerns(self, item):
        return item["preview"] == "model" and not item.get("locked") and 0 < item["size"] <= MAX_SIZE

    def give_up(self, asset_id):
        """Closing a window says nothing about the file, so it gets another chance after the next start."""

    def path(self, asset_id):
        key, _, member = asset_id.partition("~")
        return self.library.directory(key) / "small" / f"{member or 'root'}.webp"

    def picture(self, asset_id):
        if self.looks.get(asset_id, {}).get("small"):
            with suppress(OSError):
                return self.path(asset_id).read_bytes()
        raise KeyError(asset_id)

    def facts(self, asset_id):
        look = self.looks.get(asset_id, {})
        return {field: look[field] for field in (*COUNTS, "size")} if "size" in look else None

    def store(self, asset_id, fields):
        _, _, item = self.library.get(asset_id)
        if not self.concerns(item):
            raise ValueError("This is not a 3D model.")
        look = {"failed": True}
        if not fields.get("failed"):
            size, picture = fields.get("size"), fields.get("thumbnail")
            if (not all(type(fields.get(field)) is int and fields[field] >= 0 for field in COUNTS) or not isinstance(size, list) or len(size) != 3
                    or not all(isinstance(edge, int | float) and not isinstance(edge, bool) and isfinite(edge) and edge >= 0 for edge in size)
                    or not isinstance(picture, str) or len(picture) > MAX_PICTURE):
                raise ValueError("Invalid description of a 3D model.")
            data = b64decode(picture, validate=True)
            # Safari cannot write WebP.
            if not data.startswith((b"RIFF", b"\x89PNG\r\n\x1a\n")):
                raise ValueError("Invalid picture of a 3D model.")
            write_bytes(self.path(asset_id), data)
            look = {**{field: fields[field] for field in COUNTS}, "size": size, "small": True}
        self.keep(asset_id, look)

    def describe(self, asset_id):
        """The file, and everything it was added with that it may refer to by path."""
        key, pack, item = self.library.get(asset_id)
        if item["preview"] != "model" or item.get("locked"):
            raise KeyError(asset_id)
        if pack["members"]:
            own, files = item["path"], [(member["path"], member) for member in pack["members"]]
        else:
            own = pack["origins"][0]
            folder, slash, _ = own.partition("/")
            with self.library.lock:
                packs = list(self.library.packs.values())
            files = [(origin, other["root"]) for other in packs if slash and not other["members"] and not other.get("trashed")
                     for origin in other["origins"] if origin.startswith(folder + "/")]
        parts = [{"path": path, "id": part["id"], "preview": part["preview"]} for path, part in files
                 if part["ext"] in PARTS and part["id"] != asset_id and not part.get("locked")]
        return {"id": asset_id, "ext": item["ext"], "path": own, "size": item["size"], "parts": parts[:MAX_PARTS]}


def describe_models(source_id, models, pack):
    """The card of an archive with several models. Without drawn ones, a picture of the author stands for all."""
    covers = [model["id"] for model in models if model.get("drawn")][:MAX_COVERS]
    covers = covers or [item["id"] for item in pack["members"] if item["preview"] == "image" and not item.get("locked") and not is_hidden(pack, item["id"])
                        and PICTURE.search(item["name"])][:1]
    return {"id": source_id, "count": len(models), "covers": covers}
