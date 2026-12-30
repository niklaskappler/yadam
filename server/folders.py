"""The library as folders: every file at the place it has in its archive or import folder."""

from pathlib import PurePosixPath

from .presets import natural

PAGE_SIZE = 96
SORTS = {
    "name": lambda item: (),
    "type": lambda item: natural(item["ext"]),
    "size": lambda item: -item["size"],
    # The newest comes first. ISO dates sort like text, so their characters are turned around.
    "added": lambda item: [-ord(char) for char in item["added"]],
}


def location(pack, item):
    """The folder inside the source. For loose files, the first folder of the import path is the source itself."""
    parts = [part for part in item["path"].replace("\\", "/").split("/") if part not in {"", "."}]
    return "/".join(parts[:-1] if pack["members"] else parts[1:-1])


def below(folder, parent):
    """The path from parent to folder. None if folder is somewhere else."""
    if not parent:
        return folder
    if folder == parent:
        return ""
    return folder[len(parent) + 1:] if folder.startswith(parent + "/") else None


def list_folder(library, query):
    def param(name):
        return query.get(name, [""])[0]
    source_id, path, group, sort = (param(name) for name in ("source", "path", "group", "sort"))
    search = param("q").casefold().split()
    # Search results come from everywhere below the open folder.
    deep = bool(param("deep") or search)
    page = int(param("page")) if param("page").isdecimal() else 1
    sources, rows = library.entries()
    if source_id and source_id not in sources:
        raise KeyError(source_id)
    groups = {}
    folders = {}
    items = []
    files = size = 0
    for source, _, pack, item, _ in rows:
        if source_id and source["id"] != source_id:
            continue
        folder = location(pack, item)
        inside = below(folder, path) if source_id else folder
        if inside is None:
            continue
        haystack = f"{source['name']}/{folder}/{item['name']} {' '.join(library.tags(pack, item))}".casefold()
        if not all(word in haystack for word in search):
            continue
        groups[item["group"]] = groups.get(item["group"], 0) + 1
        if group and item["group"] != group:
            continue
        files += 1
        size += item["size"]
        # At the top, each source is a folder. A single loose file is just a file.
        top = "" if source_id or source["single"] else source["id"]
        if not deep and (top or inside):
            place = (source["id"], "") if top else (source["id"], "/".join(filter(None, (path, inside.split("/")[0]))))
            entry = folders.setdefault(place, {"source": place[0], "path": place[1], "name": source["name"] if top else PurePosixPath(place[1]).name,
                                               "count": 0, "size": 0})
            entry["count"] += 1
            entry["size"] += item["size"]
            continue
        items.append({**library.summary(source, pack, item, folder), "added": pack.get("added", "")})
    order = SORTS.get(sort, SORTS["name"])

    def place_of(item):
        return [natural(item["source"]["name"]), *map(natural, item["folder"].split("/"))] if deep and order is SORTS["name"] else []
    items.sort(key=lambda item: (order(item), place_of(item), natural(item["name"]), item["id"]))
    start = (max(1, page) - 1) * PAGE_SIZE
    return {"source": {"id": source_id, "name": sources[source_id]["name"]} if source_id else None, "path": path if source_id else "",
            "folders": sorted(folders.values(), key=lambda entry: (natural(entry["name"]), entry["source"])),
            "items": items[start:start + PAGE_SIZE], "files": files, "size": size, "groups": groups,
            "page": max(1, page), "pages": -(-len(items) // PAGE_SIZE)}
