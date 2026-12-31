"""Work out where a pack came from, how it is licensed, and how its folders should read."""

from collections import Counter
from contextlib import suppress
from pathlib import PurePosixPath
import re
from zipfile import BadZipFile

EXTRACTED = {"Fonts", "Presets", "Images", "Vectors", "Video", "Audio", "Adobe", "Design", "3D", "Add-ons", "Links"}
USAGES = {"", "commercial", "personal", "trial", "blocked"}
MAX_TEXT = 256 * 1024
GITHUB = re.compile(r"github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)")
LICENSES = (
    ("CC BY-NC-SA", r"attribution-noncommercial-sharealike|\bcc by-nc-sa\b"),
    ("CC BY-NC-ND", r"attribution-noncommercial-noderiv|\bcc by-nc-nd\b"),
    ("CC BY-NC", r"attribution-noncommercial|\bcc by-nc\b"),
    ("CC BY-SA", r"attribution-sharealike|\bcc by-sa\b"),
    ("CC BY-ND", r"attribution-noderiv|\bcc by-nd\b"),
    ("CC BY", r"creative commons attribution|\bcc by\b"),
    ("CC0", r"\bcc0\b"),
    ("SIL Open Font License", r"sil open font license"),
    ("Apache 2.0", r"apache license"),
    ("MIT", r"\bmit license\b|permission is hereby granted, free of charge"),
    ("GPL", r"gnu general public license"),
    ("Personal use only", r"personal use only|free for personal use"),
)


def tidy_folders(items):
    """Map item ids to folders, without wrapper directories shared by everything of that type."""
    parents = {}
    for item in items:
        parents.setdefault(item["group"], {})[item["id"]] = PurePosixPath(item["path"]).parent.parts
    folders = {}
    for by_id in parents.values():
        first, last = min(by_id.values()), max(by_id.values())
        shared = next((index for index, pair in enumerate(zip(first, last)) if pair[0] != pair[1]), min(len(first), len(last)))
        folders.update((key, "/".join(parts[shared:])) for key, parts in by_id.items())
    return folders


def safe_part(value):
    value = re.sub(r'[\x00-\x1f\\/:*?"<>|]', "-", value).strip().strip(".").strip()
    return value.encode("utf-8")[:200].decode("utf-8", errors="ignore") or "Untitled"


def safe_name(value):
    """A source name may use slashes to nest folders, as in owner/repository."""
    return "/".join(safe_part(part) for part in value.split("/") if part.strip()) or "Untitled"


def read_text(archive, item):
    if item.get("locked") or item["size"] > MAX_TEXT:
        return ""
    with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
        with archive.open(archive.infolist()[int(item["id"].partition("~")[2])]) as stream:
            return stream.read(MAX_TEXT).decode("utf-8", errors="ignore")
    return ""


def github_repository(members, archive):
    """GitHub ZIPs wrap everything in "repository-branch". The files usually link to their owner."""
    wrappers = {PurePosixPath(item["path"]).parts[0] for item in members}
    if len(wrappers) != 1:
        return ""
    wrapper = wrappers.pop().casefold()
    readmes = sorted((item for item in members if item["name"].casefold().startswith("readme")),
                     key=lambda item: item["path"].count("/"))
    presets = [item for item in members if item["ext"] == "xmp"]
    found = Counter()
    for item in [*readmes[:3], *presets[:5]]:
        for owner, repository in GITHUB.findall(read_text(archive, item)):
            repository = repository.rstrip(".").removesuffix(".git")
            if wrapper == repository.casefold() or wrapper.startswith(repository.casefold() + "-"):
                found[f"{owner}/{repository}"] += 1
    return found.most_common(1)[0][0] if found else ""


def detect_license(members, archive):
    """Suggest a license from bundled documents. The user confirms it, so this is never a clearance."""
    documents = sorted((item for item in members if item["rights"]), key=lambda item: (
        not re.search(r"licen|eula|ofl", item["name"], re.I), item["path"].count("/")))
    for item in documents[:6]:
        text = " ".join(read_text(archive, item).split())
        for name, pattern in LICENSES:
            if re.search(pattern, text, re.I):
                if name.startswith("CC BY") and (version := re.search(r"\b[1-4]\.0\b", text)):
                    name += " " + version.group()
                return {"license": name, "file": item["name"], "id": item["id"]}
    return {}


def default_name(filename):
    stem = PurePosixPath(filename).stem
    return re.sub(r"(?:-main|-master|\.xmp|\.lrtemplate|\.cube|\.3dl)$", "", stem) or filename


def identify(pack, archive):
    repository = github_repository(pack["members"], archive) if pack["members"] else ""
    return {**pack, "name": repository or default_name(pack["root"]["name"]),
            "source": pack["source"] or (f"https://github.com/{repository}" if repository else ""),
            "detected": detect_license(pack["members"], archive)}
