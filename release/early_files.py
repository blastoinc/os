"""Read the single root-owned newc archive produced by scripts/iso without unpacking it."""
import gzip
import re
import stat

from inventory import require

LIMIT = 128 * 1024**2


def entries(path):
    with gzip.open(path, "rb") as stream:
        data = stream.read(LIMIT + 1)
    require(len(data) <= LIMIT, "Expected a standard live initramfs")
    result, end = newc(data)
    require(not data[end:].strip(b"\0"), "Expected a single initramfs")
    return result


def newc(data):
    """Read one newc archive and return the offset just past its trailer."""
    result = {}
    pos = 0
    while True:
        header = data[pos:pos + 110]
        require(re.fullmatch(rb"070701[0-9A-Fa-f]{104}", header), "Expected a complete newc header")
        fields = [int(header[i:i + 8], 16) for i in range(6, 110, 8)]
        mode, uid, gid, links = fields[1:5]
        size, length = fields[6], fields[11]
        pos += len(header)
        # newc includes the final NUL in the name size. Both boundaries
        # are aligned to four bytes, independently of the stored file size.
        raw = data[pos:pos + length]
        require(len(raw) == length and raw.endswith(b"\0") and raw.count(b"\0") == 1,
                "Incomplete initramfs filename")
        name = raw[:-1].decode("ascii")
        start = (pos + length + 3) & ~3
        end = start + size
        require(end <= len(data) and uid == gid == 0, "Unexpected initramfs entry")
        if name == "TRAILER!!!":
            require(size == 0, "Unexpected data in initramfs trailer")
            return result, end
        require(name not in result and (name == "." or not {"", ".", ".."}.intersection(name.split("/"))),
                "Expected unique canonical names in the live initramfs")
        result[name] = mode, links, data[start:end]
        pos = (end + 3) & ~3


def regular(items, name, executable=False):
    require(name in items, f"Missing {name} in live initramfs")
    mode, links, data = items[name]
    require(stat.S_ISREG(mode) and links == 1 and data and (not executable or mode & stat.S_IXUSR),
            f"Unexpected initramfs file {name}")
    return data


def startup(path, init):
    return checked(entries(path), init)


def checked(items, init):
    require(regular(items, "init", True) == init, "Live init differs from this checkout")
    mode, links, name = items.get("bin/sh", (0, 0, b""))
    require(stat.S_ISLNK(mode) and links == 1 and name == b"busybox", "Expected the BusyBox shell link")
    files = {"bin/busybox": regular(items, "bin/busybox", True)}
    order = regular(items, "modules/load")
    require(re.fullmatch(rb"(?:[a-zA-Z0-9_]+\n)+", order), "Expected a module name per line")
    modules = order.decode("ascii").splitlines()
    require(len(set(modules)) == len(modules), "Repeated early module")
    for module in modules:
        key = f"modules/{module}.ko"
        files[key] = regular(items, key)
    require({n for n in items if n.startswith("modules/")} == {"modules/load"} | (files.keys() - {"bin/busybox"}),
            "Unexpected files in the early module directory")
    return files, order
