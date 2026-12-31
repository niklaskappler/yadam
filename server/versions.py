"""Versions of the same file, such as logo_v1 and logo_v2. Yadam sees them by name, and people can add or separate them."""

import json
import re
from uuid import uuid4

from .files import write_json
from .presets import natural
from .selection import selected

NAME = re.compile(r"(?P<base>.*?)[ ._-]*(?:\b|(?<=[_\d]))v(?:er(?:sion)?)?[ ._-]?(?P<number>\d+(?:[._]\d+)*)\Z", re.I)
# Styles of a font and presets of a pack belong together in another way.
APART = {"Fonts", "Presets"}


def split_name(name):
    """The name without its version, and the version as numbers. Without a version it comes before all others."""
    stem = name.rpartition(".")[0] or name
    match = NAME.fullmatch(stem)
    if match and match["base"]:
        return match["base"].casefold(), tuple(int(part) for part in re.split(r"[._]", match["number"]))
    return stem.casefold(), ()


class Versions:
    def __init__(self, library):
        self.library = library
        self.file = library.archive / ".yadam" / "versions.json"
        saved = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        self.groups = saved.get("groups", {})
        self.separate = saved.get("separate", [])

    def save(self, groups, separate):
        groups = {key: ids for key, ids in groups.items() if len(ids) > 1}
        write_json(self.file, {"groups": groups, "separate": separate})
        self.groups, self.separate = groups, separate

    def find(self, rows):
        """For every file with versions: all of them, the newest first."""
        present = {item["id"] for *_, item, _ in rows}
        taken = {asset_id for ids in self.groups.values() for asset_id in ids}
        apart = taken | set(self.separate)
        named = {}
        for source, _, _, item, _ in rows:
            if item["group"] in APART or item["id"] in apart:
                continue
            base, number = split_name(item["name"])
            place = item["path"].rpartition("/")[0]
            named.setdefault((source["id"], place, base, item["ext"]), []).append((number, natural(item["name"]), item["id"]))
        # Two files with the same name in one folder are not versions. At least one has to say which it is.
        found = [[asset_id for *_, asset_id in sorted(entries, reverse=True)] for entries in named.values()
                 if len(entries) > 1 and any(number for number, *_ in entries)]
        found += [ids for group in self.groups.values() if len(ids := [asset_id for asset_id in reversed(group) if asset_id in present]) > 1]
        return {asset_id: ids for ids in found for asset_id in ids}

    def join(self, fields):
        """Keep the selected files as versions of one another. Named versions go by number, others by the date they were added."""
        rows = selected(self.library, fields)
        if any(item["group"] in APART for *_, item, _ in rows):
            raise ValueError("Fonts and presets are already grouped. Choose other files.")
        every = self.library.entries()[1]
        known = self.find(every)
        ids = {asset_id for *_, item, _ in rows for asset_id in known.get(item["id"], [item["id"]])}
        if len(ids) < 2:
            raise ValueError("Select at least two files.")
        order = sorted((split_name(item["name"])[1], pack.get("added", ""), natural(item["name"]), item["id"]) for _, _, pack, item, _ in every if item["id"] in ids)
        with self.library.lock:
            self.save({**self.without(ids), uuid4().hex: [asset_id for *_, asset_id in order]}, [asset_id for asset_id in self.separate if asset_id not in ids])
        return {"versions": len(ids)}

    def split(self, fields):
        """Show the files of a group on their own again."""
        rows = selected(self.library, fields)
        known = self.find(self.library.entries()[1])
        ids = {asset_id for *_, item, _ in rows for asset_id in known.get(item["id"], [])}
        with self.library.lock:
            self.save(self.without(ids), sorted({*self.separate, *ids}))
        return {"versions": len(ids)}

    def without(self, ids):
        return {key: [asset_id for asset_id in group if asset_id not in ids] for key, group in self.groups.items()}

    def replace(self, before, after):
        """Call it while holding the lock."""
        if before in self.separate or any(before in group for group in self.groups.values()):
            self.save({key: list(dict.fromkeys(after if asset_id == before else asset_id for asset_id in group)) for key, group in self.groups.items()},
                      [after if asset_id == before else asset_id for asset_id in self.separate])
