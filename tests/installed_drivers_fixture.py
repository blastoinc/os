"""Exercise a Debian-style installed initramfs using temporary bytes, without loading drivers."""
import hashlib
import lzma
import stat
import subprocess
from unittest.mock import patch

import installed_drivers as drivers

PRIMARY = "kernel/drivers/nvme/nvme.ko.xz"
SECOND = "kernel/drivers/nvme/nvme-core.ko.xz"
THIRD = "kernel/lib/crc32.ko"
REGULAR = stat.S_IFREG | 0o644


def newc(rows):
    output = bytearray()
    for path, body, mode, links in [*rows, ("TRAILER!!!", b"", 0, 1)]:
        name = path.encode("ascii") + b"\0"
        fields = [1, mode, 0, 0, links, 1, len(body), 0, 0, 0, 0, len(name), 0]
        output.extend(b"070701" + b"".join(b"%08x" % n for n in fields) + name)
        output.extend(b"\0" * (-len(output) % 4))
        output.extend(body)
        output.extend(b"\0" * (-len(output) % 4))
    return bytes(output)


def module(path, arch, version):
    data = bytearray(64)
    data[:7] = b"\x7fELF\x02\x01\x01"
    data[16:18] = (1).to_bytes(2, "little")
    data[18:20] = (62 if arch == "amd64" else 183).to_bytes(2, "little")
    name = path.split("/")[-1].split(".ko")[0].replace("-", "_")
    data += f"vermagic={version} SMP\0name={name}\0".encode("ascii")
    return lzma.compress(data, preset=0) if path.endswith(".xz") else bytes(data)


def sample(arch, case):
    version = "6.12-test-" + arch
    other = "arm64" if arch == "amd64" else "amd64"
    prefix = "usr/lib/modules/" + version + "/"
    nodes = {PRIMARY: [SECOND], SECOND: [THIRD], THIRD: []}
    if case <= 2:
        nodes = {}
    elif case == 3:
        nodes = {PRIMARY: []}
    elif case == 21:
        nodes[THIRD] = [PRIMARY]
    elif case == 22:
        nodes[SECOND] = [THIRD, THIRD]
    elif case == 23:
        nodes[PRIMARY] = ["kernel/../unexpected.ko"]
    built = "kernel/drivers/nvme/nvme.ko\n" if case in (1, 17, 20) else ""
    if case == 2:
        nodes = {PRIMARY: []}
    deps = "".join(f"{path}: {' '.join(needs)}\n" for path, needs in nodes.items())
    disk = {path: module(path, arch, version) for path in nodes}
    for i, key in enumerate((PRIMARY, THIRD)):
        if case == 7 + i:
            disk[key] = module(key, other, version)
        if case == 9 + i:
            disk[key] = module(key, arch, version + "-old")
    if case == 11:
        disk[SECOND] = module(PRIMARY, arch, version)
    if case == 12:
        disk[PRIMARY] = disk[PRIMARY][:-4]

    initial = dict(disk)
    manifest, known = deps, built
    if case == 2:
        initial, manifest = {}, ""
    elif case in (5, 6):
        key = PRIMARY if case == 5 else THIRD
        initial[key] += b"different"
    elif case == 13:
        del initial[SECOND]
    elif case == 14:
        manifest = manifest.replace(THIRD + ": \n", "")
        del initial[THIRD]
    elif case == 15:
        manifest = manifest.replace(SECOND + ": " + THIRD, SECOND + ":")
    elif case == 16:
        initial["kernel/lib/extra.ko"] = b"unexpected"
    elif case == 17:
        known, deps, initial, manifest = "", "", {}, ""
    elif case == 18:
        known = "kernel/drivers/nvme/nvme.ko\n"
        initial, manifest = {}, ""
    elif case == 19:
        deps = ""
    elif case == 24:
        manifest += THIRD + ": \n"
    elif case == 25:
        deps += THIRD + ": \n"
    elif case == 26:
        manifest = manifest.replace(THIRD, "/etc/other")
    elif case == 27:
        manifest = manifest.replace(SECOND, SECOND.replace("-core", "_core"))
    disk.update({"modules.dep": deps.encode(), "modules.builtin": (built or "kernel/misc/one.ko\n").encode()})
    # All real test images have additional drivers in both index files.
    if not deps:
        disk["modules.dep"] = b"kernel/misc/unused.ko:\n"
    if not manifest:
        manifest = "kernel/misc/unused.ko:\n"
        initial["kernel/misc/unused.ko"] = b"unused"

    first = [("usr", b"", stat.S_IFDIR | 0o755, 2)]
    last = first.copy()
    for path, body in initial.items():
        mode = stat.S_IFLNK | 0o777 if path == PRIMARY and case == 28 else REGULAR
        links = 2 if path == SECOND and case == 29 else 1
        first.append((prefix + path, body, mode, links))
    last.extend([(prefix + "modules.dep", manifest.encode(), REGULAR, 1),
                 (prefix + "modules.builtin", (known or "kernel/misc/one.ko\n").encode(), REGULAR, 1)])
    if case == 30:
        last.append(first[-1])
    elif case == 31:
        first.append(first[-1])
    elif case == 32:
        last.pop()
    elif case == 33:
        last.pop(1)
    elif case == 34:
        first.append(("usr/../../etc/fake", b"bad", REGULAR, 1))
    elif case == 35:
        last[0] = ("usr", b"lib", stat.S_IFLNK | 0o777, 1)
    elif case == 36:
        first[1] = (prefix + PRIMARY, b"", REGULAR, 1)
    elif case == 37:
        last.extend(first[1:])
        first = first[:1]
    elif case == 38:
        disk["modules.dep"] = disk["modules.dep"].replace(THIRD.encode(), b"kernel/./crc32.ko")
    prefix_data = newc(first)
    raw = newc(last) + (newc([]) if case == 39 else b"\0" * 24)
    if case == 40:
        raw = raw[:-72]
    packed = subprocess.check_output(["zstd", "-qc", "-1"], input=raw, timeout=10)
    if case == 41:
        packed = packed[:-5]
    if case == 42:
        packed = b"unsupported" + packed
    if case == 43:
        prefix_data = prefix_data[:-16]
    archive = prefix_data + b"\0" * 48 + packed
    limit = {44: len(archive) - 1, 45: len(archive)}.get(case, drivers.early_files.LIMIT)
    if case in (46, 47):
        raw += b"\0" * 8192
        packed = subprocess.check_output(["zstd", "-qc", "-1"], input=raw, timeout=10)
        archive = prefix_data + packed
        limit = len(raw) - int(case == 46)
        assert len(archive) < limit

    def fetch(path):
        assert path in disk
        return disk[path]

    with patch.object(drivers.early_files, "LIMIT", limit):
        report = drivers.inspect(arch, version, archive, fetch)
    assert report["initrd_sha256"] == hashlib.sha256(archive).hexdigest()
    assert set(report["drivers"]) == drivers.DRIVERS
    if case in (4, 37, 45, 47):
        assert report["module_files_compared"] == 3
    return {"absent": 1, "built-in": 2, "omitted": 3, "included": 4}[report["drivers"]["nvme"]]


def measure(arch, case):
    try:
        return sample(arch, case)
    except (ValueError, lzma.LZMAError):
        return 0
