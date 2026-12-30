import argparse
from contextlib import contextmanager, suppress
from datetime import date, datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import struct
import tempfile
from threading import Lock, Thread
from uuid import uuid4
from urllib.parse import parse_qs, quote, unquote, urlsplit
from zipfile import BadZipFile, ZipFile
from zlib import crc32

from archives import CHUNK, CONVERTED, READABLE, convert, sha256_file
from duplicates import Duplicates, needs_context
from font_names import family_key, font_identity
from presets import describe_preset, describe_set, group_flat_presets, natural, undescribed
from sources import EXTRACTED, USAGES, identify, safe_name, safe_part, tidy_folders

ROOT = Path(__file__).resolve().parent
PAGE_SIZE = 48
MAX_DUPLICATES = 500
MAX_PREVIEW = 128 * CHUNK
MAX_FONT = 16 * CHUNK

FORMATS = {
    "Fonts": "ttf otf woff woff2 ttc otc dfont pfb pfa",
    "Images": "jpg jpeg png gif webp avif heic heif tiff tif bmp ico raw dng cr2 cr3 nef arw raf orf rw2 jxl",
    "Vectors": "svg eps",
    "Adobe": "ai indd idml inx psd psb xd aep aepx aet prproj mogrt fla swf xfl ancp captivate cptx chproj ppj sesx aup audx 3d pdfx",
    "Design": "sketch fig webloc xdlink",
    "Presets": "xmp lrtemplate dcp lrt presets cube look",
    "Video": "mp4 mov m4v webm mkv avi mpg mpeg mts m2ts wmv flv",
    "Audio": "mp3 wav aif aiff m4a aac flac ogg opus wma",
    "Documents": "pdf txt md rtf doc docx pages csv",
    "Templates": "html htm css js ts theme liquid",
    "Archives": "zip rar 7z tar gz bz2 xz",
}
MAIN_GROUPS = ("Fonts", "Presets", "Images", "Vectors", "Video", "Audio")
GROUP_ORDER = {group: index for index, group in enumerate([*MAIN_GROUPS, *(group for group in FORMATS if group not in MAIN_GROUPS)])}
TYPES = {ext: group for group, extensions in FORMATS.items() for ext in extensions.split()}
PREVIEWS = {
    **dict.fromkeys("jpg jpeg png gif webp avif bmp ico svg".split(), "image"),
    **dict.fromkeys("mp4 mov m4v webm".split(), "video"),
    **dict.fromkeys("mp3 wav m4a aac flac ogg opus".split(), "audio"),
    **dict.fromkeys("otf ttf woff woff2".split(), "font"),
    "pdf": "pdf",
}
MIME = {"svg": "image/svg+xml", "woff": "font/woff", "woff2": "font/woff2",
        "ttf": "font/ttf", "otf": "font/otf", "m4a": "audio/mp4", "ico": "image/x-icon"}
ID = re.compile(r"[0-9a-f]{64}(?:~[0-9]+)?\Z")
RIGHTS = re.compile(r"\b(licen[cs]e|eula|copyright|readme|terms|receipt|invoice|ofl)\b", re.I)


def as_url(value):
    try:
        parts = urlsplit(value)
        return value if parts.scheme in {"http", "https"} and parts.hostname else ""
    except ValueError:
        return ""


def name_only(value):
    return PurePosixPath(value.replace("\\", "/")).name


def import_path(value):
    parts = value.replace("\\", "/").split("/")
    if any(not part or part in {".", ".."} or any(ord(char) < 32 for char in part) for part in parts):
        raise ValueError("Invalid import path.")
    return "/".join(parts)


def font_tags(value):
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)
    words = " " + re.sub(r"[^a-z]+", " ", words.lower()) + " "
    categories = {
        "Sans serif": ("sans", "sansserif", "grotesk", "gothic"),
        "Serif": ("serif", "slab", "antiqua"),
        "Rounded": ("round", "rounded", "soft"),
        "Squared": ("square", "squared", "techno"),
        "Handwritten": ("handwritten", "handwriting", "hand", "script", "brush"),
        "Monospace": ("mono", "monospace", "fixed"),
        "Condensed": ("condensed", "narrow", "compressed"),
        "Display": ("display", "decorative", "poster"),
    }
    return [tag for tag, clues in categories.items()
            if any(f" {clue} " in words for clue in clues)
            and not (tag == "Serif" and " sans serif " in words)]


def font_metadata_tags(stream):
    header = stream.read(12)
    if len(header) != 12 or header[:4] not in {b"\x00\x01\x00\x00", b"OTTO"}:
        return []
    count = int.from_bytes(header[4:6], "big")
    for _ in range(min(count, 256)):
        record = stream.read(16)
        if len(record) != 16:
            break
        tag, _, offset, length = struct.unpack(">4sIII", record)
        if tag != b"OS/2" or length < 42 or offset > MAX_FONT:
            continue
        stream.seek(offset + 32)
        panose = stream.read(10)
        if len(panose) == 10 and panose[0] == 2:
            tags = ["Monospace"] if panose[3] == 9 else []
            if 2 <= panose[1] <= 10:
                tags.append("Serif")
            elif 11 <= panose[1] <= 15:
                tags.append("Sans serif")
            return tags
        if panose and panose[0] in {3, 4}:
            return ["Handwritten" if panose[0] == 3 else "Display"]
        break
    return []


def asset(asset_id, path, size, pack, context=""):
    name = name_only(path)
    ext = Path(name).suffix.lower()[1:]
    group = TYPES.get(ext, "Other")
    return {"id": asset_id, "name": name, "path": path, "ext": ext, "group": group,
            "size": size, "pack": pack, "preview": PREVIEWS.get(ext, ""),
            "inferred": font_tags(f"{context} {Path(path).with_suffix('')}") if group == "Fonts" else [],
            "rights": bool(RIGHTS.search(re.sub(r"[_-]", " ", Path(name).stem)))}


def describe_font(item, stream=None):
    family, style, details = font_identity(item["name"], stream)
    item.update(fontFamily=family, fontStyle=style, fontDetails=details)
    if stream is not None and item["ext"] in {"ttf", "otf"}:
        stream.seek(0)
        item["inferred"] = sorted(set(item["inferred"] + font_metadata_tags(stream)))


def describe_family(key, variants, candidates):
    representative = min(candidates, key=lambda item: (
        not item["preview"], item["fontStyle"].casefold() not in {"regular", "roman", "normal"},
        item["fontStyle"].casefold(), item["name"].casefold(),
    ))
    variants = sorted(variants, key=lambda item: (item["fontStyle"].casefold(), item["name"].casefold()))
    return {**representative, "family": {
        "key": key, "name": representative["fontFamily"], "variants": [
            {field: item[field] for field in ("id", "name", "fontStyle", "pack", "ext", "preview")} for item in variants
        ],
    }}


class Library:
    def __init__(self, archive, inbox):
        self.archive = archive = archive.resolve()
        self.inbox = inbox = inbox.resolve()
        archive.mkdir(parents=True, exist_ok=True)
        (archive / ".yadam").mkdir(exist_ok=True)
        inbox.mkdir(parents=True, exist_ok=True)
        if archive == inbox or archive in inbox.parents or inbox in archive.parents:
            raise ValueError("The archive and input folder must be separate, non-nested locations.")
        self.lock = Lock()
        self.extract_lock = Lock()
        self.packs = {}
        self.duplicates = Duplicates(self)
        self.collections_file = archive / ".yadam" / "collections.json"
        self.collections = {}
        if self.collections_file.exists():
            self.collections = json.loads(self.collections_file.read_text(encoding="utf-8"))
        self.scan_state = {"running": False}
        manifests = [*archive.glob("[0-9a-f][0-9a-f]/*/metadata.json"),
                     *(archive / ".yadam").glob("[0-9a-f][0-9a-f]/*/metadata.json")]
        for path in manifests:
            try:
                pack = json.loads(path.read_text())
                key = pack["root"]["id"]
                if key != key[:64] or not ID.fullmatch(key):
                    continue
                if path.parent in {self.directory(key), self.legacy_directory(key)}:
                    pack.setdefault("added", datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat())
                    self.packs[key] = pack
                    self.describe_existing_fonts(key, pack)
            except (OSError, ValueError, KeyError) as error:
                print(f"Skipped manifest {path}: {error}", flush=True)

    def directory(self, key):
        return self.archive / ".yadam" / key[:2] / key

    def legacy_directory(self, key):
        return self.archive / key[:2] / key

    def original(self, key, pack):
        placements = [self.archive / path for path in pack.get("placements", {}).values()]
        legacy = self.legacy_directory(key) / "original" / pack["root"]["name"]
        return next((path for path in placements if path.is_file()
                     and path.resolve().is_relative_to(self.archive / "Files")), legacy)

    def contents(self, key, pack):
        """The files of an archive. RAR and 7z are read from a ZIP copy, which is made again if it is missing."""
        original = self.original(key, pack)
        if pack["root"]["ext"] not in CONVERTED:
            return ZipFile(original)
        copy = self.directory(key) / "contents.zip"
        if not copy.is_file():
            convert(original, copy)
        return ZipFile(copy)

    def describe_existing_fonts(self, key, pack):
        root = pack["root"]
        original = self.original(key, pack)
        if root["group"] == "Fonts" and "fontDetails" not in root:
            describe_font(root)
            with suppress(OSError, ValueError):
                with original.open("rb") as stream:
                    describe_font(root, stream)
        missing = [item for item in pack["members"] if item["group"] == "Fonts" and "fontDetails" not in item]
        for item in missing:
            describe_font(item)
        if missing:
            with suppress(OSError, BadZipFile):
                with self.contents(key, pack) as archive:
                    entries = archive.infolist()
                    for item in missing:
                        if item.get("locked") or not 0 < item["size"] <= MAX_FONT:
                            continue
                        with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
                            with archive.open(entries[int(item["id"].partition("~")[2])]) as stream:
                                describe_font(item, stream)

    def save(self, key, pack):
        write_json(self.directory(key) / "metadata.json", pack)
        self.packs[key] = pack

    def store_original(self, staged, relative, key, pack):
        placements = pack.get("placements", {})
        existing = placements.get(relative)
        files = self.archive / "Files"
        desired = files / relative
        if not desired.resolve().is_relative_to(files) or files.is_symlink():
            raise ValueError("The destination must remain inside the archive's Files folder.")
        if existing:
            saved = self.archive / existing
            if saved.is_file() and saved.resolve().is_relative_to(files):
                with saved.open("rb") as source:
                    if sha256_file(source) == key:
                        return pack
        desired.parent.mkdir(parents=True, exist_ok=True)
        destination = desired
        version = 0
        while True:
            if destination.is_symlink():
                raise ValueError(f"The archive path is a symbolic link: {destination.relative_to(self.archive)}")
            try:
                # The staging directory lives on the archive volume, so a supported hard link installs atomically.
                os.link(staged, destination)
                break
            except FileExistsError:
                pass
            except OSError:
                try:
                    target = destination.open("xb")
                except FileExistsError:
                    pass
                else:
                    try:
                        with target, staged.open("rb") as source:
                            shutil.copyfileobj(source, target, CHUNK)
                        with destination.open("rb") as copied:
                            if sha256_file(copied) != key:
                                raise OSError("The archive copy failed verification.")
                    except BaseException:
                        destination.unlink(missing_ok=True)
                        raise
                    break
            if destination.is_file():
                with destination.open("rb") as source:
                    if sha256_file(source) == key:
                        break
            version += 1
            stem = desired.stem.encode("utf-8")[:180].decode("utf-8", errors="ignore")
            suffix = desired.suffix.encode("utf-8")[:32].decode("utf-8", errors="ignore")
            mark = key[:12] if version == 1 else f"{key[:12]}-{version}"
            destination = desired.with_name(f"{stem} ({mark}){suffix}")
        # The original is the untouched base. Everything else can be rebuilt from it.
        with suppress(OSError):
            destination.chmod(0o444)
        return {**pack, "origins": list(dict.fromkeys([*pack["origins"], relative])),
                "placements": {**placements, relative: destination.relative_to(self.archive).as_posix()}}

    def places(self, asset_ids):
        """Where assets are, to tell the user what a duplicate matches."""
        wanted = set(asset_ids)
        return {item["id"]: {"source": source["id"], "name": source["name"], "folder": folder, "file": item["name"]}
                for source, _, _, item, folder in self.entries()[1] if item["id"] in wanted}

    def add(self, source, length, path, url="", keep=False):
        """Archive a file. A loose asset that is already in the library is not stored again, unless asked to keep it."""
        path = import_path(path)
        name = name_only(path)
        with tempfile.TemporaryDirectory(prefix=".import-", dir=self.archive) as staged:
            stage = Path(staged)
            original = stage / "original" / name
            original.parent.mkdir()
            digest = sha256()
            checksum = 0
            with original.open("wb") as target:
                remaining = length
                while remaining:
                    data = source.read(min(CHUNK, remaining))
                    if not data:
                        raise ValueError("The file ended before its reported size.")
                    digest.update(data)
                    checksum = crc32(data, checksum)
                    target.write(data)
                    remaining -= len(data)
            key = digest.hexdigest()
            with original.open("rb") as copy:
                if sha256_file(copy) != key:
                    raise OSError("The archive copy failed verification.")
            root = asset(key, name, length, "", str(PurePosixPath(path).parent))
            if not keep and root["ext"] not in READABLE:
                with self.lock:
                    known = self.packs.get(key)
                if known and not needs_context(root) and self.original(key, known).is_file():
                    return key, False
                if not known and (twin := self.duplicates.twin(root, checksum, path)):
                    return twin, False
            if root["group"] == "Fonts":
                with original.open("rb") as stream:
                    describe_font(root, stream)
            if undescribed(root):
                with original.open("rb") as stream:
                    describe_preset(root, stream)
            if root["ext"] == "webloc" and length <= 64 * 1024 and not url:
                with suppress(ValueError, OSError, TypeError, AttributeError, OverflowError):
                    link = plistlib.loads(original.read_bytes())
                    url = as_url(link.get("URL", ""))
            if url:
                root["group"] = "Design"
            pack = {"root": root, "origins": [path], "source": url, "notes": "",
                    "tags": [], "edits": {}, "members": [], "warning": "",
                    "added": datetime.now(timezone.utc).isoformat()}
            copy = stage / "contents.zip"
            if root["ext"] in READABLE:
                try:
                    if root["ext"] in CONVERTED:
                        convert(original, copy)
                    with ZipFile(copy if copy.is_file() else original) as archive:
                        pack = self.read_members(pack, archive)
                except (BadZipFile, ValueError, NotImplementedError) as error:
                    pack["warning"] = "This archive was stored, but its contents could not be read." + (
                        f" {error}" if root["ext"] in CONVERTED else "")
            with self.lock:
                prior = self.packs.get(key)
                if prior is None and not pack["members"] and "/" in path:
                    # Files added to an existing folder source share its name, rights and notes.
                    sibling = next((other for other in self.packs.values() if not other["members"]
                                    and other["origins"][0].startswith(path.split("/")[0] + "/")), {})
                    pack.update({field: sibling[field] for field in ("name", "rights", "usedIn", "documents", "notes", "tags")
                                 if field in sibling}, source=url or sibling.get("source", ""))
                updated = self.store_original(original, path, key, prior or pack)
                if copy.is_file() and not (self.directory(key) / "contents.zip").exists():
                    self.directory(key).mkdir(parents=True, exist_ok=True)
                    copy.replace(self.directory(key) / "contents.zip")
                if updated is not prior:
                    self.save(key, updated)
        self.extract(key)
        return key, prior is None

    def read_members(self, pack, archive):
        key, name = pack["root"]["id"], pack["root"]["name"]
        members = []
        for index, info in enumerate(archive.infolist()):
            entry = info.filename
            if info.is_dir() or not name_only(entry) or "__MACOSX" in entry.split("/") or name_only(entry).startswith("."):
                continue
            item = asset(f"{key}~{index}", entry, info.file_size, name, PurePosixPath(name).stem)
            if item["group"] == "Fonts":
                describe_font(item)
            if info.flag_bits & 1:
                item["locked"] = True
                item["preview"] = ""
            elif item["group"] == "Fonts" and 0 < info.file_size <= MAX_FONT:
                with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError):
                    with archive.open(info) as stream:
                        describe_font(item, stream)
            if info.file_size > MAX_PREVIEW:
                item["preview"] = ""
            members.append(item)
        self.describe_presets(members, archive)
        return identify({**pack, "members": members}, archive)

    def describe_presets(self, members, archive):
        entries = archive.infolist()
        for item in members:
            if not undescribed(item):
                continue
            describe_preset(item, None)
            if not item.get("locked"):
                with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
                    with archive.open(entries[int(item["id"].partition("~")[2])]) as stream:
                        describe_preset(item, stream)

    def prepare_presets(self, key, pack):
        """Describe presets that were imported before Yadam read their contents."""
        items = pack["members"] or [pack["root"]]
        if not any(map(undescribed, items)):
            return
        items = [dict(item) for item in items]
        original = self.original(key, pack)
        if pack["members"]:
            with self.contents(key, pack) as archive:
                self.describe_presets(items, archive)
        else:
            with original.open("rb") as stream:
                describe_preset(items[0], stream)
        with self.lock:
            self.save(key, {**self.packs[key], **({"members": items} if pack["members"] else {"root": items[0]})})

    def prepare(self):
        """Bring packs from earlier versions up to date: names, read-only originals, extracted files."""
        with self.lock:
            packs = list(self.packs.items())
        for key, pack in packs:
            try:
                if pack["root"]["ext"] in CONVERTED and not pack["members"]:
                    # Imported before Yadam could read this format.
                    with self.contents(key, pack) as archive:
                        found = self.read_members({**pack, "warning": ""}, archive)
                    with self.lock:
                        pack = {**self.packs[key], **{field: found[field] for field in ("members", "name", "source", "detected", "warning")}}
                        self.save(key, pack)
                self.prepare_presets(key, pack)
            except (OSError, ValueError, BadZipFile) as error:
                print(f"Could not read {pack['root']['name']}: {error}", flush=True)
            if not pack["members"] or "extracted" in pack:
                continue
            original = self.original(key, pack)
            try:
                if "name" not in pack:
                    with self.contents(key, pack) as archive:
                        found = identify(pack, archive)
                    with self.lock:
                        self.save(key, {**self.packs[key], **{field: found[field] for field in ("name", "source", "detected")}})
                with suppress(OSError):
                    original.chmod(0o444)
                self.extract(key)
            except (OSError, ValueError, BadZipFile) as error:
                print(f"Could not prepare {pack['root']['name']}: {error}", flush=True)

    def extract(self, key):
        """Copy a pack's assets to Assets/<type>/<source or family>/, leaving the ZIP as it is."""
        with self.extract_lock:
            with self.lock:
                pack = self.packs[key]
                shared = {path for other, value in self.packs.items() if other != key
                          for path in value.get("extracted", {}).values()}
            wanted = [item for item in pack["members"]
                      if item["group"] in EXTRACTED and item["size"] and not item.get("locked")]
            if not wanted:
                return
            folders = tidy_folders(pack["members"])
            before = pack.get("extracted", {})
            after = {}
            missing = sum(item["size"] for item in wanted if item["id"] not in before)
            if missing > shutil.disk_usage(self.archive).free:
                raise OSError("There is not enough free space to extract this pack.")
            base = self.archive / "Assets"
            with self.contents(key, pack) as archive:
                entries = archive.infolist()
                for item in wanted:
                    if item["group"] == "Fonts":
                        place = [safe_part(item["fontFamily"])]
                    else:
                        place = [safe_name(pack["name"]), *map(safe_part, filter(None, folders[item["id"]].split("/")))]
                    desired = base.joinpath(item["group"], *place, safe_part(item["name"]))
                    old = self.archive / before[item["id"]] if item["id"] in before else None
                    if old == desired and old.is_file():
                        after[item["id"]] = before[item["id"]]
                        continue
                    if not desired.resolve().is_relative_to(base):
                        raise ValueError("The extracted files must remain inside the archive's Assets folder.")
                    desired.parent.mkdir(parents=True, exist_ok=True)
                    with suppress(BadZipFile, RuntimeError, NotImplementedError):
                        with tempfile.NamedTemporaryFile(dir=desired.parent, prefix=".extract-", delete=False) as out:
                            temporary = Path(out.name)
                            try:
                                with archive.open(entries[int(item["id"].partition("~")[2])]) as source:
                                    shutil.copyfileobj(source, out, CHUNK)
                                out.close()
                                with suppress(OSError):
                                    temporary.chmod(0o644)
                                target = free_path(temporary, desired, key)
                                if not target.exists():
                                    temporary.replace(target)
                            finally:
                                temporary.unlink(missing_ok=True)
                        after[item["id"]] = target.relative_to(self.archive).as_posix()
            with self.lock:
                self.save(key, {**self.packs[key], "extracted": after})
            for path in set(before.values()) - set(after.values()) - shared:
                stale = self.archive / path
                if not stale.resolve().is_relative_to(base):
                    continue
                stale.unlink(missing_ok=True)
                for parent in stale.parents:
                    if parent == base:
                        break
                    try:
                        parent.rmdir()
                    except OSError:
                        break

    def scan(self):
        def run():
            added = skipped = 0
            errors = []
            duplicates = []
            try:
                # Archives go first, so files unpacked next to them are recognized. Documents need the other files to be known.
                def order(path):
                    ext = path.suffix.lower()[1:]
                    return (0 if ext in READABLE else 2 if TYPES.get(ext) == "Documents" else 1, path)
                for path in sorted(self.inbox.rglob("*"), key=order):
                    relative = path.relative_to(self.inbox)
                    if any(part.startswith(".") for part in relative.parts) or path.is_symlink() or not path.is_file():
                        continue
                    try:
                        with path.open("rb") as source:
                            asset_id, created = self.add(source, os.fstat(source.fileno()).st_size, relative.as_posix())
                        added += created
                        skipped += not created
                        if not created and len(duplicates) < MAX_DUPLICATES:
                            duplicates.append((relative.as_posix(), asset_id))
                    except (OSError, ValueError) as error:
                        errors.append(f"{relative}: {error}")
            except OSError as error:
                errors.append(str(error))
            finally:
                places = self.places([asset_id for _, asset_id in duplicates])
                self.scan_state = {"running": False, "added": added, "skipped": skipped, "errors": errors, "duplicates": [
                    {"path": path, "match": places[asset_id]} for path, asset_id in duplicates if asset_id in places]}

        with self.lock:
            if not self.scan_state["running"]:
                self.scan_state = {"running": True}
                Thread(target=run, daemon=True).start()

    def get(self, asset_id):
        if not ID.fullmatch(asset_id):
            raise KeyError(asset_id)
        key = asset_id.partition("~")[0]
        with self.lock:
            pack = self.packs[key]
        item = pack["root"] if key == asset_id else next(
            (member for member in pack["members"] if member["id"] == asset_id), None)
        if item is None:
            raise KeyError(asset_id)
        return key, pack, item

    def entries(self):
        """Every browsable item with its source and folder. A readable ZIP is a source, not an item."""
        with self.lock:
            packs = list(self.packs.items())
        sources = {}
        grouped = {}
        for key, pack in packs:
            origin = PurePosixPath(pack["origins"][0])
            if pack["members"]:
                source_id, name = key, pack.get("name") or pack["root"]["name"]
            elif len(origin.parts) > 1:
                source_id, name = "folder:" + origin.parts[0], pack.get("name") or origin.parts[0]
            else:
                source_id, name = key, pack.get("name") or origin.stem
            source = sources.setdefault(source_id, {"id": source_id, "name": name, "keys": [], "added": "",
                                                    "single": source_id == key and not pack["members"]})
            source["keys"].append(key)
            source["added"] = max(source["added"], pack.get("added", ""))
            # A loose file's place is its import path, since its stored path is only a filename.
            items = pack["members"] or [{**pack["root"], "path": origin.as_posix()}]
            grouped.setdefault(source_id, []).extend((key, pack, item) for item in items)
        result = []
        for source_id, rows in grouped.items():
            folders = tidy_folders([item for _, _, item in rows])
            group_flat_presets([item for _, _, item in rows if item["group"] == "Presets"], folders)
            for key, pack, item in rows:
                folder = item["fontFamily"] if item["group"] == "Fonts" else folders[item["id"]]
                result.append((sources[source_id], key, pack, item, folder))
        return sources, result

    def source_keys(self, source_id):
        sources, _ = self.entries()
        return sources[source_id]["keys"]

    def source(self, source_id):
        sources, rows = self.entries()
        source = sources[source_id]
        key = source["keys"][0]
        with self.lock:
            pack = self.packs[key]
            linked = [self.packs[document]["root"] for document in pack.get("documents", []) if document in self.packs]
        items = [item for owner, _, _, item, _ in rows if owner is source]
        groups = {}
        for item in items:
            groups[item["group"]] = groups.get(item["group"], 0) + 1
        original = None
        if pack["members"]:
            original = {"id": key, "name": pack["root"]["name"], "size": pack["root"]["size"],
                        "path": next(iter(pack.get("placements", {}).values()), "")}
        # Large packs repeat a README in every folder. Only the top one can say something about rights.
        bundled = sorted((item for item in items if item["rights"]), key=lambda item: item["path"].count("/"))
        readmes = [item for item in bundled if item["name"].casefold().startswith("readme")]
        bundled = [item for item in bundled if item not in readmes[1:]]
        extracted = [PurePosixPath(path).parts for path in pack.get("extracted", {}).values()]
        brief = ("id", "name", "locked")
        return {"id": source_id, "name": source["name"], "added": source["added"], "groups": groups,
                "files": len(items), "original": original, "url": pack["source"], "notes": pack["notes"],
                "tags": pack["tags"], "rights": pack.get("rights", {}), "usedIn": pack.get("usedIn", []),
                "detected": pack.get("detected", {}), "warning": pack["warning"],
                "extracted": sorted({"/".join(parts[:2]) for parts in extracted}),
                "bundled": [{field: item[field] for field in brief if field in item} for item in bundled][:20],
                "documents": [{field: item[field] for field in brief if field in item} for item in linked]}

    def detail(self, asset_id):
        key, pack, item = self.get(asset_id)
        members = pack["members"]
        companion = next((candidate["id"] for candidate in members
                          if candidate["preview"] in {"image", "pdf"} and candidate["id"] != asset_id
                          and candidate["path"].rsplit(".", 1)[0] == item["path"].rsplit(".", 1)[0]), "")
        _, rows = self.entries()
        source_id, folder = next(((source["id"], folder) for source, _, _, row, folder in rows
                                  if row["id"] == asset_id), (key, ""))
        family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
        refs = {asset_id, *(["family:" + family] if family else []),
                *(["set:" + source_id] if item["group"] == "Presets" else [])}
        with self.lock:
            within = [{"id": entry_id, "name": entry["name"]} for entry_id, entry in self.collections.items()
                      if refs & set(entry["items"])]
        return {**item, "source": self.source(source_id), "folder": folder, "collections": within,
                "tags": pack["edits"].get(asset_id, []) if key != asset_id else pack["tags"],
                "archivePath": pack.get("extracted", {}).get(asset_id) or next(iter(pack.get("placements", {}).values()), ""),
                "companion": companion}

    def font_family(self, key):
        with self.lock:
            packs = list(self.packs.values())
        variants = [item for pack in packs for item in (pack["root"], *pack["members"])
                    if item.get("fontFamily") and family_key(item["fontFamily"]) == key]
        if not variants:
            raise KeyError(key)
        described = describe_family(key, variants, variants)
        return {"id": described["id"], "family": described["family"]}

    def overview(self):
        sources, rows = self.entries()
        groups = {}
        tags = {}
        counts = {source_id: {} for source_id in sources}
        packs = {}
        for source, _, pack, item, _ in rows:
            kind = item["group"]
            family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
            unit = family or item["id"]
            counts[source["id"]].setdefault(kind, set()).add(unit)
            groups.setdefault(kind, set()).add(unit)
            packs.setdefault(source["id"], pack)
            for tag in item_tags(pack, item):
                tags.setdefault(tag, set()).add(unit)
        with self.lock:
            collections = [{"id": key, "name": value["name"], "description": value["description"],
                            "count": len(value["items"])} for key, value in self.collections.items()]
        return {
            "groups": {kind: len(units) for kind, units in groups.items()},
            "tags": {tag: len(units) for tag, units in sorted(tags.items())},
            "sources": sorted(({
                "id": source["id"], "name": source["name"], "added": source["added"],
                "groups": {kind: len(units) for kind, units in counts[source["id"]].items()},
                "rights": packs[source["id"]].get("rights", {}),
                "detected": packs[source["id"]].get("detected", {}),
            } for source in sources.values() if not source["single"]), key=lambda source: source["name"].casefold()),
            "collections": sorted(collections, key=lambda entry: entry["name"].casefold()),
        }

    def browse(self, query):
        def param(name):
            return query.get(name, [""])[0]
        search = param("q").casefold().split()
        group, source_id, folder, tag, usage = (param(name) for name in ("group", "source", "folder", "tag", "usage"))
        try:
            page = max(1, int(param("page") or 1))
        except ValueError:
            page = 1
        every_source, rows = self.entries()
        collection = None
        if param("collection"):
            with self.lock:
                collection = self.collections[param("collection")]
        refs = set(collection["items"]) if collection else set()
        matches = []
        families = {}
        matching_families = {}
        preset_totals = {}
        matching_presets = {}
        groups, sources, folders, tags, usages = {}, {}, {}, {}, {}
        for source, key, pack, item, place in rows:
            if source_id and source["id"] != source_id:
                continue
            family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
            kind = item["group"]
            in_set = kind == "Presets" and not source["single"]
            if in_set:
                preset_totals[source["id"]] = preset_totals.get(source["id"], 0) + 1
            if collection and not refs & {item["id"], "family:" + family, "set:" + source["id"] if in_set else ""}:
                continue
            unit = family or item["id"]
            own_tags = item_tags(pack, item)
            result = {field: value for field, value in item.items() if field not in {"fontDetails", "path", "inferred"}}
            result.update(tags=own_tags, folder=place, source={field: source[field] for field in ("id", "name", "single")},
                          usage=pack.get("rights", {}).get("usage", ""), expires=pack.get("rights", {}).get("expires", ""))
            if item.get("fontDetails"):
                details = item["fontDetails"]
                result["credit"] = details.get("Designer") or details.get("Manufacturer") or ""
            if family:
                result["fontKey"] = family
                families.setdefault(family, []).append(result)
            haystack = " ".join([source["name"], pack["root"]["name"], pack["source"], pack["notes"], item["path"], kind,
                                 item.get("fontFamily", ""), item.get("fontStyle", ""), *own_tags]).casefold()
            if not all(word in haystack for word in search):
                continue
            if not group or (kind not in MAIN_GROUPS if group == "Files" else kind == group):
                usages.setdefault(result["usage"] or "none", set()).add(unit)
            if usage and (result["usage"] or "none") != usage:
                continue
            # Each facet counts what choosing it would show, so it ignores its own current choice.
            groups.setdefault(kind, set()).add(unit)
            if group and (kind in MAIN_GROUPS if group == "Files" else kind != group):
                continue
            sources.setdefault((source["name"], source["id"]), set()).add(unit)
            for path in ([place] if family else parents(place)):
                folders.setdefault(path, set()).add(unit)
            for name in own_tags:
                tags.setdefault(name, set()).add(unit)
            if folder and place != folder and not place.startswith(folder + "/"):
                continue
            if tag and tag not in own_tags:
                continue
            if family:
                matching_families.setdefault(family, []).append(result)
            elif in_set and not source_id:
                matching_presets.setdefault(source["id"], []).append(result)
            else:
                matches.append(result)
        for family, candidates in matching_families.items():
            matches.append(describe_family(family, families[family], candidates))
        found = len(matches)
        sets = 0
        for key, presets in matching_presets.items():
            found += len(presets)
            # A pack is one entry while all of it matches. Otherwise the matching presets are what was asked for.
            if len(presets) == preset_totals[key] and (not collection or "set:" + key in refs):
                sets += 1
                matches.append({"id": "set:" + key, "name": every_source[key]["name"], "group": "Presets", "ext": "", "folder": "",
                                **{field: presets[0][field] for field in ("source", "usage", "expires")},
                                "set": describe_set(every_source[key], presets)})
            else:
                matches.extend(presets)

        def order(item):
            loose_set = item["group"] == "Presets" and not source_id and not item.get("set")
            return (GROUP_ORDER.get(item["group"], len(GROUP_ORDER)), loose_set and 1 + item["source"]["single"],
                    natural(item["source"]["name"]) if loose_set and not item["source"]["single"] else [],
                    natural(item["folder"]) if (source_id or loose_set) and not item.get("family") else [],
                    natural(item.get("family", {}).get("name", item["name"])), item["id"])
        matches.sort(key=order)
        start = (page - 1) * PAGE_SIZE
        return {"items": matches[start:start + PAGE_SIZE], "matches": len(matches), "found": found, "sets": sets, "page": page,
                "pages": -(-len(matches) // PAGE_SIZE),
                "groups": {name: len(units) for name, units in groups.items()},
                "sources": [{"id": key, "name": name, "count": len(units)}
                            for (name, key), units in sorted(sources.items(), key=lambda entry: entry[0][0].casefold())
                            if not every_source[key]["single"]],
                "folders": [{"path": path, "count": len(units)}
                            for path, units in sorted(folders.items(), key=lambda entry: [natural(part) for part in entry[0].split("/")]) if path],
                "tags": {name: len(units) for name, units in sorted(tags.items())},
                "usages": {name: len(units) for name, units in usages.items()},
                "collection": collection and {"id": param("collection"), "name": collection["name"],
                                              "description": collection["description"], "count": len(refs)}}

    def edit(self, asset_id, fields):
        self.get(asset_id)
        key = asset_id.partition("~")[0]
        tags = strings(fields, "tags")
        with self.lock:
            pack = self.packs[key]
            self.save(key, {**pack, "tags": tags} if key == asset_id
                      else {**pack, "edits": {**pack["edits"], asset_id: tags}})

    def edit_source(self, source_id, fields):
        keys = self.source_keys(source_id)
        changes = {}
        if "url" in fields:
            changes["source"] = web_address(fields, "url", "source URL")
        if "notes" in fields:
            changes["notes"] = text(fields, "notes")
        for field in ("tags", "usedIn"):
            if field in fields:
                changes[field] = strings(fields, field)
        if "documents" in fields:
            changes["documents"] = strings(fields, "documents")
            with self.lock:
                if any(document not in self.packs for document in changes["documents"]):
                    raise KeyError(source_id)
        if "rights" in fields:
            rights = fields["rights"]
            if not isinstance(rights, dict) or text(rights, "usage") not in USAGES:
                raise ValueError("Choose a listed usage.")
            changes["rights"] = {field: text(rights, field) for field in ("usage", "license", "holder", "expires")}
            changes["rights"]["url"] = web_address(rights, "url", "license URL")
            if changes["rights"]["expires"]:
                date.fromisoformat(changes["rights"]["expires"])
        name = text(fields, "name")
        if name:
            changes["name"] = "/".join(part.strip() for part in name.split("/") if part.strip()) or name
        with self.lock:
            renamed = [key for key in keys if "name" in changes and self.packs[key].get("name") != changes["name"]]
            for key in keys:
                self.save(key, {**self.packs[key], **changes})
        for key in renamed:
            self.extract(key)

    def replace_loose(self, key, member_id):
        """Drop a loose file in favor of the same file in an archive. Returns why it has to stay, if it does."""
        archive_key = member_id.partition("~")[0]
        with self.lock:
            pack, target = self.packs[key], self.packs[archive_key]
            if any(key in other.get("documents", []) for other in self.packs.values()):
                return "It is linked as proof of rights."
            for field in ("rights", "source"):
                if pack.get(field) and target.get(field) and pack[field] != target[field]:
                    return "Its rights or source link differ from the archive's."
            files = [self.archive / path for path in pack.get("placements", {}).values()]
            if not files or not all(path.resolve().is_relative_to(self.archive / "Files") for path in files):
                return "It is stored in the layout of an earlier version."
            notes = target["notes"] if pack["notes"] in target["notes"] else f"{target['notes']}\n{pack['notes']}".strip()
            tags = list(dict.fromkeys([*target["edits"].get(member_id, []), *pack["tags"]]))
            self.save(archive_key, {**target, **{field: pack[field] for field in ("rights", "source") if pack.get(field)}, "notes": notes,
                                    "usedIn": list(dict.fromkeys([*target.get("usedIn", []), *pack.get("usedIn", [])])),
                                    "documents": list(dict.fromkeys([*target.get("documents", []), *pack.get("documents", [])])),
                                    "edits": {**target["edits"], **({member_id: tags} if tags else {})}})
            self.replace_reference(key, member_id)
            (self.directory(key) / "metadata.json").unlink()
            del self.packs[key]
            for path in files:
                path.unlink(missing_ok=True)
            for folder in [self.directory(key), *(parent for path in files for parent in path.parents if parent.is_relative_to(self.archive / "Files"))]:
                # Only empty folders can be removed this way.
                if folder != self.archive / "Files":
                    with suppress(OSError):
                        folder.rmdir()
        return ""

    def replace_reference(self, before, after):
        if any(before in entry["items"] for entry in self.collections.values()):
            self.save_collections({key: {**entry, "items": list(dict.fromkeys(after if item == before else item for item in entry["items"]))}
                                   for key, entry in self.collections.items()})

    def replace_set(self, source_id, archive_key):
        """A collection that held a folder's pack holds the archive's pack once the folder is gone."""
        if source_id not in self.entries()[0]:
            with self.lock:
                self.replace_reference("set:" + source_id, "set:" + archive_key)

    def save_collections(self, collections):
        write_json(self.collections_file, collections)
        self.collections = collections

    def add_collection(self, fields):
        name = text(fields, "name")
        if not name:
            raise ValueError("Enter a collection name.")
        key = uuid4().hex
        with self.lock:
            if any(entry["name"].casefold() == name.casefold() for entry in self.collections.values()):
                raise ValueError("A collection with this name already exists.")
            self.save_collections({**self.collections, key: {
                "name": name, "description": text(fields, "description"), "items": strings(fields, "add")}})
        return key

    def edit_collection(self, key, fields):
        with self.lock:
            entry = self.collections[key]
            removed = set(strings(fields, "remove"))
            items = [item for item in dict.fromkeys([*entry["items"], *strings(fields, "add")]) if item not in removed]
            self.save_collections({**self.collections, key: {
                "name": text(fields, "name") or entry["name"],
                "description": text(fields, "description") if "description" in fields else entry["description"],
                "items": items}})

    def delete_collection(self, key):
        with self.lock:
            if key not in self.collections:
                raise KeyError(key)
            self.save_collections({other: entry for other, entry in self.collections.items() if other != key})

    @contextmanager
    def open(self, asset_id):
        key, pack, item = self.get(asset_id)
        original = self.original(key, pack)
        if key == asset_id:
            with original.open("rb") as source:
                yield source
        else:
            with self.contents(key, pack) as archive:
                with archive.open(archive.infolist()[int(asset_id.partition("~")[2])]) as source:
                    yield source


def text(fields, name):
    value = fields.get(name, "")
    if not isinstance(value, str):
        raise ValueError(f"Invalid value for {name}.")
    return value.strip()


def strings(fields, name):
    value = fields.get(name, [])
    if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
        raise ValueError(f"Invalid value for {name}.")
    return list(dict.fromkeys(entry.strip() for entry in value if entry.strip()))


def web_address(fields, name, label):
    value = text(fields, name)
    if value and not as_url(value):
        raise ValueError(f"Enter a complete {label} beginning with http:// or https://.")
    return value


def item_tags(pack, item):
    return sorted({*item["inferred"], *pack["tags"], *pack["edits"].get(item["id"], [])}, key=str.casefold)


def parents(folder):
    path = PurePosixPath(folder)
    return [entry.as_posix() for entry in (path, *path.parents) if entry.parts]


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def free_path(staged, desired, key):
    """The desired path, or a marked one when a different file already uses it."""
    with staged.open("rb") as stream:
        digest = sha256_file(stream)
    target = desired
    version = 1
    while target.exists():
        with target.open("rb") as stream:
            if sha256_file(stream) == digest:
                break
        mark = key[:8] if version == 1 else f"{key[:8]}-{version}"
        target = desired.with_name(f"{desired.stem} ({mark}){desired.suffix}")
        version += 1
    return target


class Handler(BaseHTTPRequestHandler):
    def authorized(self):
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        return (self.headers.get("Host") in allowed
                and self.headers.get("Origin") in {None, *(f"http://{host}" for host in allowed)}
                and self.headers.get("Sec-Fetch-Site") != "cross-site")

    def headers_for(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def response(self, status, content, mime):
        self.send_response(status)
        self.headers_for()
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def json(self, data, status=200):
        self.response(status, json.dumps(data).encode(), "application/json")

    def do_GET(self):
        self.dispatch()

    do_HEAD = do_GET

    def do_POST(self):
        self.dispatch()

    do_PUT = do_POST
    do_DELETE = do_POST

    def dispatch(self):
        try:
            if not self.authorized():
                self.json({"error": "Use the local library address."}, 403)
                return
            url = urlsplit(self.path)
            path = url.path
            query = parse_qs(url.query)
            library = self.server.library
            if self.command in {"GET", "HEAD"}:
                if path == "/api/assets":
                    self.json(library.browse(query))
                elif path == "/api/overview":
                    self.json(library.overview())
                elif path.startswith("/api/assets/"):
                    self.json(library.detail(path.rsplit("/", 1)[1]))
                elif path.startswith("/api/sources/"):
                    self.json(library.source(unquote(path.rsplit("/", 1)[1])))
                elif path.startswith("/api/fonts/"):
                    self.json(library.font_family(unquote(path.rsplit("/", 1)[1])))
                elif path == "/api/health":
                    # The storage can disappear while the server keeps running, for example when a NAS restarts.
                    self.json({"ok": True}) if (library.archive / ".yadam").is_dir() else self.json({"ok": False}, 503)
                elif path == "/api/duplicates":
                    self.json(library.duplicates.report())
                elif path == "/api/inbox":
                    self.json({**library.scan_state, "path": str(library.inbox)})
                elif path.startswith(("/preview/", "/download/")):
                    self.file(path.rsplit("/", 1)[1], path.startswith("/download/"))
                else:
                    self.json({"error": "Page not found."}, 404)
                return
            if self.command == "POST" and path == "/api/inbox":
                library.scan()
                self.json(library.scan_state, 202)
            elif self.command == "POST" and path == "/api/duplicates":
                self.json(library.duplicates.resolve(text(self.fields(), "source")))
            elif self.command == "PUT" and path == "/api/upload":
                length = int(self.headers.get("Content-Length", "-1"))
                relative = query.get("path", [""])[0]
                if length < 0:
                    raise ValueError("A file size is required.")
                key, added = library.add(self.rfile, length, relative, keep="keep" in query)
                match = {} if added else {"match": library.places([key]).get(key)}
                self.json({"id": key, "added": added, **match}, 201 if added else 200)
            elif self.command == "POST" and path.startswith("/api/assets/"):
                library.edit(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
            elif self.command == "POST" and path.startswith("/api/sources/"):
                source_id = unquote(path.rsplit("/", 1)[1])
                library.edit_source(source_id, self.fields())
                self.json(library.source(source_id))
            elif self.command == "POST" and path == "/api/collections":
                self.json({"id": library.add_collection(self.fields())}, 201)
            elif self.command == "POST" and path.startswith("/api/collections/"):
                library.edit_collection(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
            elif self.command == "DELETE" and path.startswith("/api/collections/"):
                library.delete_collection(path.rsplit("/", 1)[1])
                self.json({"deleted": True})
            elif self.command == "POST" and path == "/api/links":
                fields = self.fields()
                title, url = text(fields, "title"), as_url(text(fields, "url"))
                if not title or not url:
                    raise ValueError("Enter a title and a complete URL.")
                data = plistlib.dumps({"URL": url})
                key, added = library.add(io.BytesIO(data), len(data), f"{title}.webloc", url)
                self.json({"id": key, "added": added}, 201 if added else 200)
            else:
                self.json({"error": "Page not found."}, 404)
        except (BrokenPipeError, ConnectionResetError):
            return
        except KeyError:
            self.json({"error": "Asset not found."}, 404)
        except (ValueError, RuntimeError, BadZipFile, NotImplementedError) as error:
            self.json({"error": str(error)}, 400)
        except OSError as error:
            self.json({"error": str(error)}, 500)

    def fields(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 64 * 1024:
            raise ValueError("Invalid metadata size.")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("Invalid metadata.")
        return value

    def file(self, asset_id, download):
        library = self.server.library
        _, _, item = library.get(asset_id)
        if item.get("locked") or (not download and not item["preview"]):
            self.json({"error": "Open the original pack to access this file."}, 404)
            return
        size = item["size"]
        first, last = 0, size - 1
        requested = self.headers.get("Range")
        if requested:
            match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", requested)
            if match and size and any(match.groups()):
                start, end = match.groups()
                first = int(start) if start else max(0, size - int(end))
                last = min(size - 1, int(end)) if start and end else size - 1
            if not match or not any(match.groups()) or not 0 <= first <= last < size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        mime = MIME.get(item["ext"]) or mimetypes.guess_type(item["name"])[0]
        disposition = "attachment" if download else "inline"
        with library.open(asset_id) as source:
            if first:
                source.seek(first)
            self.send_response(206 if requested else 200)
            self.headers_for()
            self.send_header("Content-Type", "application/octet-stream" if download else mime or "application/octet-stream")
            self.send_header("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(item['name'], safe='')}")
            self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(last - first + 1))
            if requested:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            self.end_headers()
            if self.command != "HEAD":
                remaining = last - first + 1
                with suppress(BrokenPipeError, ConnectionResetError, BadZipFile):
                    while remaining and (data := source.read(min(CHUNK, remaining))):
                        self.wfile.write(data)
                        remaining -= len(data)


def main():
    parser = argparse.ArgumentParser(description="Run the Yadam local asset library.")
    parser.add_argument("--archive", type=Path, default=ROOT / "library")
    parser.add_argument("--input", type=Path, default=ROOT / "input")
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    library = Library(options.archive.expanduser(), options.input.expanduser())
    with ThreadingHTTPServer(("127.0.0.1", options.port), Handler) as server:
        server.library = library
        Thread(target=library.prepare, daemon=True).start()
        print(f"Archive service ready on port {server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
