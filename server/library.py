"""The library: imports files, keeps their records, extracts copies and answers what is in it."""

from contextlib import contextmanager, nullcontext, suppress
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import shutil
import tempfile
from threading import Lock, Thread
from uuid import uuid4
from zipfile import BadZipFile, ZipFile
from zlib import crc32

from .archives import CHUNK, CONVERTED, READABLE, convert, sha256_file
from .audio import describe_sound, read_art, undescribed_sound
from .designs import describe_design, read_pages, undescribed_design, unpacked
from .duplicates import Duplicates, needs_context
from .fields import as_url, strings, text, web_address
from .files import free_path, install, write_bytes, write_json
from .fonts import MAX_FONT, describe_family, describe_font, family_key
from .extras import Extras
from .formats import APP_OF, AREAS, GROUP_ORDER, ID, LISTED, TYPES, asset, import_path, name_only, regroup
from .integrity import Integrity
from .layout import UNPACKED, Layout
from .models import Models, describe_models
from .pictures import COLORS, Pictures
from .operations import Operations
from .photos import describe_photo, undescribed_photo
from .presets import describe_preset, describe_set, group_flat_presets, natural, undescribed
from .reminders import expiring, restrictions
from .searches import Searches
from .projects import BUNDLED, find_projects, project_of, shared_folder
from .selection import refs_of
from .sounds import CATEGORIES, FACETS, Sounds
from .sources import EXTRACTED, USAGES, identify, safe_name, safe_part, tidy_folders
from .trash import Trash, is_hidden
from .versions import Versions

PAGE_SIZE = 48
MAX_DUPLICATES = 500
RECENT = 6
# Folders that network storage and Windows keep for themselves.
SYSTEM_FOLDERS = {"#recycle", "#snapshot", "@eadir", "@recycle", "$recycle.bin", "system volume information"}
MAX_PREVIEW = 128 * CHUNK
MAX_DESIGN = 1024 * CHUNK
FAVORITES = "favorites"


def item_tags(pack, item):
    return sorted({*item["inferred"], *item.get("photo", {}).get("keywords", []), *pack["tags"], *pack["edits"].get(item["id"], [])}, key=str.casefold)


def parents(folder):
    path = PurePosixPath(folder)
    return [entry.as_posix() for entry in (path, *path.parents) if entry.parts]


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
        # Counts changes, so that background work knows when to look again.
        self.revision = 0
        self.layout = Layout(self)
        self.duplicates = Duplicates(self)
        self.trash = Trash(self)
        self.operations = Operations(self)
        self.collections_file = archive / ".yadam" / "collections.json"
        self.collections = {}
        if self.collections_file.exists():
            self.collections = json.loads(self.collections_file.read_text(encoding="utf-8"))
        self.searches = Searches(self)
        self.versions = Versions(self)
        self.integrity = Integrity(self)
        self.pictures = Pictures(self)
        self.sounds = Sounds(self)
        self.models = Models(self)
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
                    for item in (pack["root"], *pack["members"]):
                        regroup(item)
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
        return next((path for path in placements if path.is_file() and self.layout.raw_root(path)), legacy)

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
        self.revision += 1

    def store_original(self, staged, relative, key, pack):
        placements = pack.get("placements", {})
        existing = placements.get(relative)
        desired = self.layout.desired(pack, relative)
        if not self.layout.raw_root(desired):
            raise ValueError("The destination must remain inside the library's folder for originals.")
        if existing:
            saved = self.archive / existing
            if saved.is_file() and self.layout.raw_root(saved):
                with saved.open("rb") as source:
                    if sha256_file(source) == key:
                        return pack
        desired.parent.mkdir(parents=True, exist_ok=True)
        destination = desired
        version = 0
        while True:
            if destination.is_symlink():
                raise ValueError(f"The archive path is a symbolic link: {destination.relative_to(self.archive)}")
            with suppress(FileExistsError):
                install(staged, destination, key)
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
                if known and not known.get("trashed") and not needs_context(root) and self.original(key, known).is_file() and not self.integrity.problem(key):
                    return key, False
                if not known and (twin := self.duplicates.twin(root, checksum, path)):
                    return twin, False
            if root["group"] == "Fonts":
                with original.open("rb") as stream:
                    describe_font(root, stream)
            if undescribed(root):
                with original.open("rb") as stream:
                    describe_preset(root, stream)
            if undescribed_design(root):
                with original.open("rb") as stream:
                    describe_design(root, stream)
            if undescribed_photo(root):
                with original.open("rb") as stream:
                    describe_photo(root, stream)
            if undescribed_sound(root):
                with original.open("rb") as stream:
                    describe_sound(root, stream)
            if root["ext"] == "webloc" and length <= 64 * 1024 and not url:
                with suppress(ValueError, OSError, TypeError, AttributeError, OverflowError):
                    link = plistlib.loads(original.read_bytes())
                    url = as_url(link.get("URL", ""))
            if url:
                root["group"] = "Links"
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
                    sibling = next((other for other in self.packs.values() if not other["members"] and not other.get("trashed")
                                    and other["origins"][0].startswith(path.split("/")[0] + "/")), {})
                    pack.update({field: sibling[field] for field in ("name", "rights", "usedIn", "documents", "notes", "tags")
                                 if field in sibling}, source=url or sibling.get("source", ""))
                known = prior or pack
                if self.integrity.problem(key):
                    # The damaged copy stays where it is, but the new one takes its place in the record.
                    known = {**known, "placements": {}}
                updated = self.store_original(original, path, key, known)
                # Adding a file again takes it out of the trash.
                restored = bool(updated.get("trashed"))
                if restored:
                    updated = {field: value for field, value in updated.items() if field != "trashed"}
                if copy.is_file() and not (self.directory(key) / "contents.zip").exists():
                    self.directory(key).mkdir(parents=True, exist_ok=True)
                    copy.replace(self.directory(key) / "contents.zip")
                if updated is not prior:
                    self.save(key, updated)
        self.integrity.repaired(key)
        self.extract(key)
        return key, prior is None or restored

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
        self.describe_designs(members, archive)
        self.describe_photos(members, archive)
        self.describe_sounds(members, archive)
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

    def describe_designs(self, members, archive):
        entries = archive.infolist()
        for item in members:
            if not undescribed_design(item):
                continue
            describe_design(item, None)
            if not item.get("locked") and item["size"] <= MAX_DESIGN:
                with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
                    with archive.open(entries[int(item["id"].partition("~")[2])]) as stream:
                        with unpacked(stream) as copy:
                            describe_design(item, copy)

    def describe_photos(self, members, archive):
        entries = archive.infolist()
        for item in members:
            if not undescribed_photo(item):
                continue
            describe_photo(item, None)
            if not item.get("locked"):
                with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
                    with archive.open(entries[int(item["id"].partition("~")[2])]) as stream:
                        describe_photo(item, stream)

    def describe_sounds(self, members, archive):
        entries = archive.infolist()
        for item in members:
            if not undescribed_sound(item):
                continue
            describe_sound(item, None)
            if not item.get("locked"):
                with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
                    with archive.open(entries[int(item["id"].partition("~")[2])]) as stream:
                        describe_sound(item, stream)

    def cover(self, asset_id, page=1):
        """A picture inside a design file or a sound. All of them are kept, because large files take a while to read."""
        key, _, item = self.get(asset_id)
        folder = self.directory(key) / "covers"
        name = asset_id.partition("~")[2] or "root"
        saved = folder / (name if page == 1 else f"{name}-{page}")
        if saved.is_file():
            return saved.read_bytes()
        with self.open(asset_id) as stream:
            if item["group"] == "Audio":
                pages = read_art(item["ext"], stream)
            elif key == asset_id:
                pages = read_pages(item["ext"], stream)
            else:
                with unpacked(stream) as copy:
                    pages = read_pages(item["ext"], copy)
        if not 1 <= page <= len(pages):
            raise KeyError(asset_id)
        # A full or read-only disk is no reason to show nothing.
        with suppress(OSError):
            for number, data in enumerate(pages, 1):
                write_bytes(folder / (name if number == 1 else f"{name}-{number}"), data)
        return pages[page - 1]

    def prepare_contents(self, key, pack):
        """Describe presets, design files, photos and sounds that were imported before Yadam read their contents."""
        items = pack["members"] or [pack["root"]]
        if not any(undescribed(item) or undescribed_design(item) or undescribed_photo(item) or undescribed_sound(item) for item in items):
            return
        items = [dict(item) for item in items]
        original = self.original(key, pack)
        if pack["members"]:
            with self.contents(key, pack) as archive:
                self.describe_presets(items, archive)
                self.describe_designs(items, archive)
                self.describe_photos(items, archive)
                self.describe_sounds(items, archive)
        else:
            with original.open("rb") as stream:
                if undescribed(items[0]):
                    describe_preset(items[0], stream)
                elif undescribed_design(items[0]):
                    describe_design(items[0], stream)
                elif undescribed_sound(items[0]):
                    describe_sound(items[0], stream)
                else:
                    describe_photo(items[0], stream)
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
                self.prepare_contents(key, pack)
            except (OSError, ValueError, BadZipFile) as error:
                print(f"Could not read {pack['root']['name']}: {error}", flush=True)
            # Types that became known since then have no copy yet, and the files of templates were sorted by type.
            projects = find_projects(pack["members"])
            missing = any((item["group"] in {"Design", "3D", "Add-ons"} or item["id"] in projects) and item["size"] and not item.get("locked") and not is_hidden(pack, item["id"])
                          and (item["id"] not in pack.get("extracted", {}) or item["id"] in projects and not pack["extracted"][item["id"]].startswith("Templates/"))
                          for item in pack["members"])
            if not pack["members"] or ("extracted" in pack and not missing):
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
        """Copy a pack's assets to <type>/unpacked/<source or family>/, leaving the ZIP as it is."""
        with self.extract_lock:
            with self.lock:
                pack = self.packs[key]
                shared = {path for other, value in self.packs.items() if other != key
                          for path in value.get("extracted", {}).values()}
            projects = find_projects(pack["members"])
            wanted = [item for item in pack["members"]
                      if (item["group"] in EXTRACTED or item["id"] in projects) and item["size"] and not item.get("locked") and not is_hidden(pack, item["id"])]
            if not wanted and not pack.get("extracted"):
                return
            folders = tidy_folders(pack["members"])
            wrapper = shared_folder(pack["members"]) if projects else 0
            before = pack.get("extracted", {})
            after = {}
            missing = sum(item["size"] for item in wanted if item["id"] not in before)
            if missing > shutil.disk_usage(self.archive).free:
                raise OSError("There is not enough free space to extract this pack.")
            with (self.contents(key, pack) if wanted else nullcontext()) as archive:
                entries = archive.infolist() if archive else []
                for item in wanted:
                    kind = item["group"]
                    if item["id"] in projects:
                        # A template only works while its files are where its pages expect them.
                        kind = "Templates"
                        place = [safe_name(pack["name"]), *map(safe_part, PurePosixPath(item["path"]).parent.parts[wrapper:])]
                    elif kind == "Fonts":
                        place = [safe_part(item["fontFamily"])]
                    else:
                        place = [safe_name(pack["name"]), *map(safe_part, filter(None, folders[item["id"]].split("/")))]
                    desired = self.archive.joinpath(kind, UNPACKED, *place, safe_part(item["name"]))
                    old = self.archive / before[item["id"]] if item["id"] in before else None
                    if old == desired and old.is_file():
                        after[item["id"]] = before[item["id"]]
                        continue
                    if not self.layout.unpacked_root(desired):
                        raise ValueError("The extracted files must remain inside the library's folder for unpacked files.")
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
                if not self.layout.unpacked_root(stale):
                    continue
                stale.unlink(missing_ok=True)
                self.layout.prune([stale], self.layout.unpacked_root)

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
                    if any(part.startswith(".") or part.casefold() in SYSTEM_FOLDERS for part in relative.parts) or path.is_symlink() or not path.is_file():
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
            if pack.get("trashed"):
                continue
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
            sources[source_id]["projects"] = find_projects([item for _, _, item in rows])
            folders = tidy_folders([item for _, _, item in rows])
            group_flat_presets([item for _, _, item in rows if item["group"] == "Presets"], folders)
            for key, pack, item in rows:
                if is_hidden(pack, item["id"]):
                    continue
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
        _, rows = self.entries()
        versions = self.versions.find(rows).get(asset_id, [])
        by_id = {row["id"]: (owner, row) for _, _, owner, row, _ in rows if row["id"] in versions}
        source_id, folder = next(((source["id"], folder) for source, _, _, row, folder in rows
                                  if row["id"] == asset_id), (key, ""))
        companion = None if item["preview"] else self.companion(item, [row for source, _, _, row, _ in rows if source["id"] == source_id])
        family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
        refs = {asset_id, *(["family:" + family] if family else []),
                *(["set:" + source_id] if item["group"] == "Presets" else []), "source:" + source_id}
        with self.lock:
            within = [{"id": entry_id, "name": entry["name"]} for entry_id, entry in self.collections.items()
                      if refs & set(entry["items"])]
        return {**{field: value for field, value in item.items() if field not in {"cover", "sound"}}, "source": self.source(source_id), "folder": folder, "collections": within,
                "tags": pack["edits"].get(asset_id, []) if key != asset_id else pack["tags"],
                "archivePath": pack.get("extracted", {}).get(asset_id) or next(iter(pack.get("placements", {}).values()), ""),
                "companion": companion,
                "colors": self.pictures.colors(asset_id),
                **({"sound": self.sounds.details(pack, item)} if item["group"] == "Audio" else {}),
                **({"model": self.models.facts(asset_id)} if item["preview"] == "model" else {}),
                "versions": [{**{field: by_id[version][1][field] for field in ("id", "name", "ext", "group", "size", "preview", "locked", "pdf", "pages") if field in by_id[version][1]},
                              "added": by_id[version][0].get("added", "")} for version in versions]}

    @staticmethod
    def companion(item, others):
        """A picture or video that shows what is in a file, for files that cannot be shown themselves."""
        own = next((PurePosixPath(other["path"]) for other in others if other["id"] == item["id"]), PurePosixPath(item["path"]))
        shown = [(PurePosixPath(other["path"]), other) for other in others if other["preview"] in {"image", "pdf", "video"} and not other.get("locked")]
        found = next((other for path, other in shown if path.with_suffix("") == own.with_suffix("")), None)
        if not found and item["group"] == "Adobe":
            # Templates for After Effects and Premiere often come with one preview for the whole pack.
            near = [(-len(path.parent.parts), other) for path, other in shown if other["name"].casefold().startswith("preview") and own.is_relative_to(path.parent)]
            found = min(near, key=lambda entry: entry[0])[1] if near else None
        return found and {"id": found["id"], "preview": found["preview"]}

    def font_family(self, key):
        with self.lock:
            packs = list(self.packs.values())
        variants = [item for pack in packs for item in (pack["root"], *pack["members"])
                    if item.get("fontFamily") and family_key(item["fontFamily"]) == key and not is_hidden(pack, item["id"])]
        if not variants:
            raise KeyError(key)
        described = describe_family(key, variants, variants)
        return {"id": described["id"], "family": described["family"]}

    def overview(self):
        sources, rows = self.entries()
        groups = {}
        with self.lock:
            along = Extras(self.collections)
        extras = {}
        apps = {}
        recent = {}
        tags = {}
        counts = {source_id: {} for source_id in sources}
        packs = {}
        refs = set()
        versions = self.versions.find(rows)
        for source, key, pack, item, folder in rows:
            refs |= refs_of(source, item)
            kind = item["group"]
            family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
            unit = family or versions.get(item["id"], [item["id"]])[0]
            if kind in BUNDLED and (project := project_of(source, item)):
                kind, unit = "Templates", "project:" + project["id"]
            counts[source["id"]].setdefault(kind, set()).add(unit)
            (extras if kind == item["group"] and along.has(key, pack, item) else groups).setdefault(kind, set()).add(unit)
            if item["ext"] in APP_OF and kind == item["group"]:
                apps.setdefault(APP_OF[item["ext"]], set()).add(unit)
            if source["id"] not in recent and not item.get("locked") and (item["preview"] in {"image", "video", "font"} or item["preview"] == "model" and self.models.facts(item["id"])):
                recent[source["id"]] = (source, pack, item, folder)
            packs.setdefault(source["id"], pack)
            for tag in item_tags(pack, item):
                tags.setdefault(tag, set()).add(unit)
        with self.lock:
            collections = [{"id": key, "name": value["name"], "description": value["description"],
                            "count": len(refs & set(value["items"]))} for key, value in self.collections.items()
                           if key != FAVORITES or refs & set(value["items"])]
            favorites = self.collections.get(FAVORITES, {}).get("items", [])
        return {
            "files": len(rows),
            "trash": self.trash.count(),
            "groups": {kind: len(units) for kind, units in groups.items()},
            "extras": {kind: len(units) for kind, units in extras.items()},
            "apps": {app: len(units) for app, units in apps.items()},
            "recent": [{"id": entry[0]["id"], "name": entry[0]["name"], "item": self.summary(*entry)}
                       for entry in sorted(recent.values(), key=lambda entry: entry[0]["added"], reverse=True)[:RECENT]],
            "tags": {tag: len(units) for tag, units in sorted(tags.items())},
            "sources": sorted(({
                "id": source["id"], "name": source["name"], "added": source["added"],
                "groups": {kind: len(units) for kind, units in counts[source["id"]].items()},
                "rights": packs[source["id"]].get("rights", {}),
                "detected": packs[source["id"]].get("detected", {}),
            } for source in sources.values() if not source["single"]), key=lambda source: source["name"].casefold()),
            "collections": sorted(collections, key=lambda entry: (entry["id"] != FAVORITES, entry["name"].casefold())),
            "favorites": favorites,
            "searches": self.searches.list(),
            "expiring": expiring(rows),
        }

    tags = staticmethod(item_tags)

    def summary(self, source, pack, item, folder):
        """An asset as lists show it."""
        rights = pack.get("rights", {})
        result = {field: value for field, value in item.items() if field not in {"fontDetails", "path", "inferred", "cover", "photo", "sound"}}
        result.update(tags=item_tags(pack, item), folder=folder, source={field: source[field] for field in ("id", "name", "single")},
                      usage=rights.get("usage", ""), expires=rights.get("expires", ""))
        if item["group"] == "Audio":
            result["sound"] = self.sounds.details(pack, item)
        if item["preview"] == "model":
            result["drawn"] = self.models.facts(item["id"]) is not None
        if item.get("fontDetails"):
            details = item["fontDetails"]
            result["credit"] = details.get("Designer") or details.get("Manufacturer") or ""
        if item.get("fontFamily"):
            result["fontKey"] = family_key(item["fontFamily"])
        return result

    def browse(self, query):
        def param(name):
            return query.get(name, [""])[0]
        search = param("q").casefold().split()
        area = AREAS.get(param("area"))
        group, source_id, folder, tag, usage, app, camera, year, color, similar = (
            param(name) for name in ("group", "source", "folder", "tag", "usage", "app", "camera", "year", "color", "similar"))
        project_id = param("project")
        inside = {}
        likeness = self.pictures.similar(similar) if similar else {}
        example = self.get(similar)[2] if similar else None
        try:
            page = max(1, int(param("page") or 1))
        except ValueError:
            page = 1
        every_source, rows = self.entries()
        collection = None
        if param("collection"):
            with self.lock:
                collection = self.collections.get(param("collection"))
                if not collection and param("collection") != FAVORITES:
                    raise KeyError(param("collection"))
                collection = collection or {"name": "Favorites", "description": "", "items": []}
        # Assets in the trash keep their place in a collection, but do not count.
        refs = set(collection["items"]) & set().union(*(refs_of(row[0], row[3]) for row in rows)) if collection else set()
        matches = []
        families = {}
        matching_families = {}
        preset_totals = {}
        matching_presets = {}
        matching_projects = {}
        model_totals = {}
        matching_models = {}
        groups, sources, folders, tags, usages, apps, cameras, years, colors = {}, {}, {}, {}, {}, {}, {}, {}, {}
        chosen_sound = {facet: value for facet in FACETS if (value := param(facet))}
        sounds = {facet: {} for facet in FACETS}
        rights = []
        versions = self.versions.find(rows)
        shown = {}
        # Whoever asks for something in particular sees all of it.
        in_general = (group or area) and not (source_id or project_id or collection or similar or search or tag)
        with self.lock:
            along = Extras(self.collections)
        extras = set()
        for source, key, pack, item, place in rows:
            if source_id and source["id"] != source_id:
                continue
            if similar and item["id"] not in likeness:
                continue
            project = project_of(source, item)
            if project_id:
                if not project or project["id"] != project_id:
                    continue
                inside = {"id": project_id, "name": project["name"] or source["name"], "source": {field: source[field] for field in ("id", "name", "single")}}
            family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
            kind = item["group"]
            in_set = kind == "Presets" and not source["single"]
            if in_set:
                preset_totals[source["id"]] = preset_totals.get(source["id"], 0) + 1
            in_models = kind == "3D" and bool(pack["members"])
            if in_models:
                model_totals[source["id"]] = model_totals.get(source["id"], 0) + 1
            if collection and not refs & {item["id"], "source:" + source["id"], "family:" + family, "set:" + source["id"] if in_set else "",
                                              "project:" + project["id"] if project else ""}:
                continue
            unit = family or versions.get(item["id"], [item["id"]])[0]
            # A template is one entry, unless someone looks into it or collected one of its files.
            bundled = project and kind in BUNDLED and not project_id and not similar and not (collection and not refs & {"project:" + project["id"], "source:" + source["id"]})
            if bundled:
                kind, unit = "Templates", "project:" + project["id"]
            wanted = kind not in LISTED if group == "Files" else kind == group if group else not area or kind in area
            if in_general and wanted and not bundled and along.has(key, pack, item):
                extras.add(unit)
                if not param("extras"):
                    continue
            if collection:
                rights.append((pack.get("rights", {}).get("usage", ""), pack.get("rights", {}).get("expires", "")))
            photo = item.get("photo", {})
            result = self.summary(source, pack, item, place)
            own_tags = result["tags"]
            sound = result.get("sound")
            if family:
                families.setdefault(family, []).append(result)
            haystack = " ".join([source["name"], pack["root"]["name"], pack["source"], pack["notes"], item["path"], kind,
                                 item.get("fontFamily", ""), item.get("fontStyle", ""), photo.get("camera", ""), photo.get("lens", ""), *own_tags,
                                 *([sound["title"], sound["artist"], sound["album"], *(name for category in CATEGORIES for name in sound[category])] if sound else [])]).casefold()
            if not all(word in haystack for word in search):
                continue
            own_app = APP_OF.get(item["ext"], "")
            if wanted and (not app or app == own_app):
                usages.setdefault(result["usage"] or "none", set()).add(unit)
            if usage and (result["usage"] or "none") != usage:
                continue
            # Each facet counts what choosing it would show, so it ignores its own current choice.
            groups.setdefault(kind, set()).add(unit)
            if not wanted:
                continue
            if own_app:
                apps.setdefault(own_app, set()).add(unit)
            if app and app != own_app:
                continue
            taken = photo.get("taken", "")[:4]
            for value, chosen, counts in ((photo.get("camera", ""), not year or year == taken, cameras),
                                          (taken, not camera or camera == photo.get("camera"), years)):
                if value and chosen:
                    counts.setdefault(value, set()).add(unit)
            if (camera and camera != photo.get("camera")) or (year and year != taken):
                continue
            own_facets = self.sounds.facets(sound) if sound else {}
            missed = [facet for facet, value in chosen_sound.items() if value not in own_facets.get(facet, [])]
            for facet, names in own_facets.items():
                if not set(missed) - {facet}:
                    for name in names:
                        sounds[facet].setdefault(name, set()).add(unit)
            if missed:
                continue
            own_colors = {} if bundled else self.pictures.colors(item["id"])
            for name in own_colors:
                colors.setdefault(name, set()).add(unit)
            if color and color not in own_colors:
                continue
            sources.setdefault((source["name"], source["id"]), set()).add(unit)
            for path in ([] if bundled else [place] if family else parents(place)):
                folders.setdefault(path, set()).add(unit)
            for name in own_tags:
                tags.setdefault(name, set()).add(unit)
            if folder and place != folder and not place.startswith(folder + "/"):
                continue
            if tag and tag not in own_tags:
                continue
            if bundled:
                matching_projects.setdefault(unit, (project, result))
            elif family:
                matching_families.setdefault(family, []).append(result)
            elif in_set and not source_id:
                matching_presets.setdefault(source["id"], []).append(result)
            elif in_models and not source_id and not project_id and not similar:
                matching_models.setdefault(source["id"], (pack, []))[1].append(result)
            elif item["id"] in versions:
                shown[item["id"]] = {**result, "versions": len(versions[item["id"]])}
            else:
                matches.append(result)
        for family, candidates in matching_families.items():
            matches.append(describe_family(family, families[family], candidates))
        # The newest version that matches stands for the others.
        matches.extend(result for asset_id, result in shown.items() if next(version for version in versions[asset_id] if version in shown) == asset_id)
        matches.extend({"id": unit, "name": project["name"] or result["source"]["name"], "group": "Templates", "ext": "", "folder": "",
                        **{field: result[field] for field in ("source", "usage", "expires")},
                        "project": {field: project[field] for field in ("id", "files", "pages", "cover")}} for unit, (project, result) in matching_projects.items())
        found = len(matches)
        sets = 0
        for key, presets in matching_presets.items():
            found += len(presets)
            # A pack is one entry while all of it matches. Otherwise the matching presets are what was asked for.
            if len(presets) == preset_totals[key] and (not collection or refs & {"set:" + key, "source:" + key}):
                sets += 1
                matches.append({"id": "set:" + key, "name": every_source[key]["name"], "group": "Presets", "ext": "", "folder": "",
                                **{field: presets[0][field] for field in ("source", "usage", "expires")},
                                "set": describe_set(every_source[key], presets)})
            else:
                matches.extend(presets)

        for key, (pack, models) in matching_models.items():
            found += len(models)
            # The same rule as for presets. A single model is no pack.
            if 1 < len(models) == model_totals[key] and (not collection or "source:" + key in refs):
                sets += 1
                matches.append({"id": "source:" + key, "name": every_source[key]["name"], "group": "3D", "ext": "", "folder": "",
                                **{field: models[0][field] for field in ("source", "usage", "expires")},
                                "models": describe_models(key, models, pack)})
            else:
                matches.extend(models)

        def order(item):
            loose_set = item["group"] == "Presets" and not source_id and not item.get("set")
            # The best match comes first when looking for something in particular.
            rank = likeness.get(item["id"], 0) if similar else -self.pictures.colors(item["id"]).get(color, 0) if color else 0
            return (GROUP_ORDER.get(item["group"], len(GROUP_ORDER)), rank, loose_set and 1 + item["source"]["single"],
                    natural(item["source"]["name"]) if loose_set and not item["source"]["single"] else [],
                    natural(item["folder"]) if (source_id or project_id or loose_set) and not item.get("family") else [],
                    # Files that can only be listed would tear the gallery apart.
                    item["group"] == "3D" and "models" not in item,
                    item["group"] in {"Design", "3D", "Add-ons"} and "models" not in item and not item["preview"] or item["group"] == "Templates" and "project" not in item,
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
                "apps": {name: len(units) for name, units in sorted(apps.items())},
                "colors": {name: len(colors[name]) for name in COLORS if name in colors},
                "sounds": {facet: {name: len(units[name]) for name in self.sounds.order(facet, units)} for facet, units in sounds.items()},
                "project": inside or None,
                "extras": len(extras),
                "similar": example and {"id": similar, "name": example["name"]},
                "cameras": {name: len(units) for name, units in sorted(cameras.items(), key=lambda entry: entry[0].casefold())},
                "years": {name: len(units) for name, units in sorted(years.items(), reverse=True)},
                "usages": {name: len(units) for name, units in usages.items()},
                "collection": collection and {"id": param("collection"), "name": collection["name"],
                                              "description": collection["description"], "count": len(refs), "restrictions": restrictions(rights)}}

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
            if not files or not all(map(self.layout.raw_root, files)):
                return "It is stored in the layout of an earlier version."
            notes = target["notes"] if pack["notes"] in target["notes"] else f"{target['notes']}\n{pack['notes']}".strip()
            tags = list(dict.fromkeys([*target["edits"].get(member_id, []), *pack["tags"]]))
            self.save(archive_key, {**target, **{field: pack[field] for field in ("rights", "source") if pack.get(field)}, "notes": notes,
                                    "usedIn": list(dict.fromkeys([*target.get("usedIn", []), *pack.get("usedIn", [])])),
                                    "documents": list(dict.fromkeys([*target.get("documents", []), *pack.get("documents", [])])),
                                    **({"sounds": {**target.get("sounds", {}), member_id: pack["sounds"][key]}} if key in pack.get("sounds", {}) else {}),
                                    "edits": {**target["edits"], **({member_id: tags} if tags else {})}})
            self.replace_reference(key, member_id)
            (self.directory(key) / "metadata.json").unlink()
            for folder in ("covers", "small"):
                shutil.rmtree(self.directory(key) / folder, ignore_errors=True)
            del self.packs[key]
            for path in files:
                path.unlink(missing_ok=True)
            # Only an empty folder can be removed this way.
            with suppress(OSError):
                self.directory(key).rmdir()
            self.layout.prune(files, self.layout.raw_root)
        return ""

    def replace_reference(self, before, after):
        self.versions.replace(before, after)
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
            entry = self.collections.get(key) or ({"name": "Favorites", "description": "", "items": []} if key == FAVORITES else self.collections[key])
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
