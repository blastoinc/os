"""Measure guest source selection, rebuild comparison and archive publication."""
import io
from pathlib import Path
import shutil
import tarfile
from tempfile import TemporaryDirectory

import channel_fixture
import guest_sources as source

REVISION = "d" * 40


def dataset(case):
    modules = ("src/plan.blasto", "src/adviser.blasto", "src/common-app.blasto", "src/firmware-action.blasto")
    files = dict.fromkeys(source.NOTICES + modules, "100644")
    if case in (46, 48):
        files["src/next.blasto"] = "100644"
    files.update(dict.fromkeys(source.SCRIPTS, "100755"))
    if 1 <= case <= 5:
        del files[("LICENSE", "NOTICE", "scripts/build-tools", "src/plan.blasto", "src/adviser.blasto")[case - 1]]
    if case == 49:
        del files["scripts/blasto-firmware"]
    if case == 50:
        del files["src/firmware-action.blasto"]
    if case == 53:
        del files["scripts/rust_notices.py"]
    if case == 35:
        del files["src/common-app.blasto"]
    if 6 <= case <= 12:
        name = ("src/link.blasto", "src/.env", "src/other.py", "src/example/x.blasto", "../escape.blasto",
                "/tmp/input", "out/blasto-hw-amd64.deb")[case - 6]
        files[name] = "120000" if case == 6 else "100644"
    if case == 13:
        files["scripts/build-tools"] = "100644"
    entries = [f"{mode} blob {REVISION}\t{name}\0" for name, mode in files.items()]
    if case == 14:
        entries.append(entries[0])
    if case == 15:
        entries[0] = entries[0].replace("blob", "commit")
    if case == 16:
        entries[0] = entries[0].replace(REVISION, "xyz")
    names = source.selection("".join(entries).encode())
    return {name: b"synthetic input\n" for name in names}


def packages(root, work, arch, case, inputs):
    for directory in (root, work):
        (directory / "out").mkdir()
    for current, name in zip(source.ARCHES, source.PACKAGES):
        if current == arch and case == 30:
            channel_fixture.fixture(root / "new", current, root / name, 3)
        else:
            cpu = {"amd64": "arm64", "arm64": "amd64"}[current] if case == 29 else current
            shutil.copyfile(source.ROOT / f"out/blasto-hw-{cpu}.deb", root / name)
        if current == arch and case == 28:
            (work / name).symlink_to(root / name)
        elif current != arch or case != 26:
            shutil.copyfile(root / name, work / name)
        if current == arch and case == 27:
            (work / name).write_bytes(b"changed")
    programs = ['adviser', 'common-app', 'firmware-action']
    if case in (47, 48):
        programs.append('next')
    for name in programs:
        if (name == "adviser" and case == 31) or (name == "common-app" and case == 36):
            continue
        if name == "firmware-action" and case == 51:
            continue
        rust = f"out/{name}.rs"
        (root / rust).write_bytes(b"generated")
        (work / rust).write_bytes(b"stale" if case == 32 else b"generated")
        for cpu in source.ARCHES:
            item = f"out/{name}-{cpu}"
            data = (name + "-" + cpu).encode()
            (root / item).write_bytes(data)
            (work / item).write_bytes(data)
    if case == 52:
        (work / f"out/firmware-action-{arch}").write_bytes(b"unmatched")
    program = f"out/common-app-{arch}"
    if case in (37, 38, 40, 41):
        missing, other = (root, work) if case in (37, 40) else (work, root)
        (missing / program).unlink()
        if case in (40, 41):
            (missing / program).symlink_to(other / program)
    if case == 39:
        (work / program).write_bytes(b"changed")
    if case == 42:
        other_cpu, = [cpu for cpu in source.ARCHES if cpu != arch]
        shutil.copyfile(work / f"out/common-app-{other_cpu}", root / program)
    if case == 43:
        (work / "out/unused-amd64").write_bytes(b"unexpected")
    if case == 44:
        (root / "out/unrelated.log").write_bytes(b"private")
    if case == 45:
        (work / program).write_bytes(b"")
    if case == 33:
        (work / "out/extra name.rs").write_bytes(b"unexpected")
    return source.confirm(root, work, inputs)


def archive(inputs, work, case):
    outputs = {name: b"package" for name in source.PACKAGES}
    outputs.update({f"out/common-app-{cpu}": cpu.encode() for cpu in source.ARCHES})
    outputs["out/common-app.rs"] = b"generated"
    data = source.bundle(REVISION, inputs, "1-1", outputs)
    assert data == source.bundle(REVISION, dict(reversed(inputs.items())), "1-1", outputs)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        base = "blasto-hw-sources/"
        expected = set(inputs) | {"SOURCES.sha256", "REBUILD.sha256", "SOURCE.txt"}
        assert tar.getnames() == sorted(base + key for key in expected)
        for item in tar:
            assert item.isreg() and item.mtime == item.uid == item.gid == 0
            assert item.mode == (0o755 if item.name[len(base):] in source.SCRIPTS else 0o644)
        assert tar.extractfile(base + "REBUILD.sha256").read() == source.checksums(outputs)
        assert REVISION.encode() in tar.extractfile(base + "SOURCE.txt").read()
    path = work / source.ARCHIVE
    if case == 17:
        path.write_bytes(b"keep")
    if case == 18:
        path.symlink_to("missing")
    if case == 19:
        path.write_bytes(data)
    if case in (0, 17, 18):
        source.finish("prepare", work, path, data)
    if case == 20:
        path.write_bytes(data[:-1])
    if case == 21:
        path.write_bytes(data + b"extra")
    if case == 22:
        path.write_bytes(b"x" + data[1:])
    if case == 23:
        path.symlink_to("alternate")
        (work / "alternate").write_bytes(data)
    if case == 24:
        path.write_bytes(source.bundle("f" * 40, inputs, "1-1", outputs))
    if case == 25:
        path.write_bytes(source.bundle(REVISION, inputs, "2-1", outputs))
    assert source.finish("verify", work, path, data) == source.digest(data)
    return 1


def measure(arch, case):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        work = root / "work"
        work.mkdir()
        try:
            inputs = dataset(case)
            if case < 26:
                return archive(inputs, work, case)
            version, outputs = packages(root, work, arch, case, inputs)
            expected = set(source.PACKAGES)
            programs = ("adviser", "common-app", "firmware-action") + (("next",) if case == 48 else ())
            for tool in programs:
                expected.add(f"out/{tool}.rs")
                expected.update(f"out/{tool}-{cpu}" for cpu in source.ARCHES)
            assert version and set(outputs) == expected
            return 2
        except (ValueError, OSError):
            if case == 17:
                assert (work / source.ARCHIVE).read_bytes() == b"keep"
            if case == 18:
                assert (work / source.ARCHIVE).is_symlink() and not (work / "missing").exists()
            return 0
