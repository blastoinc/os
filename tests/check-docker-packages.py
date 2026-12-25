#!/usr/bin/env python3
"""Exercise the complete cached Debian evidence and package disk, without installing."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vm"))
from docker_bundle import NAMES, stage
from pins import ARCHES, require
from refresh import digest


def check(arch):
    cache = ROOT / "out/cache" / f"docker-{arch}"
    result = ROOT / "out" / f"docker-packages-{arch}"
    with tempfile.TemporaryDirectory(dir=ROOT / "out") as tmp:
        root = Path(tmp)
        probe = root / "probe"
        stage(arch, cache, probe)
        require((result / "SHA256SUMS").read_bytes() == (probe / "SHA256SUMS").read_bytes(),
                "Staged package set differs")
        filenames = {file.name for file in probe.iterdir()}
        require(len(filenames) == len(NAMES) + 1 and {f.name for f in result.iterdir()} == filenames,
                "Unexpected package directory contents")
        for package in probe.glob("*.deb"):
            original = result / package.name
            require(not original.is_symlink() and digest(package) == digest(original), "Changed package")
            for field, wanted in (("Package", package.name.partition("_")[0]), ("Architecture", arch)):
                actual = subprocess.check_output(["dpkg-deb", "-f", package, field], text=True, timeout=30)
                require(actual.strip() == wanted, "Unexpected package metadata")
            subprocess.run(["dpkg-deb", "--contents", package], check=True,
                           stdout=subprocess.DEVNULL, timeout=120)
        # Change only the copy of the first release. The real archive keyring must reject it.
        fake = root / "copy"
        lists = fake / "lists"
        lists.mkdir(parents=True)
        signed = cache / "lists/deb.debian.org_debian_dists_trixie_InRelease"
        altered = signed.read_bytes().replace(b"Origin: Debian", b"Origin: Other", 1)
        require(altered != signed.read_bytes(), "Unexpected test input")
        (lists / signed.name).write_bytes(altered)
        (fake / "apps.img").touch()
        try:
            stage(arch, fake, root / "rejected")
        except subprocess.CalledProcessError as error:
            require(error.cmd[0] == "sqv" and not (root / "rejected").exists(),
                    "Expected Debian signature refusal")
        else:
            raise AssertionError("Changed InRelease accepted")
    print(f"{arch} signed Docker package set matched, payloads readable, changed InRelease refused")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=ARCHES)
    check(parser.parse_args().arch)
