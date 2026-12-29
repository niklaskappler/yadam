import argparse
from contextlib import contextmanager, suppress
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
from urllib.parse import parse_qs, quote, unquote, urlsplit
from zipfile import BadZipFile, ZipFile

from font_names import family_key, font_identity

ROOT = Path(__file__).resolve().parent
CHUNK = 1024 * 1024
PAGE_SIZE = 48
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
        inbox.mkdir(parents=True, exist_ok=True)
        if archive == inbox or archive in inbox.parents or inbox in archive.parents:
            raise ValueError("The archive and input folder must be separate, non-nested locations.")
        self.lock = Lock()
        self.packs = {}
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
                with ZipFile(original) as archive:
                    entries = archive.infolist()
                    for item in missing:
                        if item.get("locked") or not 0 < item["size"] <= MAX_FONT:
                            continue
                        with suppress(BadZipFile, RuntimeError, NotImplementedError, OSError, IndexError):
                            with archive.open(entries[int(item["id"].partition("~")[2])]) as stream:
                                describe_font(item, stream)

    def save(self, key, pack):
        directory = self.directory(key)
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as out:
            temporary = Path(out.name)
            try:
                json.dump(pack, out, ensure_ascii=False, indent=2)
                out.close()
                temporary.replace(directory / "metadata.json")
            finally:
                temporary.unlink(missing_ok=True)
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
        return {**pack, "origins": list(dict.fromkeys([*pack["origins"], relative])),
                "placements": {**placements, relative: destination.relative_to(self.archive).as_posix()}}

    def add(self, source, length, path, url=""):
        path = import_path(path)
        name = name_only(path)
        with tempfile.TemporaryDirectory(prefix=".import-", dir=self.archive) as staged:
            stage = Path(staged)
            original = stage / "original" / name
            original.parent.mkdir()
            digest = sha256()
            with original.open("wb") as target:
                remaining = length
                while remaining:
                    data = source.read(min(CHUNK, remaining))
                    if not data:
                        raise ValueError("The file ended before its reported size.")
                    digest.update(data)
                    target.write(data)
                    remaining -= len(data)
            key = digest.hexdigest()
            with original.open("rb") as copy:
                if sha256_file(copy) != key:
                    raise OSError("The archive copy failed verification.")
            root = asset(key, name, length, "", str(PurePosixPath(path).parent))
            if root["group"] == "Fonts":
                with original.open("rb") as stream:
                    describe_font(root, stream)
            if root["ext"] == "webloc" and length <= 64 * 1024 and not url:
                with suppress(ValueError, OSError, TypeError, AttributeError, OverflowError):
                    link = plistlib.loads(original.read_bytes())
                    url = as_url(link.get("URL", ""))
            if url:
                root["group"] = "Design"
            pack = {"root": root, "origins": [path], "source": url, "notes": "",
                    "tags": [], "edits": {}, "members": [], "warning": ""}
            if root["ext"] == "zip":
                try:
                    with ZipFile(original) as archive:
                        for index, info in enumerate(archive.infolist()):
                            entry = info.filename
                            if info.is_dir() or not name_only(entry) or entry.startswith("__MACOSX/") or name_only(entry).startswith("."):
                                continue
                            item = asset(f"{key}~{index}", entry, info.file_size, name, Path(path).stem)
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
                            pack["members"].append(item)
                except (BadZipFile, ValueError, NotImplementedError):
                    pack["warning"] = "This ZIP was archived, but its directory could not be read."
            with self.lock:
                prior = self.packs.get(key)
                updated = self.store_original(original, path, key, prior or pack)
                if updated is not prior:
                    self.save(key, updated)
            return key, prior is None

    def scan(self):
        def run():
            added = skipped = 0
            errors = []
            try:
                for path in self.inbox.rglob("*"):
                    relative = path.relative_to(self.inbox)
                    if any(part.startswith(".") for part in relative.parts) or path.is_symlink() or not path.is_file():
                        continue
                    try:
                        with path.open("rb") as source:
                            _, created = self.add(source, os.fstat(source.fileno()).st_size, relative.as_posix())
                        added += created
                        skipped += not created
                    except (OSError, ValueError) as error:
                        errors.append(f"{relative}: {error}")
            except OSError as error:
                errors.append(str(error))
            finally:
                self.scan_state = {"running": False, "added": added, "skipped": skipped, "errors": errors}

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

    def detail(self, asset_id):
        key, pack, item = self.get(asset_id)
        root = pack["root"]
        members = pack["members"]
        companion = next((candidate["id"] for candidate in members
                          if candidate["preview"] in {"image", "pdf"}
                          and candidate["path"].rsplit(".", 1)[0] == item["path"].rsplit(".", 1)[0]), "")
        return {**item, "root": root, "source": pack["source"], "notes": pack["notes"],
                "tags": pack["tags"], "assetTags": pack["edits"].get(asset_id, []),
                "origins": pack["origins"], "archivePaths": list(pack.get("placements", {}).values()),
                "warning": pack["warning"], "companion": companion,
                "members": len(members), "rightsFiles": [member for member in members if member["rights"]][:20]}

    def font_family(self, key):
        with self.lock:
            packs = list(self.packs.values())
        variants = [item for pack in packs for item in (pack["root"], *pack["members"])
                    if item.get("fontFamily") and family_key(item["fontFamily"]) == key]
        if not variants:
            raise KeyError(key)
        described = describe_family(key, variants, variants)
        return {"id": described["id"], "family": described["family"]}

    def browse(self, query):
        search = query.get("q", [""])[0].casefold().split()
        group = query.get("group", [""])[0]
        collection = query.get("collection", [""])[0].casefold()
        preset_collection = query.get("presetCollection", [""])[0]
        package = query.get("pack", [""])[0]
        folder = query.get("folder", [""])[0]
        try:
            page = max(1, int(query.get("page", ["1"])[0]))
        except ValueError:
            page = 1
        with self.lock:
            packs = list(self.packs.items())
        groups = {}
        collections = {}
        preset_collections = {}
        folders = set()
        matches = []
        families = {}
        all_font_families = set()
        matching_families = {}
        for key, pack in packs:
            base = " ".join([pack["root"]["name"], pack["source"], pack["notes"], *pack["origins"]])
            locations = [PurePosixPath(origin).parent for origin in pack["origins"]]
            for location in locations:
                folders.update(parent.as_posix() for parent in (location, *location.parents) if parent.parts)
            location = next((path for path in locations if (
                not path.parts if folder == "." else path.is_relative_to(folder)
            )), None) if folder else locations[0]
            in_folder = location is not None
            location = location if in_folder else locations[0]
            for item in (pack["root"], *pack["members"]):
                kind = item["group"]
                preset_groups = {}
                if kind == "Presets":
                    if item["pack"]:
                        preset_groups = {"zip:" + key: Path(pack["root"]["name"]).stem}
                    else:
                        preset_groups = {
                            "folder:" + path.as_posix(): path.as_posix() if path.parts else "Loose presets"
                            for path in locations
                        }
                    for preset_key, name in preset_groups.items():
                        entry = preset_collections.setdefault(preset_key, {"id": preset_key, "name": name, "count": 0})
                        entry["count"] += 1
                groups[kind] = groups.get(kind, 0) + 1
                tags = sorted(set([*item["inferred"], *pack["tags"], *pack["edits"].get(item["id"], [])]), key=str.casefold)
                family = family_key(item["fontFamily"]) if item.get("fontFamily") else ""
                result = {field: value for field, value in item.items() if field != "fontDetails"}
                result.update(tags=tags, linked=bool(pack["source"] and item["ext"] == "webloc"),
                              location="/" if not location.parts else location.as_posix())
                if family and not package:
                    all_font_families.add(family)
                    if in_folder:
                        families.setdefault(family, []).append(result)
                if family:
                    result["fontKey"] = family
                for tag in tags:
                    collections.setdefault(tag, set()).add(family or item["id"])
                if (not in_folder or (group and group != kind) or (package and package != key)
                        or (preset_collection and preset_collection not in preset_groups)
                        or (collection and collection not in {tag.casefold() for tag in tags})):
                    continue
                haystack = " ".join([base, item["path"], kind, item.get("fontFamily", ""),
                                     item.get("fontStyle", ""), *tags]).casefold()
                if all(word in haystack for word in search):
                    if family and not package:
                        matching_families.setdefault(family, []).append(result)
                    else:
                        matches.append(result)
        for family, candidates in matching_families.items():
            matches.append(describe_family(family, families[family], candidates))
        if "Fonts" in groups and not package:
            groups["Fonts"] = len(all_font_families)
        matches.sort(key=lambda item: (item.get("family", {}).get("name", item["name"]).casefold(), item["id"]))
        start = (page - 1) * PAGE_SIZE
        return {"items": matches[start:start + PAGE_SIZE], "matches": len(matches), "total": sum(groups.values()),
                "packs": len(packs), "groups": groups, "collections": {tag: len(ids) for tag, ids in collections.items()},
                "folders": sorted(folders, key=str.casefold),
                "presetCollections": sorted(preset_collections.values(), key=lambda entry: entry["name"].casefold()),
                "pageSize": PAGE_SIZE}

    def edit(self, asset_id, fields):
        with self.lock:
            key = asset_id.partition("~")[0]
            pack = self.packs[key]
            if key != asset_id and not any(member["id"] == asset_id for member in pack["members"]):
                raise KeyError(asset_id)
            source = fields.get("source", "").strip()
            if source and not as_url(source):
                raise ValueError("Enter a complete source URL beginning with http:// or https://.")
            tags = list(dict.fromkeys(tag.strip() for tag in fields.get("tags", "").split(",") if tag.strip()))
            updated = {**pack, "source": source, "notes": fields.get("notes", "").strip()}
            if key == asset_id:
                updated["tags"] = tags
            else:
                updated["edits"] = {**pack["edits"], asset_id: tags}
            self.save(key, updated)

    @contextmanager
    def open(self, asset_id):
        key, pack, item = self.get(asset_id)
        original = self.original(key, pack)
        if key == asset_id:
            with original.open("rb") as source:
                yield source
        else:
            with ZipFile(original) as archive:
                with archive.open(archive.infolist()[int(asset_id.partition("~")[2])]) as source:
                    yield source


def sha256_file(stream):
    digest = sha256()
    for data in iter(lambda: stream.read(CHUNK), b""):
        digest.update(data)
    return digest.hexdigest()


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
                elif path.startswith("/api/assets/"):
                    self.json(library.detail(path.rsplit("/", 1)[1]))
                elif path.startswith("/api/fonts/"):
                    self.json(library.font_family(unquote(path.rsplit("/", 1)[1])))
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
            elif self.command == "PUT" and path == "/api/upload":
                length = int(self.headers.get("Content-Length", "-1"))
                relative = query.get("path", [""])[0]
                if length < 0:
                    raise ValueError("A file size is required.")
                key, added = library.add(self.rfile, length, relative)
                self.json({"id": key, "added": added}, 201 if added else 200)
            elif self.command == "POST" and path.startswith("/api/assets/"):
                library.edit(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
            elif self.command == "POST" and path == "/api/links":
                fields = self.fields()
                title, url = fields.get("title", "").strip(), as_url(fields.get("url", "").strip())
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
        if not isinstance(value, dict) or not all(isinstance(field, str) for field in value.values()):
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
        print(f"Archive service ready on port {server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
