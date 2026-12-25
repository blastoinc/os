"""A small, isolated Debian archive for the installed Core VM network test."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vm"))
from docker_bundle import SUITES, merge, read_index
from pins import ARCHES, require
from refresh import verify

ADDRESS = "10.0.2.100:8080"
ISOLATED = "user,id=n1,ipv6=off,restrict=on"


def copy_regular(source, target, maximum):
    require(source.is_file() and not source.is_symlink() and 0 < source.stat().st_size <= maximum,
            "Missing or invalid local Debian file")
    with source.open("rb") as src, target.open("xb") as out:
        shutil.copyfileobj(src, out)


def packages(lists, stem):
    matches = [lists / (stem + suffix) for suffix in ("", ".xz", ".gz", ".lz4", ".zst")
               if (lists / (stem + suffix)).is_file()]
    require(len(matches) == 1 and not matches[0].is_symlink(), "Prepare matching Docker profile lists")
    path = matches[0]
    if path.name == stem:
        return path.read_bytes()
    return subprocess.check_output(["/usr/lib/apt/apt-helper", "cat-file", path],
                                   stdin=subprocess.DEVNULL, timeout=90)


def prepare(root, work, arch):
    """Copy authenticated bytes only. Nothing is signed or fetched by this test."""
    require(arch in ARCHES, "Unsupported CPU")
    lists = root / "out/cache" / f"docker-{arch}" / "lists"
    bundles = root / "out" / f"docker-packages-{arch}"
    now = datetime.now(timezone.utc)
    routes, selected, origins = {}, {}, {}
    for position, suite in enumerate(SUITES):
        archive = "debian-security" if suite == "trixie-security" else "debian"
        prefix = f"deb.debian.org_{archive}_dists_{suite}_"
        base = f"/{archive}/dists/{suite}/"
        signed = work / f"release-{position}"
        copy_regular(lists / (prefix + "InRelease"), signed, 2**22)
        release = verify(signed, work / f"checked-{position}")
        raw = packages(lists, prefix + f"main_binary-{arch}_Packages")
        records = read_index(release, raw, arch, suite, now)
        if "tini" in records:
            merge(selected, {"tini": records["tini"]})
            if records["tini"] == selected["tini"]:
                origins["tini"] = archive
        body = work / f"index-{position}"
        body.write_bytes(raw)
        binary = base + f"main/binary-{arch}/"
        routes[base + "InRelease"] = signed.name
        routes[binary + "Packages"] = body.name
        routes[binary + "by-hash/SHA256/" + hashlib.sha256(raw).hexdigest()] = body.name
        del raw
    require("tini" in selected, "No matching Debian tini package")
    _, filename, digest = selected["tini"]
    deb = work / "package"
    copy_regular(bundles / filename, deb, 2**23)
    require(hashlib.sha256(deb.read_bytes()).hexdigest() == digest, "Changed tini package")
    routes[f"/{origins['tini']}/pool/main/t/tini/{filename}"] = deb.name
    (work / "routes.json").write_text(json.dumps(routes))
    shutil.copyfile(ROOT / "tests/mirror_http.py", work / "serve.py")
    return work / "serve.py"


@contextmanager
def service(arch):
    # QEMU runs a single fixed reader for each guest connection. No host port.
    with TemporaryDirectory(dir="/tmp", prefix="blasto-mirror-") as tmp:
        yield prepare(ROOT, Path(tmp), arch)


def attach(options, reader):
    require(len(options) == 4 and options[:3] == ["-netdev", ISOLATED, "-device"] and
            re.fullmatch(r"virtio-net-pci,netdev=n1,romfile=,mac=52:54:00:ba:57:0[12]", options[3]),
            "The Debian mirror requires a single restricted test adapter")
    require(re.fullmatch(r"/tmp/blasto-mirror-[a-z0-9_]+/serve\.py", str(reader)),
            "Unexpected mirror reader path")
    return [options[0], ISOLATED + f",guestfwd=tcp:{ADDRESS}-cmd:/usr/bin/python3 -IS {reader}",
            *options[2:]]
