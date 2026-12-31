"""Check that the originals on disk are still the files that were added. Disks and other programs can damage them without a trace."""

from datetime import datetime, timedelta, timezone
import json
from threading import Lock, Thread
import time

from .archives import sha256_file
from .files import write_json

EVERY = timedelta(days=30)
PAUSE = 60 * 60


class Integrity:
    def __init__(self, library):
        self.library = library
        self.file = library.archive / ".yadam" / "checks.json"
        try:
            self.checks = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        except ValueError:
            # Losing the results only means that everything is checked again.
            self.checks = {}
        self.lock = Lock()
        self.running = False
        self.done = self.total = 0

    def problem(self, key):
        return self.checks.get(key, {}).get("problem", "")

    def check(self, key, pack):
        """What is wrong with the original of a pack: "missing", "changed" or nothing."""
        # A file that was added from several places is stored at each of them. One good copy is enough.
        files = [path for path in [*(self.library.archive / place for place in pack.get("placements", {}).values()), self.library.original(key, pack)] if path.is_file()]
        for path in files:
            with path.open("rb") as stream:
                if sha256_file(stream) == key:
                    return ""
        return "changed" if files else "missing"

    def packs(self):
        with self.library.lock:
            return dict(self.library.packs)

    def due(self):
        limit = (datetime.now(timezone.utc) - EVERY).isoformat()
        return [key for key in self.packs() if self.checks.get(key, {}).get("checked", "") < limit]

    def run(self, keys, gentle=False):
        with self.lock:
            if self.running:
                return
            self.running, self.done, self.total = True, 0, len(keys)
        try:
            results = {}
            for key in keys:
                started = time.monotonic()
                # A check can take hours, and files may move in the meantime.
                if pack := self.library.packs.get(key):
                    try:
                        result = self.check(key, pack)
                        while result and (current := self.library.packs.get(key)) and current is not pack:
                            pack = current
                            result = self.check(key, pack)
                    except OSError as error:
                        print(f"Could not check {pack['root']['name']}: {error}", flush=True)
                        result = None
                    if not self.library.layout.available():
                        break
                    if result is not None:
                        results[key] = {"checked": datetime.now(timezone.utc).isoformat(), "problem": result}
                self.done += 1
                if len(results) >= 100:
                    self.record(results)
                    results = {}
                if gentle:
                    # Reading only half of the time leaves the disk to the people who use it.
                    time.sleep(time.monotonic() - started)
            self.record(results)
        finally:
            self.running = False

    def record(self, results):
        if not results:
            return
        current = self.packs()
        with self.lock:
            self.checks = {key: value for key, value in {**self.checks, **results}.items() if key in current}
            write_json(self.file, self.checks)

    def start(self):
        """Check everything now, at the request of a person."""
        Thread(target=self.run, args=(list(self.packs()),), daemon=True).start()

    def watch(self):
        """Check every original once a month, for as long as the service runs."""
        while True:
            if self.library.layout.available() and (keys := self.due()):
                self.run(keys, gentle=True)
            time.sleep(PAUSE)

    def repaired(self, key):
        if self.problem(key):
            self.record({key: {"checked": datetime.now(timezone.utc).isoformat(), "problem": ""}})

    def report(self):
        packs = self.packs()
        checks = {key: self.checks[key] for key in packs if key in self.checks}
        return {"running": self.running, "done": self.done, "total": self.total, "originals": len(packs), "checked": len(checks),
                "last": max((entry["checked"] for entry in checks.values()), default=""),
                "problems": sorted(({"id": key, "name": packs[key].get("name") or packs[key]["root"]["name"], "problem": entry["problem"],
                                     "path": next(iter(packs[key].get("placements", {}).values()), packs[key]["root"]["name"])}
                                    for key, entry in checks.items() if entry["problem"]), key=lambda entry: entry["path"].casefold())}
