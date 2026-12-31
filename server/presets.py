"""Organize the presets of one ZIP or folder as a pack, the way font styles form a family."""

from collections import Counter
from html import unescape
import re

TEMPLATE_TYPE = re.compile(rb'\btype\s*=\s*"(\w+)"')
MAX_PRESET = 2 * 1024 * 1024
LUTS = {"cube", "3dl"}
MAX_LUT = 16 * 1024 * 1024
MAX_HEADER = 256 * 1024
MAX_COVERS = 6
LOOK = re.compile(r"<crs:Look\b.*?(?:</crs:Look>|\Z)", re.S)
GROUP = re.compile(r"<crs:Group>.*?<rdf:li[^>]*>([^<]*)</rdf:li>", re.S)


def lightroom_group(stream):
    """The group Lightroom files a preset under. An embedded look has a group of its own, which is not it."""
    data = stream.read(MAX_HEADER)
    encoding = "utf-16" if data[:2] in {b"\xff\xfe", b"\xfe\xff"} else "utf-8"
    match = GROUP.search(LOOK.sub("", data.decode(encoding, errors="ignore")))
    return " ".join(unescape(match[1]).replace("/", "-").split()) if match else ""


def describe_preset(item, stream):
    """Without a stream the file could not be read, and is only described as far as that allows."""
    if item["ext"] == "xmp":
        item["presetGroup"] = lightroom_group(stream) if stream else ""
    elif item["ext"] == "lrtemplate":
        match = TEMPLATE_TYPE.search(stream.read(MAX_HEADER)) if stream else None
        item["develop"] = bool(match) and match[1] == b"Develop"
        # Brush presets have no look to preview. Export settings, filters and the like are not presets at all.
        if match and match[1] not in {b"Develop", b"LocalizedAdjustmentPreset"}:
            item["group"] = "Other"


def undescribed(item):
    return {"xmp": "presetGroup", "lrtemplate": "develop"}.get(item["ext"], "id") not in item


def natural(value):
    """Sort "Look 2" before "Look 10"."""
    return [int(part) if index % 2 else part for index, part in enumerate(re.split(r"([0-9]+)", value.casefold()))]


def group_flat_presets(presets, folders):
    """A creator's folders always win. Only a pack without any is arranged by its Lightroom groups."""
    if any(folders[item["id"]] for item in presets):
        return
    groups = {item["id"]: item.get("presetGroup", "") for item in presets}
    if len(set(groups.values())) > 1:
        folders.update(groups)


def chapters(places):
    """Top folders with their preset counts. A folder that merely holds most of the pack is opened up."""
    counts = Counter(place for place in places if place)

    def inside(folder):
        depth = folder.count("/") + 1 if folder else 0
        found = Counter()
        for place, count in counts.items():
            if not folder or place.startswith(folder + "/"):
                found["/".join(place.split("/")[:depth + 1])] += count
        return found

    result = inside("")
    while container := next((path for path, count in result.items()
                             if count > len(places) * .6 and not counts[path] and len(inside(path)) > 1), None):
        del result[container]
        result.update(inside(container))
    return [{"path": path, "count": result[path]} for path in sorted(result, key=natural)]


def covers(presets, parts):
    """A few presets that show the range of a pack, taken from as many chapters as possible."""
    # Reset presets come last, since they leave a photo as it is.
    usable = sorted((item for item in presets if (item["ext"] in {"xmp", *LUTS} or item.get("develop"))
                     and not item.get("locked") and 0 < item["size"] <= (MAX_LUT if item["ext"] in LUTS else MAX_PRESET)),
                    key=lambda item: (natural(item["folder"]), "reset" in item["name"].casefold(), natural(item["name"])))
    rows = [[item for item in usable if (item["folder"] + "/").startswith(part["path"] + "/")] for part in parts]
    rows = [row for row in rows if row] or [usable]
    rows = [rows[index * len(rows) // MAX_COVERS] for index in range(MAX_COVERS)] if len(rows) > MAX_COVERS else rows
    # One from each chapter, then a second round, until there are enough.
    order = sorted((position, index) for index, row in enumerate(rows) for position in range(len(row)))[:MAX_COVERS]
    chosen = [rows[index][position] for index, position in sorted((index, position) for position, index in order)]
    return [{field: item[field] for field in ("id", "name", "ext", "size")} for item in chosen]


def describe_set(source, presets):
    parts = chapters([item["folder"] for item in presets])
    return {"id": source["id"], "name": source["name"], "count": len(presets),
            "chapters": parts, "covers": covers(presets, parts)}
