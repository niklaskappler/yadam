"""Write to the archive without ever leaving a half-written or overwritten file behind."""

from contextlib import suppress
import json
import os
from pathlib import Path
import shutil
import tempfile

from .archives import CHUNK, sha256_file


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


def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(data)
            out.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def install(source, target, key):
    """Put an original in place, or raise FileExistsError. Where the disk allows it, both names share the same data."""
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError:
        with target.open("xb") as out:
            try:
                with source.open("rb") as stream:
                    shutil.copyfileobj(stream, out, CHUNK)
                out.close()
                with target.open("rb") as copied:
                    if sha256_file(copied) != key:
                        raise OSError(f"The copy of {source.name} failed verification.")
            except BaseException:
                target.unlink(missing_ok=True)
                raise
    # The original is the untouched base. Everything else can be rebuilt from it.
    with suppress(OSError):
        target.chmod(0o444)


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
