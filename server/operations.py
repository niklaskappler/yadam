"""What people do on the Files page: new folders, move, copy, rename and trash. The structure of the library stays as it is."""

from collections import Counter
from contextlib import suppress
import os
from pathlib import PurePosixPath

from .archives import sha256_file
from .fields import text
from .files import install
from .folders import area, files_on_disk, is_fixed, is_old, is_writable, permissions, trashed_places
from .formats import MAIN_GROUPS, import_path
from .layout import RAW, kind_of
from .sources import safe_part

# Operating systems leave these in folders that people open. They say nothing about the files.
LITTER = {".DS_Store", "Thumbs.db", "desktop.ini"}


def path_field(fields, name):
    value = fields.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError(f"Invalid value for {name}.")
    path = import_path(value)
    try:
        area(path)
    except KeyError:
        raise ValueError(f"{path} is not part of the library.") from None
    return path


def path_fields(fields):
    """Without those that are inside another one, since they go with it."""
    values = fields.get("paths")
    if not isinstance(values, list) or not values:
        raise ValueError("Select something first.")
    paths = {path_field({"paths": value}, "paths") for value in values}
    return sorted(path for path in paths if not any(parent.as_posix() in paths for parent in PurePosixPath(path).parents))


def name_field(fields):
    name = text(fields, "name")
    if not name:
        raise ValueError("Enter a name.")
    if name.startswith(".") or safe_part(name) != name:
        raise ValueError('A name cannot start or end with a dot, or contain / \\ : * ? " < > |')
    return name


def taken(path):
    return path.exists() or path.is_symlink()


def numbered(path, folder=False):
    """The path itself, then the same name with a number."""
    yield path
    stem, suffix = (path.name, "") if folder else (path.stem, path.suffix)
    number = 2
    while True:
        yield path.with_name(f"{stem} {number}{suffix}")
        number += 1


class Operations:
    def __init__(self, library):
        self.library = library
        self.archive = library.archive

    def folder(self, path):
        """A folder that people can put something into."""
        if is_old(path):
            raise ValueError("Sort your files into the new folders first. The button for it is at the top of Files.")
        if not is_writable(path):
            raise ValueError("Choose a folder inside raw. Yadam fills unpacked itself, and the folders above have a fixed structure.")
        full = self.archive / path
        if not full.is_dir():
            raise ValueError(f"{path} no longer exists.")
        self.inside(full)
        return full

    def inside(self, path):
        """Links must not lead out of the library."""
        parts = path.relative_to(self.archive).parts
        if path.resolve() != self.archive.joinpath(*parts) and not self.library.layout.raw_root(path):
            raise ValueError(f"{path.relative_to(self.archive)} leads out of the library.")

    def create(self, fields):
        parent, name = self.folder(path_field(fields, "path")), name_field(fields)
        path = parent / name
        try:
            path.mkdir()
        except FileExistsError:
            place = path.relative_to(self.archive).as_posix() + "/"
            hidden = any(entry.startswith(place) for entry in trashed_places(self.library)) and not any(entry.startswith(place) for entry in files_on_disk(self.library))
            raise ValueError(f"A folder named {name} still holds files that are in the trash." if hidden else f"{name} already exists here.") from None
        return {"path": path.relative_to(self.archive).as_posix()}

    def chosen(self, paths, files):
        """The files in each path. A path is a file, or a folder with everything in it."""
        result = {}
        for path in paths:
            if path in files:
                result[path] = [path]
            elif (self.archive / path).is_dir() and not (self.archive / path).is_symlink():
                self.inside(self.archive / path)
                result[path] = [place for place in files if place.startswith(path + "/")]
            else:
                raise ValueError(f"{path} no longer exists.")
        return result

    def check(self, chosen, files, target):
        """Refuse everything before anything has moved."""
        kind = target.split("/")[0]
        for path, places in chosen.items():
            if not permissions(path, path not in files)["movable"]:
                raise ValueError(f"{path} belongs to the structure of the library and stays where it is." if path not in files and is_fixed(path)
                                 else f"{PurePosixPath(path).name} was unpacked from an archive and stays with it. Collections can group it with other files.")
            if target == path or target.startswith(path + "/"):
                raise ValueError(f"{PurePosixPath(path).name} cannot go into itself.")
            for place in places:
                _, pack, _, _ = files[place][0]
                own = kind_of(pack)
                # Licenses, stylesheets, links and other files can go with whatever they belong to.
                if own in MAIN_GROUPS and own not in {kind, "Templates"}:
                    raise ValueError(f"{PurePosixPath(place).name} belongs to {own}. Choose a folder in {own}/{RAW}.")

    def transfer(self, fields, copy):
        target = path_field(fields, "to")
        folder = self.folder(target)
        files = files_on_disk(self.library)
        chosen = self.chosen(path_fields(fields), files)
        self.check(chosen, files, target)
        done, kept = [], []
        for path, places in chosen.items():
            source = self.archive / path
            if source.parent == folder and not copy:
                continue
            if path in files:
                try:
                    done.append(self.place(path, files[path][0][1]["root"]["id"], folder / source.name, copy))
                except (OSError, ValueError) as error:
                    kept.append({"path": path, "reason": str(error)})
                continue
            new = next(new for new in numbered(folder / source.name, folder=True) if not taken(new))
            done.append(self.place_folder(source, new, places, files, copy, kept))
        return {"paths": done, "kept": kept}

    def place_folder(self, source, new, places, files, copy, kept):
        new.mkdir()
        trashed = trashed_places(self.library)
        # Empty folders are part of what someone made, so they come along.
        for current, names, _ in os.walk(source):
            names[:] = [name for name in names if not os.path.islink(os.path.join(current, name))]
            for name in names:
                inner = os.path.join(current, name)
                place = os.path.relpath(inner, self.archive).replace(os.sep, "/") + "/"
                if any(entry.startswith(place) for entry in places) or not any(entry.startswith(place) for entry in trashed):
                    (new / os.path.relpath(inner, source)).mkdir(parents=True, exist_ok=True)
        for place in places:
            path = self.archive / place
            try:
                self.place(place, files[place][0][1]["root"]["id"], new / path.relative_to(source), copy)
            except (OSError, ValueError) as error:
                kept.append({"path": place, "reason": str(error)})
        if not copy:
            self.clear(source, kept)
        return new.relative_to(self.archive).as_posix()

    def place(self, place, key, desired, copy, exact=False):
        """Put one original somewhere else. The new file and the record are safe before the old file goes."""
        library = self.library
        source = self.archive / place
        with library.lock:
            pack = library.packs.get(key)
            if not pack or pack.get("trashed") or place not in pack.get("placements", {}).values() or not source.is_file():
                raise ValueError(f"{source.name} is no longer there.")
            if not library.layout.raw_root(source) or not library.layout.raw_root(desired):
                raise ValueError("Files must remain inside the library's folders for originals.")
            for target in [desired] if exact else numbered(desired):
                with suppress(FileExistsError):
                    install(source, target, key)
                    break
            else:
                raise ValueError(f"{desired.name} already exists here.")
            new = target.relative_to(self.archive).as_posix()
            placements = pack["placements"]
            if copy:
                name = next(name.relative_to(self.archive).as_posix() for name in numbered(target) if name.relative_to(self.archive).as_posix() not in placements)
                placements = {**placements, name: new}
            else:
                placements = {origin: new if entry == place else entry for origin, entry in placements.items()}
            try:
                library.save(key, {**pack, "placements": placements})
            except BaseException:
                target.unlink()
                raise
            if not copy:
                source.unlink()
        return new

    def rename(self, fields):
        path, name = path_field(fields, "path"), name_field(fields)
        files = files_on_disk(self.library)
        source = self.archive / path
        chosen = self.chosen([path], files)
        if is_old(path):
            self.folder(path)
        self.check(chosen, files, path.split("/")[0])
        if path in files and PurePosixPath(name).suffix.casefold() != source.suffix.casefold():
            # The ending says what kind of file it is.
            name += source.suffix
        new = source.with_name(name)
        if new == source:
            return {"path": path}
        kept = []
        if taken(new) and new.samefile(source):
            self.respell(source, new, chosen[path], files)
        elif taken(new):
            raise ValueError(f"{name} already exists here.")
        elif path in files:
            self.place(path, files[path][0][1]["root"]["id"], new, False, exact=True)
        else:
            self.place_folder(source, new, chosen[path], files, False, kept)
        if kept:
            raise ValueError(kept[0]["reason"])
        if path in files:
            self.name_record(files[path][0][1]["root"]["id"], name)
        return {"path": new.relative_to(self.archive).as_posix()}

    def respell(self, source, new, places, files):
        """"logo" to "Logo" is the same file on most Macs, so the old path keeps working until the records follow."""
        with self.library.lock:
            source.rename(new)
            for place in places:
                key = files[place][0][1]["root"]["id"]
                pack = self.library.packs[key]
                moved = (new / (self.archive / place).relative_to(source)).relative_to(self.archive).as_posix()
                self.library.save(key, {**pack, "placements": {origin: moved if entry == place else entry for origin, entry in pack["placements"].items()}})

    def name_record(self, key, name):
        """The rest of Yadam shows the new name too, unless the file is also somewhere else under the old one."""
        with self.library.lock:
            pack = self.library.packs.get(key)
            if pack and len(set(pack["placements"].values())) == 1:
                self.library.save(key, {**pack, "root": {**pack["root"], "name": name}})

    def remove(self, fields):
        """Files go to the trash. Only an additional copy of a file is deleted, after checking that the other one is intact."""
        files = files_on_disk(self.library)
        paths = path_fields(fields)
        chosen = self.chosen(paths, files)
        for path in chosen:
            if not permissions(path, path not in files)["removable"]:
                raise ValueError(f"{path} belongs to the structure of the library and cannot be deleted.")
        places = {place for found in chosen.values() for place in found}
        refs, kept, copies = [], [], 0
        for place in sorted(places):
            for _, pack, item, _ in files[place]:
                if item["id"] != pack["root"]["id"]:
                    refs.append(item["id"])
                    continue
                others = {entry for entry in pack["placements"].values() if entry not in places}
                if not others:
                    refs.append("source:" + item["id"] if pack["members"] else item["id"])
                elif reason := self.drop_copy(place, item["id"], others):
                    kept.append({"path": place, "reason": reason})
                else:
                    copies += 1
        moved = self.library.trash.move({"items": refs}) if refs else {"items": [], "kept": []}
        for path in chosen:
            if path not in files and area(path) == RAW:
                self.clear(self.archive / path, kept)
        return {"items": moved["items"], "kept": [*kept, *moved["kept"]], "copies": copies}

    def drop_copy(self, place, key, others):
        """Returns why it has to stay, if it does."""
        def intact(entry):
            path = self.archive / entry
            if not path.is_file() or not self.library.layout.raw_root(path):
                return False
            with path.open("rb") as stream:
                return sha256_file(stream) == key
        if not any(map(intact, sorted(others))):
            return "The other copy of this file is damaged or missing."
        path = self.archive / place
        if path.is_file() and not intact(place):
            return "It was changed outside Yadam."
        with self.library.lock:
            pack = self.library.packs.get(key)
            if not pack or not others <= set(pack["placements"].values()):
                return "It was changed in the meantime."
            self.library.save(key, {**pack, "placements": {origin: entry for origin, entry in pack["placements"].items() if entry != place}})
            path.unlink(missing_ok=True)
        return ""

    def clear(self, folder, kept):
        """Remove a folder that is empty now. Files that Yadam does not know are never deleted."""
        trashed = Counter(trashed_places(self.library))
        known = files_on_disk(self.library)
        unknown = 0
        for current, _, names in os.walk(folder, topdown=False):
            for name in names:
                path = os.path.join(current, name)
                place = os.path.relpath(path, self.archive).replace(os.sep, "/")
                if name not in LITTER and place not in trashed and place not in known:
                    unknown += 1
            if set(names) <= LITTER:
                for name in names:
                    with suppress(OSError):
                        os.unlink(os.path.join(current, name))
            with suppress(OSError):
                os.rmdir(current)
        if unknown:
            kept.append({"path": folder.relative_to(self.archive).as_posix(),
                         "reason": f"It still holds {unknown} {'file that is' if unknown == 1 else 'files that are'} not from Yadam."})
