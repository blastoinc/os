"""Keep GRUB's kernel entries and every verified image in the same Btrfs root."""
from functools import cmp_to_key
import os
from pathlib import Path
import re
import subprocess
import tempfile

from checkpoints import KERNEL, UUID, Refused, directory, regular, require, run

ACTION = "/usr/lib/blasto/kernel-action"
HEADER = "# Blasto kernel menu v1"
DESKTOP_HEADER = "# Blasto kernel menu v2"
PORTS = {"amd64": "ttyS0", "arm64": "ttyAMA0"}
HOOKS = {
    "etc/kernel/postinst.d/zz-blasto-boot": "postinst",
    "etc/kernel/prerm.d/zz-blasto-boot": "prerm",
    "etc/kernel/postrm.d/zz-blasto-boot": "postrm",
    "etc/initramfs/post-update.d/zz-blasto-boot": "initrd",
}


def supported(name, arch):
    return bool(arch in PORTS and KERNEL.fullmatch(name) and name.endswith("-" + arch)
                and re.fullmatch(r"[0-9][0-9A-Za-z.+~-]+", name))


def menu_kind(text):
    """Read only the header here. Call recorded() before trusting any entries."""
    header, _, arch = text.partition("\n")[0].rpartition(" ")
    require(header in (HEADER, DESKTOP_HEADER) and arch in PORTS, "Unrecognized Blasto boot menu.")
    return arch, header == DESKTOP_HEADER


def render(uuid, arch, names, *, desktop=False):
    require(UUID.fullmatch(uuid) and arch in PORTS and names and
            len(set(names)) == len(names) and all(supported(n, arch) for n in names),
            "Unexpected Blasto boot parameters.")
    header = DESKTOP_HEADER if desktop else HEADER
    lines = [f"{header} {arch}", "set default=0", "set timeout_style=menu", "set timeout=4"]

    def entry(name, *, basic=False):
        label = "Basic graphics  |  " if basic else ""
        option = " nomodeset" if basic else ""
        lines.extend([
            f"menuentry 'Blasto OS  |  {label}Linux {name}' {{",
            f"    linux /@root/boot/vmlinuz-{name} root=UUID={uuid} rootfstype=btrfs "
            f"rootflags=subvol=@root rw console=tty0 console={PORTS[arch]},115200 systemd.gpt_auto=0{option}",
            f"    initrd /@root/boot/initrd.img-{name}",
            "}",
        ])

    for name in names:
        lines.append(f"# kernel {name}")
        entry(name)
    if desktop:
        # Reuse the default pair. Leave all normal entries and previous kernel positions intact.
        entry(names[0], basic=True)
    return "\n".join(lines) + "\n"


def recorded(text, uuid, running):
    """Parse only our exact generated grammar. Never run a recovered config."""
    arch, desktop = menu_kind(text)
    names = [line.removeprefix("# kernel ") for line in text.splitlines() if line.startswith("# kernel ")]
    require(running in names and text == render(uuid, arch, names, desktop=desktop),
            "The saved GRUB menu is incomplete or changed.")
    return names


def compare(left, right):
    if left == right:
        return 0
    # Keep Debian's version ordering, including multi-digit patch versions.
    result = subprocess.run(["dpkg", "--compare-versions", left, "gt", right],
                            stdin=subprocess.DEVNULL, timeout=15)
    require(result.returncode in (0, 1), "Invalid Debian kernel version.")
    return -1 if result.returncode == 0 else 1


def complete(root, name):
    try:
        regular(root / "boot" / f"vmlinuz-{name}")
        initrd = regular(root / "boot" / f"initrd.img-{name}")
        modules = root / "usr/lib/modules" / name
        directory(modules)
        regular(modules / "modules.dep")
        contents = run("lsinitramfs", initrd)
    except (FileNotFoundError, Refused, subprocess.CalledProcessError):
        return False
    module = rf"(?:usr/)?lib/modules/{re.escape(name)}/kernel/fs/btrfs/btrfs\.ko(?:\.(?:xz|zst|gz))?"
    return any(re.fullmatch(module, line) for line in contents.splitlines())


def replace_menu(boot, contents):
    destination = boot / "blasto.cfg"
    if destination.exists() or destination.is_symlink():
        if regular(destination).read_bytes() == contents.encode():
            return
    temp = tempfile.NamedTemporaryFile(mode="w", dir=boot, prefix=".blasto-", delete=False)
    try:
        with temp:
            temp.write(contents)
            temp.flush()
            os.fchmod(temp.fileno(), 0o644)
            os.fsync(temp.fileno())
        os.replace(temp.name, destination)
        fd = os.open(boot, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def publish(root, uuid, arch, event, requested, running, *, policy=(ACTION,)):
    require(supported(requested, arch) and supported(running, arch),
            "Use a Debian kernel for this guest architecture.")
    for name in ("boot", "usr", "usr/lib", "usr/lib/modules"):
        directory(root / name)
    remove = event in ("prerm", "postrm")
    ready = []
    for image in (root / "boot").glob("vmlinuz-*"):
        name = image.name.removeprefix("vmlinuz-")
        if not supported(name, arch) or (remove and name == requested):
            continue
        if complete(root, name):
            ready.append(name)
    target = "ready" if requested in ready else "missing"
    if remove:
        target = "running" if requested == running else "excluded"
    outcome = run(*policy, event, str(len(ready)), target, "ready" if running in ready else "missing")
    require(outcome == "publish-menu", f"Boot menu unchanged ({outcome}). Check the kernel and initramfs.")
    ready.sort(key=cmp_to_key(compare))
    desktop = (root / "usr/bin/startlxqt").is_file()
    replace_menu(root / "boot", render(uuid, arch, ready, desktop=desktop))
    return ready


def installed(event, requested):
    root = Path("/")
    uuid = regular(root / "etc/blasto-root").read_text().strip()
    require(UUID.fullmatch(uuid), "Unexpected Blasto root identifier.")
    for path in ("/", "/boot", "/usr/lib/modules", "/etc"):
        fields = run("findmnt", "-nro", "FSTYPE,FSROOT,UUID", "-T", path).split()
        require(fields == ["btrfs", "/@root", uuid], f"Unexpected mount at {path}")
    arch = run("dpkg", "--print-architecture")
    return publish(root, uuid, arch, event, requested, os.uname().release)
