"""Check the new live filesystem before compression. Never print the machine ID."""
from pathlib import Path
import hashlib
import re
import subprocess
import sys


def check_bytes(image, marker):
    if not re.fullmatch(b"[0-9a-f]{32}", marker):
        raise ValueError("Expected the provisioned build machine identity")
    with image.open("rb") as disk:
        tail = b""
        while data := disk.read(1024 * 1024):
            if marker in tail + data:
                raise ValueError("Old machine identity still present in the filesystem")
            tail = data[-31:]


def read(image, path):
    result = subprocess.run(["debugfs", "-R", f"cat {path}", image], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True, timeout=60)
    if not result.stdout:
        raise ValueError("Missing required build metadata")
    return result.stdout


def audit(mode, image, state):
    fingerprint = hashlib.sha256(read(image, "/var/lib/dpkg/status")).digest()
    if mode == "before":
        marker = read(image, "/etc/machine-id").strip()
        with state.open("xb") as stream:
            stream.write(fingerprint + marker)
    elif mode == "after":
        original = state.read_bytes()
        if original[:32] != fingerprint:
            raise ValueError("Package database changed during copy")
        check_bytes(image, original[32:])
    else:
        raise ValueError("Expected before or after")


if __name__ == "__main__":
    try:
        audit(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
    except (OSError, ValueError, subprocess.SubprocessError) as failure:
        sys.exit(f"Build-state check stopped. {failure}")
