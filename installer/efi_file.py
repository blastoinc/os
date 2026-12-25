"""Publish a complete EFI file for a fresh install or a confirmed repair."""
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import tempfile


def publish(source, target):
    """Flush the completed file before publishing it with RENAME_NOREPLACE."""
    if source.stat().st_size == 0:
        raise ValueError("Empty EFI fallback loader.")
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    pending = tempfile.NamedTemporaryFile(dir=target.parent, prefix="blasto-", delete=False)
    try:
        with pending, source.open("rb") as incoming:
            shutil.copyfileobj(incoming, pending)
            pending.flush()
            os.fsync(pending.fileno())
        with source.open("rb") as a, open(pending.name, "rb") as b:
            if hashlib.file_digest(a, "sha256").digest() != hashlib.file_digest(b, "sha256").digest():
                raise ValueError("Incomplete EFI fallback loader.")
        at_fdcwd, no_replace = -100, 1
        if rename(at_fdcwd, os.fsencode(pending.name), at_fdcwd, os.fsencode(target), no_replace):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        parent = os.open(target.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(pending.name).unlink(missing_ok=True)
