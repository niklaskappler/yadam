"""Work that others do for the library in the background. This hands it out and keeps the results, which can all be made again."""

from contextlib import suppress
import json
from threading import Lock
import time

from .files import write_json

BATCH = 8
ATTEMPTS = 2
SAVE_EVERY = 10


class Findings:
    """What was found out about each file of a kind."""
    name = ""
    # Raise this when the worker changes how it describes files, and they are all described again.
    version = 1
    batch = BATCH
    # How long a worker has the work for itself, in seconds.
    lease = 0

    def __init__(self, library):
        self.library = library
        self.file = library.archive / ".yadam" / f"{self.name}.json"
        self.looks = {}
        with suppress(OSError, ValueError, AttributeError):
            saved = json.loads(self.file.read_text(encoding="utf-8"))
            if saved.get("version") == self.version:
                self.looks = saved["looks"]
        self.lock = Lock()
        self.wanted = {}
        self.attempts = {}
        self.given = {}
        self.complete = None
        self.saved = time.monotonic()
        self.changed = False

    def concerns(self, item):
        raise NotImplementedError

    def give_up(self, asset_id):
        """The worker never answered, so this file probably stopped it."""
        self.looks[asset_id] = {"failed": True}
        self.changed = True

    def next(self):
        """What the worker should do now."""
        revision = self.library.revision
        with self.lock:
            wanted, self.wanted = list(self.wanted), {}
        if not wanted and self.complete == revision:
            self.save()
            return []
        files = {item["id"]: True for *_, item, _ in self.library.entries()[1] if self.concerns(item)}
        # The latest request is what is on the screen.
        first = [asset_id for asset_id in reversed(wanted) if asset_id in files]
        found, waiting = [], False
        with self.lock:
            now = time.monotonic()
            for asset_id in dict.fromkeys([*first, *(asset_id for asset_id in files if asset_id not in self.looks)]):
                if len(found) == self.batch:
                    break
                if now - self.given.get(asset_id, -self.lease) < self.lease:
                    waiting = True
                    continue
                self.attempts[asset_id] = self.attempts.get(asset_id, 0) + 1
                if self.attempts[asset_id] > ATTEMPTS:
                    self.give_up(asset_id)
                    continue
                if self.lease:
                    self.given[asset_id] = now
                found.append(asset_id)
        if not found and not waiting:
            self.complete = revision
        return found

    def keep(self, asset_id, look):
        with self.lock:
            self.looks[asset_id] = look
            self.attempts.pop(asset_id, None)
            self.given.pop(asset_id, None)
            self.changed = True
        if time.monotonic() - self.saved > SAVE_EVERY:
            self.save()

    def save(self):
        if not self.changed:
            return
        with self.library.lock:
            keys = set(self.library.packs)
        with self.lock:
            self.looks = {asset_id: look for asset_id, look in self.looks.items() if asset_id.partition("~")[0] in keys}
            write_json(self.file, {"version": self.version, "looks": self.looks})
            self.changed = False
            self.saved = time.monotonic()
