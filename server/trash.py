"""The trash. Files stay on disk until someone empties it. Files inside an archive are only hidden, because originals never change."""

from contextlib import suppress
from datetime import datetime, timezone
import shutil

from .archives import sha256_file
from .fields import strings
from .selection import selected


def is_hidden(pack, asset_id):
    return bool(pack.get("trashed")) or asset_id in pack.get("hidden", {})


class Trash:
    def __init__(self, library):
        self.library = library

    def proof_for(self, key):
        """The name of a source that uses this file as proof of its rights. Call it while holding the lock."""
        return next((pack.get("name") or pack["root"]["name"] for other, pack in self.library.packs.items()
                     if other != key and key in pack.get("documents", [])), "")

    def move(self, fields):
        """Answers with what was moved, so that it can be undone."""
        library = self.library
        now = datetime.now(timezone.utc).isoformat()
        chosen = {}
        for _, key, _, item, _ in selected(library, fields):
            chosen.setdefault(key, []).append(item)
        moved, kept = [], []
        for key, items in chosen.items():
            with library.lock:
                pack = library.packs.get(key)
                if not pack or pack.get("trashed"):
                    continue
                ids = [item["id"] for item in items]
                hidden = pack.get("hidden", {})
                if any(member["id"] not in hidden and member["id"] not in ids for member in pack["members"]):
                    library.save(key, {**pack, "hidden": {**hidden, **dict.fromkeys(ids, now)}})
                    moved.extend(ids)
                elif proof := self.proof_for(key):
                    kept.append({"path": pack["root"]["name"], "reason": f"It is linked as proof of rights for {proof}."})
                    continue
                else:
                    library.save(key, {**pack, "trashed": now})
                    moved.append(key)
            library.extract(key)
        return {"items": moved, "kept": kept}

    def restore(self, fields):
        ids = strings(fields, "items")
        restored = 0
        for key in dict.fromkeys(asset_id.partition("~")[0] for asset_id in ids):
            with self.library.lock:
                pack = self.library.packs.get(key)
                if not pack:
                    continue
                hidden = pack.get("hidden", {})
                left = {asset_id: when for asset_id, when in hidden.items() if asset_id not in ids}
                back = {**pack, "hidden": left}
                if key in ids and back.pop("trashed", None):
                    restored += 1
                restored += len(hidden) - len(left)
                if back == {"hidden": {}, **pack}:
                    continue
                self.library.save(key, back)
            self.library.extract(key)
        return {"restored": restored}

    def packs(self):
        with self.library.lock:
            return list(self.library.packs.items())

    def count(self):
        return sum(1 if pack.get("trashed") else len(pack.get("hidden", {})) for _, pack in self.packs())

    def report(self):
        items = []
        for key, pack in self.packs():
            name = pack.get("name") or pack["root"]["name"]
            if pack.get("trashed"):
                items.append({**self.brief(pack["root"]), "trashed": pack["trashed"], "files": max(1, len(pack["members"])),
                              "archive": "", "place": pack["origins"][0]})
                continue
            hidden = pack.get("hidden", {})
            items.extend({**self.brief(member), "trashed": hidden[member["id"]], "files": 1, "archive": name, "place": member["path"]}
                         for member in pack["members"] if member["id"] in hidden)
        return sorted(items, key=lambda item: (item["trashed"], item["id"]), reverse=True)

    @staticmethod
    def brief(item):
        return {field: item[field] for field in ("id", "name", "ext", "group", "size", "preview")}

    def empty(self, key=""):
        """Delete for good: one entry, or everything. Hidden files stay hidden, since their archive is kept."""
        deleted, freed, kept = 0, 0, []
        for candidate, pack in self.packs():
            if pack.get("trashed") and key in {"", candidate}:
                reason = self.delete(candidate, pack)
                if reason:
                    kept.append({"path": pack["root"]["name"], "reason": reason})
                else:
                    deleted += 1
                    freed += pack["root"]["size"]
        return {"deleted": deleted, "freed": freed, "kept": kept}

    def delete(self, key, pack):
        """Returns why it has to stay, if it does."""
        library = self.library
        base = library.archive / "Files"
        files = [library.archive / path for path in pack.get("placements", {}).values()]
        if not files or not all(path.resolve().is_relative_to(base) for path in files):
            return "It is stored in the layout of an earlier version."
        # Reading large files takes a while, so this happens before anything has to wait for the lock.
        for path in files:
            if path.is_file():
                with path.open("rb") as stream:
                    if sha256_file(stream) != key:
                        return f"{path.relative_to(library.archive)} was changed outside Yadam."
        with library.extract_lock, library.lock:
            current = library.packs.get(key)
            if not current or not current.get("trashed"):
                return "It was restored in the meantime."
            if current.get("placements") != pack.get("placements"):
                return "It was added again in the meantime."
            if proof := self.proof_for(key):
                return f"It is linked as proof of rights for {proof}."
            for path in files:
                path.unlink(missing_ok=True)
            # The record goes last. If something fails before, the entry is still in the trash.
            shutil.rmtree(library.directory(key))
            del library.packs[key]
            library.duplicates.forget(key)
            gone = {key, "set:" + key, *(member["id"] for member in pack["members"])}
            if any(gone & set(entry["items"]) for entry in library.collections.values()):
                library.save_collections({name: {**entry, "items": [item for item in entry["items"] if item not in gone]}
                                          for name, entry in library.collections.items()})
            for folder in [library.directory(key).parent, *(parent for path in files for parent in path.parents if parent.is_relative_to(base))]:
                # Only empty folders can be removed this way.
                if folder != base:
                    with suppress(OSError):
                        folder.rmdir()
        return ""
