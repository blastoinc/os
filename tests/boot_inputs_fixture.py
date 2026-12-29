"""Check disposable Debian packages, newc payloads and package databases without booting them."""
import csv
import gzip
import json
import lzma
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from inventory_fixture import fields, inv, row
import boot_inputs as check

KERNEL = b"kernel bytes"
BUSYBOX = b"BusyBox bytes"
MODULES = {"virtio_blk": b"block", "xhci_pci": b"USB"}
INIT = (check.ROOT / "live/init").read_bytes()


def put(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


def ramdisk(root, case, modules, installer=None):
    tree = root / "early"
    if case == 46:
        (tree / "bin").mkdir(parents=True)
        (tree / "init").symlink_to("bin/busybox")
    else:
        put(tree / "init", b"earlier" if case == 4 else INIT, 0o600 if case == 5 else 0o755)
    put(tree / "bin/busybox", {8: b"other", 9: b""}.get(case, BUSYBOX), 0o644 if case == 43 else 0o755)
    if case == 7:
        put(tree / "bin/sh", BUSYBOX)
    else:
        (tree / "bin/sh").symlink_to("other" if case == 6 else "busybox")
    for name, data in modules.items():
        path = tree / f"modules/{name}.ko"
        if case == 47 and name == "xhci_pci":
            path.symlink_to("virtio_blk.ko")
        else:
            put(path, b"changed" if case == 20 else data, 0o600)
    order = list(modules)
    if case == 3:
        order.reverse()
    if case == 14:
        order.append("loop")
    if case == 15:
        order.pop()
    if case == 16:
        order.append(order[0])
    if case == 19:
        order[0] = "virtio-blk"
    if case == 48:
        put(tree / "modules/unused", b"file")
    content = "".join(name + "\n" for name in order).encode("ascii")
    put(tree / "modules/load", {17: b"", 18: content[:-1]}.get(case, content))
    if installer:
        installer.prepare(tree)
    names = [str(p.relative_to(tree)) for p in sorted(tree.rglob("*"))]
    if installer:
        names.insert(0, ".")
    if case == 41:
        names.append("init")
    owner = "1:1" if case == 44 else "0:0"
    archive = inv.capture("cpio", "-o", "-H", "newc", "--owner=" + owner, "--quiet",
                          stdin=("\n".join(names) + "\n").encode(), cwd=tree)
    if case == 40:
        archive = archive[:archive.index(b"TRAILER!!!")]
    if case == 42:
        archive += archive
    return gzip.compress(archive, mtime=0), order


def package(root, cache, name, cpu, version, modules, case):
    stage = root / name
    control = fields(name, cpu, version="2" if case == 29 else "1")
    put(stage / "DEBIAN/control", control.encode())
    (stage / "DEBIAN").chmod(0o755)
    if name == "busybox-static":
        if case != 10:
            put(stage / "usr/bin/busybox", BUSYBOX, 0o755)
    else:
        suffix = "other" if case == 13 else version
        put(stage / ("boot/vmlinuz-" + suffix), b"earlier" if case == 12 else KERNEL)
        folder = stage / "usr/lib/modules" / version / "kernel/drivers"
        for module, body in modules.items():
            path = folder / (module.replace("_", "-") + ".ko.xz")
            if case == 21 and module == "xhci_pci":
                continue
            if case == 24 and module == "xhci_pci":
                path.symlink_to("virtio-blk.ko.xz")
                continue
            data = lzma.compress(body, preset=0)
            put(path, data + (b"x" if case == 23 else b""))
            if case == 22:
                put(folder / (module + ".ko.xz"), data)
    archive = root / (name + ".deb")
    inv.capture("dpkg-deb", "--build", "-Znone", "--root-owner-group", stage, archive)
    checksum = check.preview.digest(archive)
    size = archive.stat().st_size
    if case != 25:
        if case == 26:
            archive.write_bytes(b"x" * size)
        archive.rename(cache / checksum)
    return checksum, size


def run(root, cpu, case, *, loader=None, installer=None, dual=False):
    modules = dict(MODULES)
    if case == 2:
        modules["loop"] = b"loop"
    profile = "desktop" if case == 1 else "cli" if case == 34 else "core"
    label = f"{profile}-{cpu}"
    cache = root / "cache"
    cache.mkdir()
    version = "6.12-" + cpu
    kernel = "linux-image-" + version
    initrd, order = ramdisk(root, case, modules, installer)
    fixture = root / f"blasto-{label}.iso"
    data = root / "test-root"
    put(data / "var/lib/dpkg/status", row(kernel, cpu, version="2" if case == 45 else "1").encode())
    put(data / ("boot/vmlinuz-" + version), b"other" if case == 11 else KERNEL)
    with fixture.open("xb") as stream:
        stream.truncate(8 * 1024**2)
    inv.capture("mkfs.ext4", "-q", "-F", "-d", data, fixture)
    checksum = "0" * 64 if case == 35 else check.preview.digest(fixture)
    inventory = root / "inventory"
    indexes = None if case == 39 else root / "indexes"
    dest = cache / "report" if case == 49 else root / "report"
    if case == 37:
        put(dest / "original", b"saved")
    args = [(fixture, checksum)] * {36: 2, 38: 0}.get(case, 1)

    def matched(folders, index, work, binaries):
        # Separate suites cover signed index collection and complete ISO extraction.
        assert folders == [inventory] and index == indexes
        for scope, name in (("disk", kernel), ("initramfs", "busybox-static")):
            sha, size = package(root, cache, name, cpu, version, modules, case)
            pkg = inv.Package(name, "1", cpu, name, "1")
            pin = ("1" * 64 if case == 28 else sha) if scope == "initramfs" else ""
            binaries.entries[label, scope, name] = "other" if case == 30 else cpu, pkg, pin
            binaries.archives[name, "1", cpu] = pkg, sha, size + int(case == 27)
        if loader is not None:
            loader.populate(root, cache, label, binaries)
        if case == 31:
            binaries.entries[label, "disk", "linux-image-6.11-" + cpu] = binaries.entries[label, "disk", kernel]
        return {"images": {label: {}}, "indexes": {}, "unresolved": int(case == 32),
                "binary_records": {"unresolved": int(case == 33)}}

    def extracted(copy, arch, edition, scratch, *, expected_loader, windows):
        assert windows == dual
        if loader is None:
            assert expected_loader is None
        else:
            loader.compare(expected_loader(loader.volume))
        assert arch == cpu and edition == profile and copy != fixture
        put(scratch / "media/vmlinuz", KERNEL)
        put(scratch / "media/initrd", initrd)
        return copy

    with patch.object(check.review, "collect", side_effect=matched), \
            patch.object(check.preview, "extract", side_effect=extracted):
        try:
            summary = check.build([inventory], indexes, cache, args, dest, uefi=loader is not None,
                                  installer=installer is not None and not dual, windows=dual)
        except ValueError:
            if case == 37:
                assert (dest / "original").read_bytes() == b"saved"
            else:
                assert not dest.exists()
            return 0
    assert json.loads((dest / "summary.json").read_text()) == summary
    assert summary["qualification"] == "review required"
    details = summary["images"][label]
    assert details["modules"] == len(order) and details["iso_sha256"] == checksum
    assert details["initrd_sha256"] == inv.sha(initrd) and summary["init_sha256"] == inv.sha(INIT)
    table = dest / "boot-inputs.tsv"
    assert inv.sha(table.read_bytes()) == summary["table_sha256"]
    with table.open() as f:
        lines = list(csv.DictReader(f, delimiter="\t"))
    assert [r["file"] for r in lines] == ["bin/busybox", "vmlinuz"] + [f"modules/{m}.ko" for m in order]
    assert [r["sha256"] for r in lines] == [inv.sha(BUSYBOX), inv.sha(KERNEL)] + [inv.sha(modules[m]) for m in order]
    assert next(r for r in lines if r["file"] == "modules/virtio_blk.ko")["package_file"].endswith("/virtio-blk.ko.xz")
    assert len(lines) == summary["records"]
    if loader is not None:
        loader.verify(details["uefi"])
    else:
        assert "uefi" not in details
    if installer:
        assert details["installer"].get("target") == ("windows" if dual else None)
        installer.report(details["installer"])
    else:
        assert "installer" not in details
    return len(lines)


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        return run(Path(tmp).resolve(), arch, case)
