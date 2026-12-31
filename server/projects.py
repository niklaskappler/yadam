"""Website templates. One template has hundreds of files that only make sense together, so it counts as one entry."""

from collections import Counter
from pathlib import PurePosixPath
import re

START = {"index.html", "index.htm", "package.json"}
CODE = {"css", "js", "ts", "theme", "liquid"}
# Other files, such as fonts and videos, are also useful on their own and stay visible.
BUNDLED = {"Templates", "Images", "Vectors", "Documents", "Links", "Archives", "Other"}
# A page that shows the fonts or icons of a pack is not a template.
MAX_PICTURES = 20
GUIDE = re.compile(r"(docs?|documentation|help)\Z", re.I)
# Folder names that say nothing about the template.
PLAIN = re.compile(r"(html?|dist|build|public|src|source|site|website|www|template|theme|files?|main)\Z", re.I)
COVER = re.compile(r"(screenshot|preview|thumbnail|thumb|cover)", re.I)


def find_projects(items):
    """Map the IDs of files to the template they belong to. The topmost folder with a start page holds all of it."""
    tops = {PurePosixPath(item["path"]).parent.parts for item in items if item["name"].casefold() in START}
    if not tops:
        return {}
    roots = {}

    def root_of(folder):
        if folder not in roots:
            above = root_of(folder[:-1]) if folder else None
            roots[folder] = above if above is not None else folder if folder in tops else None
        return roots[folder]
    found = {}
    for item in items:
        root = root_of(PurePosixPath(item["path"]).parent.parts)
        if root is not None:
            found.setdefault(root, []).append(item)
    found = {root: own for root, own in found.items() if is_template(own)}
    # The manual of a template often is a website of its own.
    for root in [root for root in found if root and GUIDE.match(root[-1])]:
        beside = sorted(other for other in found if other[:-1] == root[:-1] and not (other and GUIDE.match(other[-1])))
        if beside:
            found[beside[0]].extend(found.pop(root))
    return {item["id"]: project for root, own in found.items() for project in [describe(root, own)] for item in own}


def is_template(items):
    counts = Counter(item["group"] for item in items)
    pages = counts["Templates"]
    return (any(item["ext"] in CODE for item in items) and counts["Fonts"] + counts["Presets"] <= pages
            and counts["Images"] + counts["Vectors"] <= pages * MAX_PICTURES)


def describe(root, items):
    start = min((item for item in items if item["name"].casefold() in START), key=lambda item: (item["path"].count("/"), item["path"]))
    covers = [item for item in items if item["preview"] == "image" and not item.get("locked") and COVER.match(item["name"])
              and item["path"].count("/") <= len(root) + 1]
    return {"id": start["id"], "name": next((part for part in reversed(root) if not PLAIN.match(part)), ""),
            "files": len(items), "pages": sum(item["ext"] in {"html", "htm"} for item in items),
            "cover": min(covers, key=lambda item: (item["path"].count("/"), item["path"]))["id"] if covers else ""}


def project_of(source, item):
    return source.get("projects", {}).get(item["id"])


def shared_folder(items):
    """How many folders all files of an archive have in common."""
    parents = [PurePosixPath(item["path"]).parent.parts for item in items]
    first, last = min(parents), max(parents)
    return next((index for index, pair in enumerate(zip(first, last)) if pair[0] != pair[1]), min(len(first), len(last)))
