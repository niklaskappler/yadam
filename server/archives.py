"""Read archives other than ZIP by keeping a ZIP copy of their contents. The original is never changed."""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

CHUNK = 1024 * 1024
CONVERTED = {"rar", "7z"}
READABLE = {"zip", *CONVERTED}
TIMEOUT = 900
LOCALE = "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"


def sha256_file(stream):
    digest = sha256()
    for data in iter(lambda: stream.read(CHUNK), b""):
        digest.update(data)
    return digest.hexdigest()


def convert(original, target):
    """bsdtar is part of macOS. It copies entry by entry, so nothing in the archive can write to a path of its own."""
    tool = shutil.which("bsdtar")
    if not tool:
        raise BadZipFile("Reading RAR and 7z archives needs bsdtar. It is part of macOS and of the libarchive-tools package on Linux.")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".{target.name}.{os.getpid()}.partial")
    try:
        # Names in the archive are only read as Unicode in a UTF-8 locale. An absolute path cannot be taken for an option.
        result = subprocess.run([tool, "--format", "zip", "-cf", partial, f"@{Path(original).resolve()}"], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=TIMEOUT, env={**os.environ, "LC_ALL": LOCALE})
        if result.returncode:
            raise BadZipFile("The archive is encrypted, incomplete or damaged.")
        with ZipFile(partial):
            partial.replace(target)
    except subprocess.TimeoutExpired:
        raise BadZipFile("The archive took too long to read.") from None
    finally:
        partial.unlink(missing_ok=True)
