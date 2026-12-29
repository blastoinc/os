"""Compare storage drivers in the standard Debian 13 boot archive to the installed kernel tree."""
import hashlib
import re
import stat
import subprocess
import tempfile

import kernel_inventory
import early_files
from source import require

DRIVERS = frozenset("""
    hv_vmbus hv_storvsc nvme vmw_pvscsi mptspi mpt3sas mptsas sym53c8xx ahci
    ata_piix virtio_pci virtio_blk virtio_scsi sd_mod btrfs xhci_pci usb_storage uas
""".split())
MODULE = re.compile(r"kernel/(?:[A-Za-z0-9_+.-]+/)*[A-Za-z0-9_+-]+\.ko(?:\.xz)?")


def unpack(data):
    """The current Debian image has one uncompressed archive and a Zstandard archive."""
    require(len(data) <= early_files.LIMIT, "Installed boot archive exceeds the inspection limit")
    first, end = early_files.newc(data)
    tail = data[end:].lstrip(b"\0")
    require(tail.startswith(b"\x28\xb5\x2f\xfd"), "Expected Debian's compressed initramfs")
    # Only stream a bounded amount of decoded data. Do not extract archive paths.
    with tempfile.TemporaryFile() as compressed:
        compressed.write(tail)
        compressed.seek(0)
        with subprocess.Popen(["zstd", "-dqc", "-M128M"], stdin=compressed, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            raw = proc.stdout.read(early_files.LIMIT + 1)
            if len(raw) > early_files.LIMIT:
                proc.kill()
                raise ValueError("Expanded boot archive exceeds the inspection limit")
            require(proc.wait() == 0, "Cannot decode the installed initramfs")
    second, end = early_files.newc(raw)
    require(not raw[end:].strip(b"\0"), "Unexpected extra initramfs data")
    for key in first.keys() & second.keys():
        require(stat.S_ISDIR(first[key][0]) and stat.S_ISDIR(second[key][0]),
                "Duplicate file across boot archives")
    return first | second


def dependencies(text):
    result = {}
    for row in text.splitlines():
        path, sep, children = row.partition(":")
        needs = children.split()
        require(sep and path not in result and len(needs) == len(set(needs)), "Ambiguous module dependencies")
        for item in [path, *needs]:
            require(MODULE.fullmatch(item) and not {".", ".."}.intersection(item.split("/")),
                    "Invalid kernel module path")
        result[path] = set(needs)
    return result


def inspect(arch, kernel, data, fetch):
    """Check the installed copy, including every hard dependency of each selected module."""
    prefix = "usr/lib/modules/" + kernel + "/"
    archive = unpack(data)

    def boot(path):
        return early_files.regular(archive, prefix + path)

    installed_text = fetch("modules.dep").decode("ascii")
    initial_text = boot("modules.dep").decode("ascii")
    installed = dependencies(installed_text)
    initial = dependencies(initial_text)
    disk = kernel_inventory.index(fetch("modules.builtin").decode("ascii"), installed_text, DRIVERS)
    startup = kernel_inventory.index(boot("modules.builtin").decode("ascii"), initial_text, DRIVERS)
    files = {p.removeprefix(prefix) for p in archive if p.startswith(prefix) and ".ko" in p.split("/")[-1]}
    require(files == initial.keys(), "Installed boot files differ from their dependency index")
    checked = set()

    def verify(path, chain):
        if path in checked:
            return
        require(path not in chain and len(chain) < 64, "Invalid kernel dependency chain")
        require(path in installed and path in initial and installed[path] == initial[path],
                "Missing or inconsistent boot dependency")
        body = boot(path)
        require(body == fetch(path), "Boot module differs from the installed driver")
        name = path.split("/")[-1].split(".ko")[0].replace("-", "_")
        kernel_inventory.classify(name, arch, kernel, {name: path}, set(), lambda _: body, None)
        for child in installed[path]:
            verify(child, chain | {path})
        checked.add(path)

    states = {}
    for name in sorted(DRIVERS):
        if name in startup:
            require(name in disk and startup[name] == disk[name], "Unexpected driver in boot index")
        if name not in disk:
            states[name] = "absent"
        elif disk[name] is None:
            require(name in startup, "Boot index lacks a built-in driver")
            states[name] = "built-in"
        elif name not in startup:
            states[name] = "omitted"
        else:
            verify(disk[name], set())
            states[name] = "included"
    return {"initrd_sha256": hashlib.sha256(data).hexdigest(), "drivers": states,
            "module_files_compared": len(checked)}
