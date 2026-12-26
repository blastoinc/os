"""Run the normal live Desktop checks twice *inside* an isolated Desktop test guest."""
import base64
import gzip
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FILES = ("scripts/vm", "tests/boot.py", "tests/live_kvm.py", "tests/guest-check")


def validate(stage, arch, phase, *, profile, network, owner, fresh, accelerated, other):
    if (arch not in ("amd64", "arm64") or profile != "desktop" or not owner or not fresh or other or
            not isinstance(stage, str)):
        raise ValueError("Use a new Desktop owner for the nested test.")
    if stage == "packages":
        if phase != "installed" or network != "internet" or accelerated:
            raise ValueError("Only the separate package setup boot may connect.")
    elif not (phase == "unchanged" and network == "offline" and accelerated and
              re.fullmatch("[a-f0-9]{64}", stage)):
        raise ValueError("Use the verified ISO and the offline accelerated disk restart.")


def payload(arch, stage):
    # Fixed files from the test checkout only. Nothing is added to the distributed ISO.
    if arch not in ("amd64", "arm64"):
        raise ValueError("Expected a supported CPU.")
    if stage == "packages":
        return (ROOT / "tests/nested-packages").read_bytes()
    if not re.fullmatch("[a-f0-9]{64}", stage):
        raise ValueError("Expected a verified ISO checksum.")
    parts = []
    for name in FILES:
        data = (ROOT / name).read_bytes()
        if not data or len(data) > 65536:
            raise ValueError("Review the nested test inputs.")
        digest = hashlib.sha256(data).hexdigest()
        parts.append(f"base64 -d >{name} <<'FILE'\n".encode() + base64.encodebytes(data) +
                     f"FILE\necho '{digest}  {name}' | sha256sum -c --strict --quiet -\n".encode())
    script = (ROOT / "tests/nested-desktop").read_bytes()
    marker = b"# Insert the guest test files here.\n"
    if script.count(marker) != 1:
        raise ValueError("Missing guest test staging step.")
    return script.replace(marker, b"".join(parts))


def check(console, arch, stage, failure):
    encoded = base64.encodebytes(gzip.compress(payload(arch, stage), mtime=0))
    args = arch if stage == "packages" else f"{arch} {stage}"
    if stage != "packages":
        failure = b" || printf 'BLASTO_%s_%s\\n' NEST ERROR"
    console.send(b"set -o pipefail; base64 -d <<'BLASTONEST' | gzip -d | bash -s -- " +
                 args.encode("ascii") + failure + b"\n" + encoded + b"BLASTONEST")
    if stage == "packages":
        console.wait(b"BLASTO_NEST_PACKAGES_OK")
        print(arch, "installed optional QEMU and firmware in the connected software-emulated guest", flush=True)
        return
    for event in ("MEDIA", "OWNER", "FIRST", "SECOND", "COMPLETE"):
        line = console.wait(rb"BLASTO_NEST_([A-Z_]+)(?: ([0-9]{1,4}[.][0-9]))?\r*\n")
        if line[1] != event.encode():
            reasons = {b"DEVICE": "inner KVM", b"FIRMWARE": "inner boot", b"SESSION": "inner session",
                       b"TIMEOUT": "inner timeout", b"BOOT": "inner emulator", b"ERROR": "guest command"}
            reason = reasons.get(line[1], "unexpected response")
            raise RuntimeError(f"Nested Desktop test stopped at {event} ({reason})")
        elapsed = line[2]
        if (event in ("FIRST", "SECOND")) != bool(elapsed) or (elapsed and not 0 < float(elapsed) < 900):
            raise RuntimeError("Unexpected nested boot duration")
        timing = f" {elapsed.decode('ascii')} seconds" if elapsed else ""
        print(arch, "offline nested Desktop", event + timing, flush=True)
