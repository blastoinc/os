"""Exercise the sudo update on the build host with inert .debs and a simulated guest."""
from dataclasses import replace
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vm"))
import sudo_update as update

OLD = "1.9.16p2-3+deb13u9"
NEW = "1.9.16p2-3+deb13u10"


def listing(cpu, case):
    pins = update.reviewed((ROOT / "vm/security.sha256").read_text())
    if case == 0:
        return pins[cpu].cpu == cpu
    sample = [f"{'a' * 64}  sudo_{OLD}_{arch}.deb" for arch in update.ARCHES]
    sample[0] = sample[0].replace(OLD, NEW)
    if case != 8:
        sample[1] = sample[1].replace(OLD, NEW)
    i = update.ARCHES.index(cpu)
    if case == 2:
        sample.pop(i)
    elif case == 3:
        sample.append(sample[i])
    elif case == 4:
        sample[i] = sample[i].replace(cpu, "i386")
    elif case == 5:
        sample[i] = sample[i].replace(NEW, "-1")
    elif case == 6:
        sample[i] = sample[i].replace("sudo_", "../sudo_")
    elif case == 7:
        sample[i] = "z" + sample[i][1:]
    return update.reviewed("\n".join(sample))[cpu].version == NEW


def selection(cpu, case):
    pins = {a: update.Package(OLD, a, "a" * 64) for a in update.ARCHES}
    base = pins[cpu]
    old = (base, 10, "stable")
    pin = replace(base, version=NEW, sha256="b" * 64)
    fields = [b"Package: sudo\n", f"Version: {NEW}\n".encode(), f"Architecture: {cpu}\n".encode(),
              f"Filename: pool/updates/main/s/sudo/{pin.name}\n".encode(), b"Size: 10\n",
              f"SHA256: {pin.sha256}\n".encode()]
    replacements = {11: (2, b"Architecture: all\n"), 12: (3, b"Filename: pool/main/s/wrong.deb\n"),
                    13: (4, b"Size: 0\n"), 14: (4, f"Size: {update.LIMIT + 1}\n".encode()),
                    15: (5, b"SHA256: broken\n")}
    if case in replacements:
        i, line = replacements[case]
        fields[i] = line
    if case == 16:
        fields.append(fields[1])
    blocks = [[b"Package: another\n"], fields]
    if case == 17:
        blocks.append(fields)
    records = list(update.candidates(blocks, "trixie-security", cpu))
    assert len(records) == 1
    current = records[0]
    assert current == (pin, 10, "pool/updates/main/s/sudo/" + pin.name)
    other = "arm64" if cpu == "amd64" else "amd64"
    offers = [current, old, (replace(pin, cpu=other), 10, "other")]
    if case == 10:
        offers.reverse()
    elif case == 18:
        offers.pop()
    elif case == 19:
        offers.pop(0)
    elif case == 20:
        offers.append((replace(pin, sha256="c" * 64), 10, "second"))
    elif case == 21:
        offers.append((pin, 11, "different"))
    elif case == 22:
        pins[cpu] = replace(pin, version="2.0")
    elif case == 23:
        pins[cpu] = replace(pin, sha256="c" * 64)
    elif case == 24:
        offers.append((pin, 10, "second"))
    return update.select(offers, pins)[cpu] == current


def fixture(work, cpu, case):
    cache = work / "cache"
    cache.mkdir()
    item = update.Package(NEW, cpu, "")
    path = cache / item.name
    control = work / "fixture/DEBIAN/control"
    control.parent.mkdir(parents=True)
    control.parent.chmod(0o755)
    name = "another" if case in (27, 43) else "sudo"
    arch = "all" if case in (28, 44) else cpu
    version = OLD if case in (29, 45) else NEW
    control.write_text(f"Package: {name}\nVersion: {version}\nArchitecture: {arch}\n"
                       "Maintainer: Test <test@example.invalid>\nDescription: Metadata only\n")
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", control.parent.parent, path],
                   stdout=subprocess.DEVNULL, check=True)
    item = replace(item, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return cache, item, path


def staging(work, cpu, case):
    cache, item, path = fixture(work, cpu, case)
    dest = work / "seed"
    if case == 26:
        path.write_bytes(path.read_bytes() + b"x")
    elif case == 30:
        path.rename(work / "moved")
        path.symlink_to(work / "moved")
    elif case == 31:
        path.unlink()
    elif case == 32:
        dest.mkdir()
        (dest / "keep").write_text("original")
    elif case == 33:
        path.write_bytes(b"")
    elif case == 34:
        (cache / "other.deb").write_text("stale")
    elif case in (35, 36):
        if case == 36:
            path.write_bytes(b"changed")
        with patch.object(update, "proposed", side_effect=AssertionError("unexpected download")):
            update.cache({cpu: item}, cache)
        return True
    elif case == 37:
        with patch.object(update.shutil, "copyfileobj", lambda _, out: out.write(b"changed")):
            update.stage(item, cache, dest)
        return True
    try:
        update.stage(item, cache, dest)
    finally:
        if case == 32:
            assert (dest / "keep").read_text() == "original"
    return (sorted(f.name for f in dest.iterdir()) == ["SHA256SUMS", "sudo.deb", "version"]
            and (dest / "sudo.deb").read_bytes() == path.read_bytes()
            and (dest / "version").read_text() == NEW + "\n"
            and (dest / "SHA256SUMS").read_text() == item.sha256 + "  sudo.deb\n")


def guest(work, cpu, case):
    cache, item, path = fixture(work, cpu, case)
    seed = work / "seed"
    seed.mkdir()
    (seed / "sudo.deb").write_bytes(path.read_bytes())
    (seed / "version").write_text(NEW + "\n")
    (seed / "SHA256SUMS").write_text(item.sha256 + "  sudo.deb\n")
    status = seed / "status"
    status.write_text(f"install ok installed {cpu} {OLD}\n")
    if case == 39:
        status.write_text(f"install ok installed {cpu} {NEW}\n")
    elif case == 40:
        status.write_text(f"install ok installed {cpu} 2.0\n")
    elif case == 41:
        status.write_text(f"install ok unpacked {cpu} {OLD}\n")
    elif case == 42:
        (seed / "sudo.deb").write_bytes(b"damaged")
    elif case == 46:
        (seed / "SHA256SUMS").write_text(item.sha256 + "  other.deb\n")
    elif case == 47:
        (seed / "version").write_text("../version\n")
    elif case == 48:
        status.write_text(f"install ok installed i386 {OLD}\n")
    elif case == 56:
        status.write_text(f"install ok installed {cpu} \n")
    elif case == 57:
        status.write_text(f"hold ok installed {cpu} {OLD}\n")

    # Only the listed read-only commands and test doubles are on PATH.
    tools = work / "bin"
    tools.mkdir()
    for name in ("cat", "sha256sum", "dpkg-deb", "tar"):
        (tools / name).symlink_to("/usr/bin/" + name)
    scripts = {
        "dpkg": 'if [[ $1 == --print-architecture ]]; then echo "$CPU"; else\n'
                '    [[ $1 == --compare-versions ]]; exec /usr/bin/dpkg "$@"\nfi',
        "dpkg-query": 'cat status',
        "apt-get": r'''printf '%s\n' "$@" >args
[[ $CASE != 49 ]]
if [[ $CASE != 50 ]]; then echo "install ok installed $CPU $TARGET" >status; fi''',
    }
    for name, code in scripts.items():
        tool = tools / name
        tool.write_text("#!/bin/bash\nset -eu\n" + code + "\n")
        tool.chmod(0o700)
    result = subprocess.run(["/bin/bash", ROOT / "vm/install-sudo"], cwd=seed, timeout=20,
                            env=dict(PATH=str(tools), CPU=cpu, TARGET=NEW, CASE=str(case)),
                            capture_output=True)
    called = (seed / "args").is_file()
    if called:
        args = (seed / "args").read_text().splitlines()
        assert args[-2:] == ["install", str(seed / "sudo.deb")]
        assert {"--no-remove", "--only-upgrade", "Dir::Etc::sourcelist=/dev/null",
                "Dir::Etc::sourceparts=/run/no-sources"} <= set(args)
    marker = f"BLASTO_SUDO_OK {cpu} {NEW}\n".encode()
    if result.returncode:
        assert marker not in result.stdout
        return 4 if called else 1
    assert result.stdout == marker
    return 2 if called else 3


def fetching(work, cpu, case):
    import source_review as review

    if case == 55:
        # Serve a real test signature to the ordinary Debian verifier.
        def untrusted(url, target, limit):
            assert url.endswith("/InRelease")
            target.write_bytes((ROOT / "tests/fixtures/inputs/InRelease").read_bytes())
        with patch.object(review, "download", untrusted):
            try:
                update.proposed({})
            except subprocess.CalledProcessError as error:
                assert error.cmd[0] == "sqv"
                return 1
            return 0
    pins, offers, packages = {}, {}, {}
    for arch in update.ARCHES:
        base = work / arch
        base.mkdir()
        _, item, path = fixture(base, arch, case)
        pins[arch] = item
        packages[arch] = path.read_bytes()
        size = len(packages[arch]) + (1 if case == 53 and arch == cpu else 0)
        if case == 54 and arch == cpu:
            item = replace(item, version="2.1")
        offers[arch] = item, size, arch
    cache = work / "new"
    calls = []

    def download(arch, target, size):
        calls.append(arch)
        data = packages[arch]
        if case == 52 and arch == cpu:
            data = data[:-1] + bytes([data[-1] ^ 1])
        target.write_bytes(data)

    with patch.object(update, "proposed", return_value=offers), patch.object(review, "download", download):
        try:
            update.cache(pins, cache)
        except ValueError:
            assert not list(cache.iterdir())
            if case == 54:
                assert not calls
            return 1
    assert set(calls) == set(update.ARCHES)
    for arch in pins:
        assert (cache / pins[arch].name).read_bytes() == packages[arch]
    return 0


def measure(cpu, case):
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if 51 <= case <= 55:
            return fetching(work, cpu, case)
        if case == 58:
            cache, item, path = fixture(work, cpu, case)
            swapped = work / "redirect"
            swapped.symlink_to(cache)
            try:
                update.stage(item, swapped, work / "unexpected")
            except ValueError:
                return 1
            return 0
        if case >= 38:
            return guest(work, cpu, case)
        try:
            if case <= 8:
                ok = listing(cpu, case)
            elif case <= 24:
                ok = selection(cpu, case)
            else:
                ok = staging(work, cpu, case)
        except (ValueError, FileExistsError):
            return 1
        assert ok
        return 0
