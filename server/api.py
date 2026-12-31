"""The HTTP interface. It only listens on this computer, behind the Next.js app that checks who may use it."""

from contextlib import suppress
from http.server import BaseHTTPRequestHandler
import io
import json
import mimetypes
import plistlib
import re
from urllib.parse import parse_qs, quote, unquote, urlsplit
from zipfile import BadZipFile

from . import selection
from .archives import CHUNK
from .designs import cover_type
from .fields import as_url, text
from .folders import list_folder
from .formats import MIME


class Handler(BaseHTTPRequestHandler):
    def authorized(self):
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        return (self.headers.get("Host") in allowed
                and self.headers.get("Origin") in {None, *(f"http://{host}" for host in allowed)}
                and self.headers.get("Sec-Fetch-Site") != "cross-site")

    def log_request(self, code="-", size="-"):
        # The worker asks for something to do every few seconds.
        if not self.path.startswith("/pictures"):
            super().log_request(code, size)

    def headers_for(self, cache="no-store"):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", cache)

    def response(self, status, content, mime, cache="no-store"):
        self.send_response(status)
        self.headers_for(cache)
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
                elif path == "/api/files":
                    self.json(list_folder(library, query))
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
                elif path == "/api/trash":
                    self.json(library.trash.report())
                elif path == "/api/layout":
                    self.json(library.layout.report())
                elif path == "/api/integrity":
                    self.json(library.integrity.report())
                elif path == "/api/inbox":
                    self.json({**library.scan_state, "path": str(library.inbox)})
                elif path == "/pictures":
                    # Only for the worker. The app does not pass these paths on.
                    self.json(library.pictures.next())
                elif path == "/api/models":
                    self.json(library.models.next())
                elif path.startswith("/api/models/"):
                    self.json(library.models.describe(path.rsplit("/", 1)[1]))
                elif path == "/api/sounds":
                    # An open window of the app measures them, because browsers can read every format they play.
                    self.json(library.sounds.next())
                elif path.startswith("/thumbnail/"):
                    self.thumbnail(path.rsplit("/", 1)[1], query)
                elif path.startswith(("/preview/", "/download/")):
                    self.file(path.rsplit("/", 1)[1], path.startswith("/download/"), query)
                else:
                    self.json({"error": "Page not found."}, 404)
                return
            if self.command == "POST" and path == "/api/inbox":
                library.scan()
                self.json(library.scan_state, 202)
            elif self.command == "POST" and path == "/api/duplicates":
                self.json(library.duplicates.resolve(text(self.fields(), "source")))
            elif self.command == "POST" and path == "/api/selection":
                self.json(selection.describe(library, self.fields()))
            elif self.command == "POST" and path == "/api/selection/change":
                self.json(selection.change(library, self.fields()))
            elif self.command == "POST" and path == "/api/versions":
                self.json(library.versions.join(self.fields()))
            elif self.command == "POST" and path == "/api/versions/separate":
                self.json(library.versions.split(self.fields()))
            elif self.command == "POST" and path == "/api/layout":
                library.layout.start()
                self.json(library.layout.report(), 202)
            elif self.command == "POST" and path == "/api/integrity":
                library.integrity.start()
                self.json(library.integrity.report(), 202)
            elif self.command == "POST" and path == "/api/files/folder":
                self.json(library.operations.create(self.fields()), 201)
            elif self.command == "POST" and path in {"/api/files/move", "/api/files/copy"}:
                self.json(library.operations.transfer(self.fields(), copy=path.endswith("copy")))
            elif self.command == "POST" and path == "/api/files/rename":
                self.json(library.operations.rename(self.fields()))
            elif self.command == "POST" and path == "/api/files/trash":
                self.json(library.operations.remove(self.fields()))
            elif self.command == "POST" and path == "/api/trash":
                self.json(library.trash.move(self.fields()))
            elif self.command == "POST" and path == "/api/trash/restore":
                self.json(library.trash.restore(self.fields()))
            elif self.command == "DELETE" and path == "/api/trash":
                self.json(library.trash.empty())
            elif self.command == "DELETE" and path.startswith("/api/trash/"):
                self.json(library.trash.empty(path.rsplit("/", 1)[1]))
            elif self.command == "PUT" and path.startswith("/pictures/"):
                library.pictures.store(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
            elif self.command == "PUT" and path.startswith("/api/models/"):
                library.models.store(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
            elif self.command == "PUT" and path.startswith("/api/sounds/"):
                library.sounds.store(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
            elif self.command == "POST" and path.startswith("/api/sounds/"):
                library.sounds.edit(path.rsplit("/", 1)[1], self.fields())
                self.json({"saved": True})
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
            elif self.command == "POST" and path == "/api/searches":
                self.json({"id": library.searches.add(self.fields())}, 201)
            elif self.command == "DELETE" and path.startswith("/api/searches/"):
                library.searches.delete(path.rsplit("/", 1)[1])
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
        # A selection can name thousands of assets.
        if not 0 < length <= 4 * CHUNK:
            raise ValueError("Invalid metadata size.")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("Invalid metadata.")
        return value

    def thumbnail(self, asset_id, query):
        """A small preview, or the original as long as there is none."""
        _, _, item = self.server.library.get(asset_id)
        if item["group"] == "Audio":
            if not item.get("sound", {}).get("art"):
                raise KeyError(asset_id)
            data = self.server.library.cover(asset_id)
            self.response(200, data, cover_type(data), "private, max-age=31536000, immutable")
            return
        if item["preview"] == "model":
            data = self.server.library.models.picture(asset_id)
            self.response(200, data, cover_type(data) or "image/webp", "private, max-age=86400")
            return
        data = self.server.library.pictures.small(asset_id)
        if data is None:
            self.file(asset_id, False, query)
        else:
            # The ID is a checksum of the content, so the preview never changes.
            self.response(200, data, "image/webp", "private, max-age=31536000, immutable")

    def file(self, asset_id, download, query):
        library = self.server.library
        _, _, item = library.get(asset_id)
        as_pdf = bool(item.get("pdf")) and query.get("as") == ["pdf"]
        if item.get("locked") or (not download and not item["preview"] and not as_pdf):
            self.json({"error": "Open the original pack to access this file."}, 404)
            return
        if item.get("cover") and not download and not as_pdf:
            page = query.get("page", ["1"])[0]
            data = library.cover(asset_id, int(page) if re.fullmatch(r"[0-9]{1,4}", page) else 1)
            self.response(200, data, cover_type(data))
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
        mime = "application/pdf" if as_pdf else MIME.get(item["ext"]) or mimetypes.guess_type(item["name"])[0]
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
