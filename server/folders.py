"""The library as it is on disk, for the Files page: what is in a folder, and what people may do with it."""

from contextlib import suppress
import os
from pathlib import PurePosixPath
from unicodedata import normalize

from .formats import GROUP_ORDER, import_path
from .layout import KINDS, OLD_RAW, OLD_UNPACKED, RAW, UNPACKED
from .presets import natural

PAGE_SIZE = 96
SAMPLES = 4
SORTS = {
    "name": lambda item: (),
    "type": lambda item: natural(item["ext"]),
    "size": lambda item: -item["size"],
    # The newest comes first. ISO dates sort like text, so their characters are turned around.
    "added": lambda item: [-ord(char) for char in item["added"]],
}


def area(path):
    """"raw", "unpacked", or nothing for the folders above them."""
    parts = path.split("/") if path else []
    if not parts:
        return ""
    if parts[0] == OLD_RAW:
        return RAW
    if parts[0] == OLD_UNPACKED:
        return UNPACKED if len(parts) > 1 else ""
    if parts[0] not in KINDS or (len(parts) > 1 and parts[1] not in {RAW, UNPACKED}):
        raise KeyError(path)
    return parts[1] if len(parts) > 1 else ""


def is_fixed(path):
    """The folders that Yadam needs: each type with raw and unpacked, and those of earlier versions."""
    parts = path.split("/") if path else []
    return len(parts) < 2 or (len(parts) == 2 and parts[0] != OLD_RAW)


def is_writable(path):
    """Whether people can put something into this folder."""
    return area(path) == RAW and not is_old(path)


def is_old(path):
    return path.split("/")[0] in {OLD_RAW, OLD_UNPACKED}


def permissions(path, folder):
    """The contents of archives follow their archive, so they cannot be moved, only put in the trash."""
    fixed = folder and is_fixed(path)
    return {"movable": area(path) == RAW and not fixed, "removable": not fixed}


def files_on_disk(library):
    """Every visible file by its path. Several archives can share one unpacked copy."""
    sources, rows = library.entries()
    found = {}
    archives = {}
    for source, key, pack, item, folder in rows:
        if pack["members"]:
            archives[key] = (source, pack, pack["root"], "")
            places = [place] if (place := pack.get("extracted", {}).get(item["id"])) else []
        else:
            places = pack.get("placements", {}).values()
        for place in dict.fromkeys(places):
            found.setdefault(place, []).append((source, pack, item, folder))
    for row in archives.values():
        for place in dict.fromkeys(row[1].get("placements", {}).values()):
            found.setdefault(place, []).append(row)
    return found


def trashed_places(library):
    """Files in the trash are still on disk, but not part of the folders any more."""
    with library.lock:
        return [place for pack in library.packs.values() if pack.get("trashed") for place in pack.get("placements", {}).values()]


def same_name(path):
    """Network drives can spell "ü" differently than the records."""
    return normalize("NFC", path)


def subfolders(library, path):
    """The folders on disk, including empty ones. Without the disk, there are only those from the records."""
    if not path:
        return [name for name in (*KINDS, OLD_RAW, OLD_UNPACKED) if (library.archive / name).is_dir()]
    with suppress(OSError), os.scandir(library.archive / path) as entries:
        return [f"{path}/{entry.name}" for entry in entries if entry.is_dir(follow_symlinks=False) and not entry.name.startswith(".")]
    return []


def visible_subfolders(library, path, trashed):
    """A folder that only holds files from the trash is not shown. It is back as soon as they are restored."""
    result = []
    for folder in subfolders(library, path):
        with suppress(KeyError):
            area(folder)
            if is_fixed(folder) or not any(place.startswith(folder + "/") for place in trashed):
                result.append(folder)
    return result


def list_folder(library, query):
    def param(name):
        return query.get(name, [""])[0]
    path, group, sort = (param(name) for name in ("path", "group", "sort"))
    if path:
        try:
            path = import_path(path)
        except ValueError as error:
            raise KeyError(path) from error
        area(path)
    search = param("q").casefold().split()
    # Search results come from everywhere below the open folder.
    deep = bool(param("deep") or search)
    page = int(param("page")) if param("page").isdecimal() else 1
    start = path + "/" if path else ""
    files = files_on_disk(library)
    trashed = trashed_places(library)
    groups, folders, items = {}, {}, []
    count = size = 0

    def folder_entry(place):
        return folders.setdefault(place, {"path": place, "name": PurePosixPath(place).name, "count": 0, "size": 0, "nested": False, "samples": [],
                                          "writable": is_writable(place), **permissions(place, True)})
    for place in sorted(files):
        if not place.startswith(start):
            continue
        source, pack, item, inside = files[place][0]
        if search:
            haystack = f"{place} {source['name']} {' '.join(library.tags(pack, item))}".casefold()
            if not all(word in haystack for word in search):
                continue
        groups[item["group"]] = groups.get(item["group"], 0) + 1
        if group and item["group"] != group:
            continue
        count += 1
        size += item["size"]
        first, deeper, rest = place[len(start):].partition("/")

        def entry():
            return {**library.summary(source, pack, item, inside), "path": place, "name": PurePosixPath(place).name, "added": pack.get("added", ""),
                    "archive": bool(pack["members"]) and item["id"] == pack["root"]["id"], **permissions(place, False)}
        if deep or not deeper:
            items.append(entry())
            continue
        folder = folder_entry(start + first)
        folder["count"] += 1
        folder["size"] += item["size"]
        folder["nested"] = folder["nested"] or "/" in rest
        if len(folder["samples"]) < SAMPLES and (item["preview"] or item["group"] == "Presets"):
            folder["samples"].append(entry())
    if not deep and not group:
        known = {same_name(place) for place in folders}
        if path and is_fixed(path) and not (library.archive / path).is_dir() and not folders:
            raise KeyError(path)
        for place in visible_subfolders(library, path, trashed):
            if same_name(place) not in known:
                folder_entry(place)
        for place, folder in folders.items():
            # People can only make empty folders among the originals, so nothing else has to be read from the disk.
            if not folder["nested"] and (area(place) == RAW or is_fixed(place)):
                folder["nested"] = bool(visible_subfolders(library, place, trashed))
    if not is_fixed(path) and not count and not folders and not search and not group and (
            not (library.archive / path).is_dir() or any(place.startswith(start) for place in trashed)):
        raise KeyError(path)
    order = SORTS.get(sort, SORTS["name"])

    def parent_of(item):
        return [natural(part) for part in item["path"].split("/")[:-1]] if deep and order is SORTS["name"] else []
    items.sort(key=lambda item: (order(item), parent_of(item), natural(item["name"]), item["path"]))
    first = (max(1, page) - 1) * PAGE_SIZE

    def place_in_list(folder):
        return (GROUP_ORDER.get(folder["name"], len(GROUP_ORDER)) if not path else 0, natural(folder["name"]), folder["path"])
    return {"path": path, "area": area(path), "writable": is_writable(path),
            "folders": sorted(folders.values(), key=place_in_list),
            "items": [] if param("only") == "folders" else items[first:first + PAGE_SIZE], "files": count, "size": size, "groups": groups,
            "page": max(1, page), "pages": -(-len(items) // PAGE_SIZE)}
