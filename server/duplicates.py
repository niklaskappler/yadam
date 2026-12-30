"""Find loose files that are also inside an archive, and folders that are unpacked copies of one."""

from contextlib import suppress
from pathlib import PurePosixPath
from zipfile import BadZipFile
from zlib import crc32

from .archives import CHUNK, sha256_file

UNREADABLE = (OSError, BadZipFile, RuntimeError, NotImplementedError)


def needs_context(item):
    """The same license or readme can belong to several sources, so equal content alone does not make it a copy."""
    return item["group"] == "Documents" or item["rights"] or not item["size"]


def roots(path, inside):
    """Where a folder and an archive line up, from the closest folder upwards: "Mine/Leica/a.xmp" and "Pack/Leica/a.xmp" meet at "Mine"."""
    left, right = PurePosixPath(path).parts, PurePosixPath(inside).parts
    found = []
    while left and right and left[-1] == right[-1]:
        left, right = left[:-1], right[:-1]
        found.append(("/".join(left), "/".join(right)))
    return found


class Duplicates:
    def __init__(self, library):
        self.library = library
        self.contents = {}
        self.checksums = {}
        self.unpacked = set()

    def index(self, key, pack):
        """Archive directories list sizes and checksums, so only likely matches ever need to be read."""
        if key not in self.contents:
            contents = {}
            try:
                with self.library.contents(key, pack) as archive:
                    entries = archive.infolist()
            except UNREADABLE:
                return {}
            for item in pack["members"]:
                if not item.get("locked"):
                    info = entries[int(item["id"].partition("~")[2])]
                    contents.setdefault((info.file_size, info.CRC), []).append(item)
            self.contents[key] = contents
        hidden = pack.get("hidden", {})
        if not hidden:
            return self.contents[key]
        return {content: left for content, items in self.contents[key].items() if (left := [item for item in items if item["id"] not in hidden])}

    def forget(self, key):
        self.contents.pop(key, None)
        self.checksums.pop(key, None)
        self.unpacked = {entry for entry in self.unpacked if entry[0] != key}

    def archives(self):
        with self.library.lock:
            return [(key, pack) for key, pack in self.library.packs.items() if pack["members"] and not pack.get("trashed")]

    def same(self, key, item):
        with suppress(KeyError, *UNREADABLE), self.library.open(item["id"]) as stream:
            return sha256_file(stream) == key
        return False

    def twin(self, item, checksum, path):
        """The archived file that makes a new loose file redundant."""
        for key, pack in self.archives():
            for member in self.index(key, pack).get((item["size"], checksum), []):
                lined_up = {(key, *pair) for pair in roots(path, member["path"])}
                if needs_context(item) and not lined_up & self.unpacked:
                    continue
                if self.same(item["id"], member):
                    if not needs_context(item):
                        self.unpacked |= lined_up
                    return member["id"]
        return ""

    def checksum(self, key, pack):
        if key not in self.checksums:
            value = 0
            with self.library.original(key, pack).open("rb") as stream:
                for data in iter(lambda: stream.read(CHUNK), b""):
                    value = crc32(data, value)
            self.checksums[key] = value
        return self.checksums[key]

    def find(self):
        """Pairs of a loose source and the archive that holds most of its files."""
        indexes = {key: self.index(key, pack) for key, pack in self.archives()}
        sizes = {size for contents in indexes.values() for size, _ in contents}
        sources, rows = self.library.entries()
        loose = {}
        for source, key, pack, item, _ in rows:
            if not pack["members"]:
                loose.setdefault(source["id"], []).append((key, pack, item))
        result = []
        for source_id, files in loose.items():
            matches = {}
            for key, pack, item in files:
                if item["size"] not in sizes:
                    continue
                with suppress(OSError):
                    checksum = self.checksum(key, pack)
                    for archive_key, contents in indexes.items():
                        members = contents.get((item["size"], checksum), [])
                        if members:
                            matches.setdefault(archive_key, []).append((item, members))
            left = {item["id"] for _, _, item in files}
            # An archive that explains more of the folder goes first, and each file is matched once.
            for archive_key, found in sorted(matches.items(), key=lambda entry: -len(entry[1])):
                together = {pair for item, members in found if not needs_context(item)
                            for member in members for pair in roots(item["path"], member["path"])}
                pairs = []
                for item, members in found:
                    member = next((member for member in members if not needs_context(item)
                                   or together & set(roots(item["path"], member["path"]))), None)
                    if member and item["id"] in left:
                        left.remove(item["id"])
                        pairs.append((item, member))
                if pairs:
                    result.append({"source": sources[source_id], "archive": archive_key, "pairs": pairs, "total": len(files)})
        return result

    def report(self):
        with self.library.lock:
            packs = dict(self.library.packs)
        return [{"source": group["source"]["id"], "name": group["source"]["name"], "single": group["source"]["single"],
                 "archive": group["archive"], "archiveName": packs[group["archive"]].get("name") or packs[group["archive"]]["root"]["name"],
                 "archiveFile": packs[group["archive"]]["root"]["name"], "count": len(group["pairs"]), "total": group["total"],
                 "size": sum(item["size"] for item, _ in group["pairs"]),
                 "files": [{"id": item["id"], "path": item["path"], "match": member["path"]} for item, member in group["pairs"][:200]]}
                for group in sorted(self.find(), key=lambda group: -len(group["pairs"]))]

    def resolve(self, source_id):
        """Remove a source's loose copies. The archive must still hold the same content, which is checked again here."""
        removed, kept, largest = 0, [], ""
        for group in self.find():
            if group["source"]["id"] != source_id:
                continue
            largest = largest or group["archive"]
            for item, member in group["pairs"]:
                reason = "" if self.same(item["id"], member) else "The archived copy could not be verified."
                reason = reason or self.library.replace_loose(item["id"], member["id"])
                if reason:
                    kept.append({"path": item["path"], "reason": reason})
                else:
                    removed += 1
        if removed:
            self.library.replace_set(source_id, largest)
        return {"removed": removed, "kept": kept}
