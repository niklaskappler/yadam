"""Searches that someone saved. They hold the question, not the answer, so they are always up to date."""

import json
from urllib.parse import parse_qsl, urlencode
from uuid import uuid4

from .fields import text
from .files import write_json
from .sounds import FACETS

FILTERS = {"q", "area", "group", "source", "folder", "tag", "usage", "collection", "app", "camera", "year", "color", "extras", *FACETS}


class Searches:
    def __init__(self, library):
        self.library = library
        self.file = library.archive / ".yadam" / "searches.json"
        self.entries = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def list(self):
        return sorted(({"id": key, **entry} for key, entry in self.entries.items()), key=lambda entry: entry["name"].casefold())

    def save(self, entries):
        write_json(self.file, entries)
        self.entries = entries

    def add(self, fields):
        name = text(fields, "name")
        query = urlencode([(field, value) for field, value in parse_qsl(text(fields, "query")) if field in FILTERS])
        if not name or not query:
            raise ValueError("Enter a name, and choose at least one filter.")
        key = uuid4().hex
        with self.library.lock:
            if any(entry["name"].casefold() == name.casefold() for entry in self.entries.values()):
                raise ValueError("A saved search with this name already exists.")
            self.save({**self.entries, key: {"name": name, "query": query}})
        return key

    def delete(self, key):
        with self.library.lock:
            if key not in self.entries:
                raise KeyError(key)
            self.save({other: entry for other, entry in self.entries.items() if other != key})
