"""Where files are on disk: <Type>/raw/ holds the originals, and <Type>/unpacked/ the contents of archives."""

from collections import Counter
from pathlib import PurePosixPath
from threading import Lock, Thread

from .formats import FORMATS, GROUP_ORDER, MAIN_GROUPS
from .projects import find_projects

KINDS = (*FORMATS, "Other")
RAW, UNPACKED = "raw", "unpacked"
# Earlier versions kept all originals in one folder, and all copies in another.
OLD_RAW, OLD_UNPACKED = "Files", "Assets"
# Packs of fonts or presets often come with many sample images.
WEIGHT = {"Fonts": 10, "Presets": 10}


def kind_of(pack):
    """The type an original is filed under. An archive goes by what it mostly contains."""
    if find_projects(pack["members"]):
        # Templates can have more images than pages.
        return "Templates"
    counts = {}
    for item in pack["members"]:
        counts[item["group"]] = counts.get(item["group"], 0) + WEIGHT.get(item["group"], 1)
    # A license or a readme says little about an archive, so they only count if there is nothing else.
    useful = {kind: count for kind, count in counts.items() if kind in MAIN_GROUPS} or counts
    kind = min(useful, key=lambda kind: (-useful[kind], GROUP_ORDER.get(kind, len(GROUP_ORDER)))) if useful else pack["root"]["group"]
    return kind if kind in KINDS else "Other"


def raw_place(kind, relative):
    """A folder that is already named after its type is not repeated: "Fonts/a.otf" becomes "Fonts/raw/a.otf"."""
    parts = PurePosixPath(relative).parts
    if len(parts) > 1 and parts[0].casefold() == kind.casefold():
        parts = parts[1:]
    return PurePosixPath(kind, RAW, *parts)


class Layout:
    def __init__(self, library):
        self.library = library
        self.archive = library.archive
        self.lock = Lock()
        self.state = {"running": False, "done": 0, "total": 0, "kept": []}

    def root(self, path, name, old):
        """The folder for originals or copies that holds this path, or None. Links must not lead out of it."""
        resolved = path.resolve()
        return next((folder for folder in (self.archive / old, *(self.archive / kind / name for kind in KINDS))
                     if resolved != folder and resolved.is_relative_to(folder)), None)

    def desired(self, pack, relative):
        """Where a new original belongs. Call it while holding the lock of the library."""
        kind = kind_of(pack)
        folder, slash, _ = relative.partition("/")
        if slash and (kind not in MAIN_GROUPS or kind == "Templates") and not pack["members"]:
            # A license or a stylesheet stays with the fonts it was added with.
            kinds = Counter(kind_of(other) for other in self.library.packs.values()
                            if not other["members"] and any(origin.startswith(folder + "/") for origin in other["origins"]))
            wanted = {"Fonts"} if kind == "Templates" and "Templates" not in kinds else set() if kind == "Templates" else MAIN_GROUPS
            kind = next((name for name, _ in kinds.most_common() if name in wanted), kind)
        return self.archive / raw_place(kind, relative)

    def raw_root(self, path):
        return self.root(path, RAW, OLD_RAW)

    def unpacked_root(self, path):
        return self.root(path, UNPACKED, OLD_UNPACKED)

    def available(self):
        """A disconnected network drive looks as if everything was deleted."""
        return (self.archive / ".yadam").is_dir() and any((self.archive / folder).is_dir() for folder in (OLD_RAW, *(f"{kind}/{RAW}" for kind in KINDS)))

    def prune(self, paths, root_of):
        """Remove the folders these paths were in, as long as they are empty."""
        for path in paths:
            root = root_of(path)
            for folder in path.parents:
                if not folder.is_relative_to(self.archive) or folder == self.archive or not root:
                    break
                try:
                    folder.rmdir()
                except OSError:
                    break

    def old(self):
        """Packs that still have a file in the folders of earlier versions."""
        with self.library.lock:
            return [key for key, pack in self.library.packs.items()
                    if any(place.startswith((OLD_RAW + "/", OLD_UNPACKED + "/"))
                           for place in (*pack.get("placements", {}).values(), *pack.get("extracted", {}).values()))]

    def report(self):
        return {**self.state, "left": len(self.old())}

    def start(self):
        with self.lock:
            if self.state["running"]:
                return
            self.state = {"running": True, "done": 0, "total": 0, "kept": []}
        Thread(target=self.sort, daemon=True).start()

    def sort(self):
        """Move everything from the old folders to the new ones."""
        keys = self.old()
        kept = []
        self.state = {"running": True, "done": 0, "total": len(keys), "kept": kept}
        try:
            for key in keys:
                try:
                    self.move(key)
                except (OSError, ValueError, KeyError) as error:
                    kept.append(str(error))
                self.state = {**self.state, "done": self.state["done"] + 1}
        finally:
            self.state = {**self.state, "running": False}

    def move(self, key):
        """The new copy is in place and in the record before the old one goes, so nothing is lost if this stops halfway."""
        library = self.library
        with library.lock:
            pack = library.packs[key]
            places = pack.get("placements", {})
            before = {relative: place for relative, place in places.items() if place.startswith(OLD_RAW + "/")}
            sources = {relative: self.archive / place for relative, place in before.items()}
            if any(not self.raw_root(path) for path in sources.values()):
                raise ValueError(f"{pack['root']['name']} is outside the library.")
            sources = {relative: path for relative, path in sources.items() if path.is_file()}
            if sources and len(sources) == len(before):
                moved = {**pack, "placements": {relative: place for relative, place in places.items() if relative not in before}}
                for relative, path in sources.items():
                    moved = library.store_original(path, relative, key, moved)
                library.save(key, moved)
                for path in sources.values():
                    path.unlink()
                self.prune(sources.values(), self.raw_root)
            elif before:
                raise ValueError(f"{pack['root']['name']} was not found where it should be.")
        library.extract(key)
