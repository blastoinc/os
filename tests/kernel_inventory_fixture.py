"""Use synthetic driver files on both CPUs. No module is ever loaded."""
import lzma
from types import SimpleNamespace

import kernel_inventory as inventory


def probe(arch, case):
    other = "arm64" if arch == "amd64" else "amd64"
    cpu = {"amd64": 62, "arm64": 183}
    name = "virtio_blk"
    if 40 <= case <= 45:
        name = "mptsas" if case % 2 else "sym53c8xx"
        assert name in inventory.GROUPS["storage"].split()
    wanted = "6.12-test-" + arch
    kernel = SimpleNamespace(name="linux-image-" + wanted, arch=arch)
    meta = SimpleNamespace(name="linux-image-" + arch, arch=arch)
    packages = [kernel, meta]
    if case == 35:
        kernel.arch = other
    if case == 36:
        packages.append(SimpleNamespace(name="linux-image-6.1-old-" + arch, arch=arch))
    if case == 37:
        packages.remove(kernel)
    if case == 38:
        kernel.name = "linux-image-6.12-test-" + other
    version = inventory.kernel_version(packages, arch)
    assert version == wanted

    base = "kernel/drivers/block/"
    path = base + name + ".ko"
    if case == 5:
        path = path.replace("virtio_blk", "virtio-blk")
    if case == 14:
        path = base + "../virtio_blk.ko"
    if case == 15:
        path = "/" + path
    if case == 16:
        path = "kernel/bad name/virtio_blk.ko"
    if case == 17:
        path += ".bad"
    if case in (3, 4, 6, 26, 40, 41, 42, 43, 44, 45):
        path += ".xz"
    built = path if case in (1, 8, 10, 13) else ""
    modules = "" if case in (0, 1, 7, 8, 13) else path + ":"
    if case == 9:
        modules += "\n" + modules
    if case == 11:
        modules += "\n" + modules.replace("_", "-")
    if case == 12:
        modules = path
    if case == 13:
        built += ":"
    if case == 6:
        modules += "\nkernel/misc/test.ko:"
    entries = inventory.index(built, modules)

    order = ["loop"]
    if case in (4, 6, 7, 8, 28, 42, 43, 44, 45):
        order.append(name)
    paths = ["modules/" + n + ".ko" for n in order]
    if case == 29:
        order += order
        paths += paths
    if case == 30:
        order, paths = ["../loop"], ["modules/../loop.ko"]
    if case == 31:
        order = ["ext4"]
    if case == 32:
        paths = []
    if case == 33:
        paths += paths
    if case == 34:
        order, paths = [], []
    early = inventory.live_modules("\n".join(paths), order)
    data = bytearray(64)
    data[:7] = b"\x7fELF\x02\x01\x01"
    data[16:18] = (1).to_bytes(2, "little")
    data[18:20] = cpu[arch].to_bytes(2, "little")
    if case in (18, 19, 20, 21, 22):
        offset, value = {18: (0, 0), 19: (4, 1), 20: (5, 2), 21: (16, 2),
                         22: (18, cpu[other])}[case]
        data[offset] = value
    tag = {23: "6.1-old-" + arch, 24: version + "2"}.get(case, version)
    data += b"vermagic=" + tag.encode() + b" SMP\0name=" + (b"loop" if case == 25 else name.encode()) + b"\0"
    content = bytes(data[:24] if case == 27 else data)

    def fetch(request):
        assert request == path and case not in (0, 1)
        if path.endswith(".xz"):
            packed = lzma.compress(content, preset=0)
            return packed[:-1] if case == 26 else packed
        return content

    def initial(request):
        assert request == f"modules/{name}.ko" and name in early
        return content + b"other" if case in (28, 44, 45) else content

    result = inventory.classify(name, arch, version, entries, early, fetch, initial)
    return {"absent": 1, "built-in": 2, "module": 3, "early": 4}[result]


def measure(arch, case):
    try:
        return probe(arch, case)
    except (ValueError, lzma.LZMAError):
        return 0
