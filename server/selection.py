"""Work on many assets at once. A selection can name assets, font families, preset packs, templates and whole sources."""

from datetime import date

from .fields import strings, text, web_address
from .fonts import family_key
from .projects import project_of
from .sources import USAGES

RIGHTS = ("usage", "license", "holder", "url", "expires")


def refs_of(source, item):
    """Every name a selection or collection can use for an asset."""
    refs = {item["id"], "source:" + source["id"]}
    if item.get("fontFamily"):
        refs.add("family:" + family_key(item["fontFamily"]))
    if item["group"] == "Presets" and not source["single"]:
        refs.add("set:" + source["id"])
    if project := project_of(source, item):
        refs.add("project:" + project["id"])
    return refs


def selected(library, fields):
    wanted = set(strings(fields, "items"))
    rows = [row for row in library.entries()[1] if wanted & refs_of(row[0], row[3])]
    if not rows:
        raise KeyError("items")
    return rows


def own_tags(pack, item):
    return pack["edits"].get(item["id"], []) if pack["members"] else pack["tags"]


def describe(library, fields):
    """What a change would touch. Rights belong to a source, so they reach further than the selection."""
    rows = selected(library, fields)
    tags = {}
    sources = {}
    for source, _, pack, item, _ in rows:
        sources[source["id"]] = {"id": source["id"], "name": source["name"], "rights": pack.get("rights", {})}
        for tag in own_tags(pack, item):
            tags[tag] = tags.get(tag, 0) + 1
    return {"files": len(rows), "tags": dict(sorted(tags.items(), key=lambda entry: entry[0].casefold())),
            "sources": sorted(sources.values(), key=lambda source: source["name"].casefold())}


def change(library, fields):
    rows = selected(library, fields)
    add, remove = strings(fields, "addTags"), set(strings(fields, "removeTags"))
    rights = fields.get("rights", {})
    if not isinstance(rights, dict):
        raise ValueError("Invalid value for rights.")
    # Fields that are left empty keep what each source has.
    rights = {field: value for field in RIGHTS if (value := text(rights, field))}
    if rights.get("usage", "") not in USAGES:
        raise ValueError("Choose a listed usage.")
    web_address(rights, "url", "license URL")
    if rights.get("expires"):
        date.fromisoformat(rights["expires"])
    if add or remove:
        packs = {}
        for _, key, _, item, _ in rows:
            packs.setdefault(key, []).append(item["id"])
        with library.lock:
            for key, ids in packs.items():
                pack = library.packs.get(key)
                if not pack:
                    continue
                def edited(tags):
                    return [tag for tag in dict.fromkeys([*tags, *add]) if tag not in remove]
                if pack["members"]:
                    library.save(key, {**pack, "edits": {**pack["edits"], **{asset_id: edited(pack["edits"].get(asset_id, [])) for asset_id in ids}}})
                else:
                    library.save(key, {**pack, "tags": edited(pack["tags"])})
    sound = fields.get("sound", {})
    if not isinstance(sound, dict):
        raise ValueError("Invalid value for sound.")
    library.sounds.add_entries(rows, sound)
    if rights:
        for source_id, pack in {source["id"]: pack for source, _, pack, _, _ in rows}.items():
            library.edit_source(source_id, {"rights": {**pack.get("rights", {}), **rights}})
    return describe(library, fields)
