"""Compare private ext4 fixtures with local package archives without installing them."""
import io
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from inventory_fixture import fields, inv
import installer_tools as tools


def staged(root, cpu, case):
    disk = root / "base"
    disk.mkdir()
    cache = root / "cache"
    cache.mkdir()
    label = ("desktop-" if case == 1 else "core-") + cpu
    table = tools.review.BinaryReview()
    for name, programs in tools.PROGRAMS.items():
        arch = "all" if name == "initramfs-tools-core" else cpu
        p = inv.Package(name, "1", arch, name, "1")
        stage = root / name
        control = stage / "DEBIAN"
        control.mkdir(parents=True, mode=0o755)
        control.chmod(0o755)
        (control / "control").write_text(fields(name, arch))
        for path in programs.split():
            for folder in (stage, disk):
                file = folder / "usr" / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes((path + " " + arch).encode())
                file.chmod(0o4755 if path in tools.SETUID else 0o755)
        deb = root / "archive.deb"
        inv.capture("dpkg-deb", "--root-owner-group", "-Znone", "--build", stage, deb)
        digest = inv.sha(deb.read_bytes())
        table.entries[label, "disk", name] = cpu, p, ""
        table.archives[name, "1", arch] = p, digest, str(deb.stat().st_size)
        deb.rename(cache / digest)
    target = disk / "usr/bin/btrfs"
    if case == 2:
        target.write_bytes(b"X" + target.read_bytes()[1:])
    if case == 3:
        target.unlink()
    if case == 4:
        target.unlink()
        target.symlink_to("bash")
    if case == 5:
        (disk / "usr/bin/sudo").chmod(0o755)
    if case == 6:
        target.chmod(0o4755)
    if case == 7:
        target.write_bytes(b"")
    if case in (8, 9, 10):
        key = label, "disk", "bash"
        if case == 8:
            del table.entries[key]
        if case == 9:
            digest = table.archives["bash", "1", cpu][1]
            archive = cache / digest
            archive.chmod(0o600)
            archive.write_bytes(b"x" + archive.read_bytes()[1:])
        if case == 10:
            table.entries[key] = (*table.entries[key][:2], "a" * 64)
    image = root / "test.img"
    with image.open("xb") as file:
        file.truncate(8 * 1024**2)
    inv.capture("mke2fs", "-q", "-F", "-t", "ext4", "-d", disk, image)
    actions = []
    for path in sorted((disk / "usr").rglob("*")) + [disk / "usr"]:
        name = "/" + path.relative_to(disk).as_posix()
        mode = 0o040755 if path.is_dir() else (0o104755 if path.stat().st_mode & 0o4000 else 0o100755)
        for field, number in (("uid", 0), ("gid", 0)):
            actions.append(f"set_inode_field {name} {field} {number}")
        if not path.is_symlink():
            actions.append(f"set_inode_field {name} mode 0{mode:o}")
    inv.capture("debugfs", "-w", "-f", "-", image, stdin=("\n".join(actions) + "\n").encode())
    report = tools.compare(image, label, table, cache)
    for path, data in report.items():
        f = disk / path
        if data["bytes"] != f.stat().st_size or data["sha256"] != inv.sha(f.read_bytes()):
            raise AssertionError("Changed program bytes in report")
        arch = "all" if data["package"] == "initramfs-tools-core" else cpu
        if data["deb_sha256"] != table.archives[data["package"], "1", arch][1]:
            raise AssertionError("Changed origin")
    return len(report)


def metadata(case):
    paths = {"bin/bash"}
    data = []
    for name in ("/usr", "/usr/bin", "/usr/sbin", "/usr/bin/bash"):
        is_dir = name != "/usr/bin/bash"
        kind = "directory" if is_dir else "regular"
        mode = "0755"
        owner = group = 0
        size = tools.LIMIT
        if is_dir and name == "/usr/bin":
            if case == 12:
                continue
            if case == 13:
                mode = "0777"
            if case == 14:
                kind = "symlink"
            if case == 15:
                group = 1000
        if not is_dir:
            if case == 16:
                kind = "directory"
            if case == 17:
                mode = "0644"
            if case == 18:
                owner = 1
            if case == 19:
                group = 1
            if case == 20:
                size += 1
            if case == 21:
                name = "/usr/bin/dash"
        data.append(f"debugfs: stat {name}\nInode: 1   Type: {kind}    Mode: {mode}   Flags: 0x0\n"
                    f"User: {owner}   Group: {group}   Project: 0   Size: {size}\n")
    if case == 22:
        data += data[-1:]
    if case == 23:
        paths = {"bin/../../bin/bash"}
    if case == 24:
        paths = {"bin/bash\nstat /sample"}
    with patch.object(inv, "capture", return_value="".join(data).encode()) as read:
        try:
            return len(tools.attributes(Path("fixture"), paths))
        finally:
            if case in (23, 24):
                read.assert_not_called()


def member(case):
    body = b"checked"
    key = "usr/bin/sudo"
    expected = {key: {"bytes": len(body), "mode": 0o4755, "sha256": inv.sha(body)}}
    archive = io.BytesIO()
    with tarfile.open(mode="w", fileobj=archive) as stream:
        path = key if case == 25 else "./" + key
        if case == 27:
            path = "/" + key
        if case == 28:
            path += ".earlier"
        info = tarfile.TarInfo(path)
        info.uid = int(case == 29)
        info.gid = int(case == 30)
        info.mode = 0o755 if case == 31 else 0o4755
        if case in (32, 33):
            info.type = tarfile.SYMTYPE if case == 32 else tarfile.LNKTYPE
            info.linkname = "bash"
            body = b""
        if case == 34:
            body += b"!"
        if case == 35:
            body = body.upper()
        info.size = len(body)
        stream.addfile(info, io.BytesIO(body))
        if case == 36:
            info.name = key
            stream.addfile(info, io.BytesIO(body))
    archive.seek(0)
    tools.match(archive, expected)
    return len(expected)


def independent(root, cpu, case):
    name = "bash" if case == 37 else "initramfs-tools-core"
    arch = cpu if case == 40 else "all"
    db = tools.review.BinaryReview()
    label = "core-" + cpu
    entry = (label, "initramfs" if case == 38 else "disk", name)
    stage = root / "package"
    control = stage / "DEBIAN"
    control.mkdir(parents=True)
    control.chmod(0o755)
    (control / "control").write_text(fields(name, arch, version="2" if case == 43 else "1"))
    deb = root / "input.deb"
    inv.capture("dpkg-deb", "--root-owner-group", "-Znone", "--build", stage, deb)
    digest = inv.sha(deb.read_bytes())
    version = inv.Package(name, "1", arch, name, "1")
    indexed = inv.Package(name, "2", arch, name, "2") if case == 42 else version
    other = "amd64" if cpu == "arm64" else "arm64"
    db.entries[entry] = other if case == 39 else cpu, version, digest if case == 38 else ""
    db.archives[name, "1", arch] = indexed, digest, str(deb.stat().st_size)
    if case == 44:
        (root / digest).symlink_to(deb.name)
    elif case != 45:
        deb.rename(root / digest)
    with tools.boot_inputs.verified_archive(db, root, entry, independent=case != 41) as (path, _, _):
        return int(path.is_file())


def measure(cpu, case):
    try:
        if 0 <= case <= 10:
            with TemporaryDirectory() as path:
                return staged(Path(path), cpu, case)
        if 11 <= case <= 24:
            return metadata(case)
        if 25 <= case <= 36:
            return member(case)
        if 37 <= case <= 45:
            with TemporaryDirectory() as path:
                return independent(Path(path), cpu, case)
    except FileNotFoundError:
        if case == 45:
            return 0
        raise
    except ValueError:
        return 0
    raise AssertionError("Unknown program check")
