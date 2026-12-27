#!/usr/bin/env python3
"""Boot each locally converted disk twice in QEMU. Keep all guest state temporary."""
import argparse
import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

import export_identity
import install_usb

ROOT = Path(__file__).resolve().parents[1]
EXPORT = runpy.run_path(str(ROOT / "scripts/export-vm"))


def formats(arch, profile):
    """Ask the same native selector as the exporter. Catch missing or surprising entries."""
    if arch not in ("amd64", "arm64") or profile not in ("core", "desktop"):
        raise ValueError("Expected an amd64 or arm64 OS guest.")
    selected = []
    for fmt, (product, _) in EXPORT["FORMATS"].items():
        answer = subprocess.check_output([ROOT / "out/download-amd64", product, arch, profile],
                                         text=True).strip()
        if answer == f"blasto-{profile}-{arch}.{fmt}":
            selected.append(fmt)
        elif answer != "unplanned-platform":
            raise ValueError("Unexpected export name from the native selector.")
    if set(selected) != export_identity.planned(arch):
        raise ValueError("Check the planned disk formats before running this trial.")
    return selected


def digest(path):
    if not path.is_file() or path.resolve() != path or not path.stat().st_size:
        raise ValueError("Expected a local regular disk.")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path, fmt, size):
    record = path.with_name(path.name + ".sha256")
    expected = digest(path)
    if (not record.is_file() or record.resolve() != record or
            record.read_bytes() != f"{expected}  {path.name}\n".encode()):
        raise ValueError("The export checksum is missing or incorrect.")
    if EXPORT["info"](path, fmt) != size:
        raise ValueError("The exported disk changed size.")
    return expected


def exercise(path, fmt, size, boot):
    """Each format gets new firmware and a private overlay that persists for both boots."""
    original = verify(path, fmt, size)
    path.chmod(0o400)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        folder = Path(directory)
        disk = folder / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", fmt, "-b", path, disk],
                       check=True)
        for phase in ("installed", "unchanged"):
            boot(folder, phase)
            subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True)
    if verify(path, fmt, size) != original:
        raise ValueError("The base disk changed during the boot trial.")


def test_exports(arch, profile, timeout, *, check_identity=False, check_all_identities=False):
    if check_identity and check_all_identities:
        raise ValueError("Choose one copy test.")
    selected = formats(arch, profile)
    if check_identity:
        selected = [fmt for fmt in selected if fmt == "qcow2"]
        if selected != ["qcow2"]:
            raise ValueError("One QCOW2 conversion is required for the identity trial.")
    trial = None
    if check_identity or check_all_identities:
        trial = export_identity.Trial(arch, profile, selected, all_formats=check_all_identities)
    images = install_usb.media(ROOT, arch, profile)
    vm = runpy.run_path(str(ROOT / "tests/install-vm.py"))

    def guest(folder, phase):
        vm["run"](arch, profile, folder, phase, timeout, network="offline", fresh=phase == "install")

    # A private copy of the exporter keeps its hard-coded output path separate
    # from every real VM and any earlier exports in the checkout.
    with tempfile.TemporaryDirectory(dir=ROOT / "out") as directory:
        root = Path(directory)
        (root / "scripts").mkdir()
        folder = root / "out/guest"
        folder.mkdir(parents=True)
        script = shutil.copy2(ROOT / "scripts/export-vm", root / "scripts")
        shutil.copy2(ROOT / "out/download-amd64", root / "out")
        source = folder / "test.qcow2"
        size = (4 if profile == "core" else 8) << 30
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", source, str(size)], check=True)
        guest(folder, "install")
        original = digest(source)
        for fmt in selected:
            subprocess.run([script, source, arch, profile, fmt], check=True)
            path = root / "out/exports" / f"blasto-{profile}-{arch}.{fmt}"
            if trial is not None:
                trial.compare(vm, path, size, fmt, timeout, exercise)
            else:
                exercise(path, fmt, size, guest)
            if digest(source) != original:
                raise ValueError("The original installation changed during conversion.")
            if trial is None:
                print(f"{profile} {arch} {fmt} passed both disk boots and retained both test files", flush=True)
            path.unlink()
    if images != install_usb.media(ROOT, arch, profile):
        raise ValueError("The installation media changed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--profile", choices=("core", "desktop"), default="core")
    parser.add_argument("--timeout", type=int, default=3600, help="Timeout in seconds for each VM run")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-identity", action="store_true",
                      help="Use two independent copies of the QCOW2 export and check identity across restarts")
    mode.add_argument("--check-all-identities", action="store_true",
                      help="Boot two independent copies per planned format and compare across the entire trial")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Set a positive timeout for each VM run.")
    test_exports(args.arch, args.profile, args.timeout, check_identity=args.check_identity,
                 check_all_identities=args.check_all_identities)
