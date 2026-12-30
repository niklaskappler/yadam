"""Start the archive service: python3 -m server"""

import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from .api import Handler
from .library import Library

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(prog="python3 -m server", description="Run the Yadam local asset library.")
    parser.add_argument("--archive", type=Path, default=ROOT / "library")
    parser.add_argument("--input", type=Path, default=ROOT / "input")
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    library = Library(options.archive.expanduser(), options.input.expanduser())
    with ThreadingHTTPServer(("127.0.0.1", options.port), Handler) as server:
        server.library = library
        Thread(target=library.prepare, daemon=True).start()
        Thread(target=library.integrity.watch, daemon=True).start()
        print(f"Archive service ready on port {server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
