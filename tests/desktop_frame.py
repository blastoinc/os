"""Wait for a complete, nonblank QEMU screen before saving an owner sign-in result."""
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time

ATTEMPTS = 16


def painted(screen):
    """Check QEMU's binary PPM format and the same byte diversity as the installer test."""
    if not screen.is_file() or screen.is_symlink():
        return False
    with screen.open("rb") as image:
        header = image.readline(16) + image.readline(32) + image.readline(16)
        match = re.fullmatch(rb"P6\n([1-9][0-9]{0,3}) ([1-9][0-9]{0,3})\n255\n", header)
        if not match:
            return False
        width, height = map(int, match.groups())
        if os.fstat(image.fileno()).st_size != len(header) + width * height * 3:
            return False
        values = set()
        while block := image.read(65536):
            values.update(block)
            if len(values) >= 32:
                return True
    return False


def capture(execute, target, *, confirm=None):
    """A mapped X window may precede the virtual display's first refresh."""
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(1)
        with TemporaryDirectory(dir=target.parent) as directory:
            frame = Path(directory).resolve() / target.name
            execute({"execute": "screendump", "arguments": {"filename": str(frame)}})
            if painted(frame) and (confirm is None or confirm(frame)):
                os.replace(frame, target)
                return
    raise RuntimeError("No complete desktop image after 16 capture attempts")
