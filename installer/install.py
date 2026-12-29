"""Offline installation onto the single blank virtual disk chosen in the live UI."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from bootmenu import HOOKS, publish
from checkpoints import (HOME_INPUT, HOME_MOUNT, HOME_UNIT, KERNEL, Store, SUBVOLUMES, UUID,
                         boot_files, crypttab, require, run)
import debian_efi
from efi_file import publish as publish_loader
import owner
import home_setup
from products import apply
import delivery
from target import LIVE, detect, verified_disk

PAYLOAD = Path("/usr/lib/blasto-live/installed")
REQUIRED = ("usr/sbin/blasto-checkpoint", "usr/lib/blasto/checkpoints.py",
            "usr/lib/blasto/snapshot", "usr/lib/blasto/transaction",
            "etc/apt/apt.conf.d/10blasto-checkpoint", "usr/lib/blasto/bootmenu.py",
            "usr/lib/blasto/kernel-action", *HOOKS)


def installed_files(mode):
    if mode == "preview":
        return REQUIRED
    require(mode == "owner", "Choose a local owner or preview account.")
    common = ("usr/bin/blasto-apps", "usr/lib/blasto/common_apps.py", "usr/lib/blasto/common-app",
              "usr/lib/blasto/install-common", "usr/lib/blasto/common.list")
    if (LIVE / "base/usr/bin/startlxqt").is_file():
        return (*REQUIRED, *common, "usr/lib/blasto/common_gui.py", "usr/lib/blasto/common_desktop.py",
                "usr/local/share/applications/blasto-apps.desktop", "etc/xdg/autostart/blasto-welcome.desktop")
    return (*REQUIRED, *common, "etc/profile.d/blasto-apps.sh")


@contextmanager
def mounted(device, path, options):
    path.mkdir(exist_ok=True, parents=True)
    run("mount", "-o", options, device, path)
    try:
        yield path
    finally:
        run("umount", path)


def copy_system(top):
    root = top / "@root"
    # Never copy the running overlay. Copy only from the immutable lower system.
    exclude = (
        "home/*", "root/*", "etc/machine-id", "var/lib/dbus/machine-id",
        "var/lib/cloud/*", "etc/ssh/ssh_host_*", "var/lib/systemd/random-seed",
        "var/lib/systemd/timesync/clock", "var/lib/systemd/network/*",
        "var/lib/NetworkManager/*", "var/log/*", "tmp/*", "var/tmp/*", "var/lib/dhcp/*",
        "var/lib/docker/*", "var/lib/containerd/*", "boot/efi/*", "var/cache/apt/archives/*.deb",
        "var/lib/apt/lists/*", "etc/netplan/50-cloud-init.yaml")
    create = ["tar", "-C", LIVE / "base", "--one-file-system", "--xattrs", "--acls",
              "--numeric-owner", *("--exclude=./" + item for item in exclude), "-cpf", "-", "."]
    with subprocess.Popen(create, stdout=subprocess.PIPE) as source:
        try:
            subprocess.run(["tar", "-C", root, "--xattrs", "--xattrs-include=*", "--acls",
                            "--numeric-owner", "-xpf", "-"], stdin=source.stdout, check=True)
        finally:
            source.stdout.close()
        require(source.wait() == 0, "The installation media could not be copied completely.")
    (root / "etc/machine-id").write_text("")
    (root / "var/lib/dbus").mkdir(parents=True, exist_ok=True)
    (root / "var/lib/dbus/machine-id").symlink_to("/etc/machine-id")
    (root / "etc/cloud/cloud-init.disabled").touch()
    # A generic VM must work even when the NIC address changes.
    netplan = root / "etc/netplan/90-blasto.yaml"
    if not netplan.exists():
        netplan.write_text("network:\n  version: 2\n  ethernets:\n    ethernet:\n"
                           "      match: {name: 'e*'}\n      dhcp4: true\n")
        netplan.chmod(0o600)


def populate_home(root, volume):
    home = volume / "@home/blasto"
    home.mkdir(mode=0o750)
    run("cp", "-a", root / "etc/skel/.", home.parent / "skeleton")
    for path in (home.parent / "skeleton").iterdir():
        path.rename(home / path.name)
    (home.parent / "skeleton").rmdir()
    for part in ("lxqt", "pcmanfm-qt"):
        config = LIVE / "base/home/blasto/.config" / part
        if config.is_dir():
            shutil.copytree(config, home / ".config" / part)
    run("chown", "-R", "blasto:blasto", home)


def layout(top, uuid, esp_uuid, protected=None):
    root = top / "@root"
    require(UUID.fullmatch(uuid) and len(esp_uuid) == 9, "Invalid filesystem identifiers")
    mounts = {"@root": "/", "@home": "/home", "@log": "/var/log",
              "@docker": "/var/lib/docker", "@containerd": "/var/lib/containerd"}
    entries = []
    for subvol, path in mounts.items():
        (root / path.lstrip("/")).mkdir(exist_ok=True, parents=True)
        if protected and subvol == "@home":
            # Without the encrypted mount, never fall back to a writable home.
            (root / "home").chmod(0)
            (top / "@home").chmod(0)
            entries.append(HOME_MOUNT)
        else:
            entries.append(f"UUID={uuid} {path} btrfs defaults,subvol={subvol},compress=zstd:1 0 0")
    (root / "boot/efi").mkdir(exist_ok=True, parents=True)
    entries.append(f"UUID={esp_uuid} /boot/efi vfat umask=0077 0 2")
    (root / "etc/fstab").write_text("\n".join(entries) + "\n")
    (top / ".blasto-layout").write_text(f"btrfs-root-v1 {uuid}\n")
    (root / "etc/blasto-root").write_text(uuid + "\n")
    if protected:
        luks, home = protected
        require(UUID.fullmatch(home) and len({uuid, luks, home}) == 3, "Invalid home identifiers.")
        (root / "etc/crypttab").write_text(crypttab(luks))
        unit = root / HOME_UNIT
        unit.parent.mkdir(parents=True, exist_ok=True)
        with unit.open("x") as stream:
            stream.write(HOME_INPUT)
        for file in (top / ".blasto-home", root / "etc/blasto-home"):
            with file.open("x") as stream:
                stream.write(f"{luks} {home}\n")


EFI = {"amd64": ("x86_64-efi", "BOOTX64.EFI"), "arm64": ("arm64-efi", "BOOTAA64.EFI")}


def build_loader(output, uuid, arch, *, windows_fat=None):
    require(arch in EFI and UUID.fullmatch(uuid), "Unexpected EFI target")
    target, _ = EFI[arch]
    with tempfile.TemporaryDirectory(dir="/run") as folder:
        config = Path(folder) / "grub.cfg"
        modules = "normal linux btrfs search search_fs_uuid part_gpt configfile"
        if windows_fat is None:
            config.write_text(f"search --no-floppy --fs-uuid --set=root {uuid}\n"
                              "configfile /@root/boot/blasto.cfg\n")
        else:
            from windows_uefi import menu
            config.write_text(menu(uuid, windows_fat))
            modules += " chain fat"
        run("grub-mkstandalone", "-O", target, "--locales=", "--fonts=", "--themes=",
            f"--modules={modules}",
            "-o", output, f"boot/grub/grub.cfg={config}")
    require(output.stat().st_size > 0, "Missing EFI fallback loader")


def finish(view, top, work, efi, uuid, kernel, arch, progress, *, windows_fat=None, pair=None):
    """Keep the fallback path absent until the initial checkpoint is durable."""
    require(KERNEL.fullmatch(kernel) and UUID.fullmatch(uuid) and arch in EFI, "Unexpected boot parameters")
    view.check()
    progress("Preparing the boot menu and UEFI loader")
    root = top / "@root"
    publish(root, uuid, arch, "setup", kernel, kernel)
    # Build in the live system. The new FAT partition stays unmounted.
    if pair is None:
        source = work / EFI[arch][1]
        build_loader(source, uuid, arch, windows_fat=windows_fat)
        sources = [source]
    else:
        require(windows_fat is None, "The EFI test requires a blank target.")
        sources = pair.stage(work, uuid, arch)
    view.check()
    progress("Creating the first read-only checkpoint")
    store = Store(top)
    require(store.uuid == uuid, "Unexpected system filesystem.")
    key = store.create(kernel, 128)
    source_root, manifest = store.verify(key)
    if windows_fat is not None:
        from windows_install import protected
        protected(source_root)
        protected(root)
    require(manifest["kernel"] == kernel and boot_files(root, kernel) == manifest["files"],
            "The installed boot files changed after the first checkpoint.")
    run("sync", "-f", top)
    view.check()
    progress("Installing the verified system's UEFI bootloader")
    with mounted(efi, work / "efi", "nodev,nosuid,noexec,umask=0077") as esp:
        destination = esp / ("EFI/BOOT" if windows_fat is None else "EFI/Blasto")
        destination.mkdir(parents=True)
        for source in sources:
            view.check()
            publish_loader(source, destination / (source.name if windows_fat is None else "chooser.efi"))
        run("sync", "-f", esp)
    view.check()
    return key


def preflight():
    for program in ("btrfs", "mkfs.btrfs", "mkfs.fat", "sfdisk", "grub-mkstandalone",
                    "chpasswd", "usermod", "blockdev", "tar", "lsinitramfs", "udevadm", "mount", "umount", "blkid", "cmp"):
        require(shutil.which(program), f"Missing installer prerequisite: {program}")
    for name in installed_files("owner"):
        require((PAYLOAD / name).is_file(), f"Missing target component {name}")
    kernel = os.uname().release
    arch = run("dpkg", "--print-architecture")
    require(arch in ("amd64", "arm64") and KERNEL.fullmatch(kernel), "Unsupported kernel")
    initrd = LIVE / f"base/boot/initrd.img-{kernel}"
    require(initrd.is_file() and (LIVE / f"base/boot/vmlinuz-{kernel}").is_file(),
            "Missing a matching kernel or initramfs.")
    require("/btrfs.ko" in run("lsinitramfs", initrd), "The initramfs lacks a Btrfs driver.")
    return kernel, arch


def install(confirmation, progress, actions, trial, account, docker=False, secure=None, *, development=False):
    kernel, arch = preflight()
    pair = debian_efi.prepare(arch)
    disk = detect()
    require(confirmation == disk.confirmation, "The disk selection changed.")
    with delivery.confirmed(actions, trial, disk, arch, docker, account.mode, progress,
                            encrypted=secure is not None, development=development) as plan:
        if secure:
            require(secure.system_mib == plan.system_mib and secure.password and account.mode == "owner",
                    "Review the encrypted home choices again.")
            home_setup.preflight()
        progress("Checking every block of the virtual disk")
        with verified_disk(disk, confirmation, progress) as view:
            return initialize(view, kernel, arch, progress, plan, account, secure, pair=pair)


def partition_table(secure):
    header = ("label: gpt\n"
              "start=2048, size=262144, type=U, name=BLASTO-EFI\n")
    if secure:
        return (header + f"size={secure.system_mib * 2048}, type=L, name=BLASTO-SYSTEM\n"
                "type=CA7D7CCB-63ED-4C53-861C-1742536059CC, name=BLASTO-HOME\n")
    return header + "type=L, name=BLASTO-SYSTEM\n"


def initialize(view, kernel, arch, progress, plan, account, secure=None, *, pair=None):
    progress("Creating the EFI partition and Btrfs filesystem")
    table = partition_table(secure)
    view.check()
    subprocess.run(["sfdisk", "--lock=yes", "--no-tell-kernel", view.path], input=table, text=True,
                   stdout=subprocess.DEVNULL, check=True)
    view.check()
    run("blockdev", "--rereadpt", view.path)
    run("udevadm", "settle", "--timeout=30")
    efi, system = view.part(1), view.part(2)
    for part in (efi, system):
        require(part.is_block_device() and run("lsblk", "-ndo", "PKNAME", part) == view.path.name,
                "Missing or unexpected virtual partition")
    return populate(view, efi, system, kernel, arch, progress, plan, account, secure=secure, pair=pair)


def populate(view, efi, system, kernel, arch, progress, plan, account, *, windows=None, secure=None, pair=None):
    """Populate a verified target. Only fresh disks can have a separate encrypted home."""
    require(windows is None or pair is None, "Never mix a Windows installation and the EFI test.")
    require(windows is None or secure is None, "Encrypted home requires a blank virtual disk.")
    view.check()
    run("mkfs.fat", "-F", "32", "-n", "BLASTO_EFI", efi)
    view.check()
    run("mkfs.btrfs", "-q", *(["-K"] if windows else []), "-L", "BLASTO_SYSTEM", system)
    run("udevadm", "settle", "--timeout=30")
    view.check()
    esp_uuid, uuid = [run("blkid", "-p", "-s", "UUID", "-o", "value", dev) for dev in (efi, system)]
    view.check()
    with tempfile.TemporaryDirectory(dir="/run") as work:
        with mounted(system, Path(work) / "top", "subvolid=5,compress=zstd:1,nodev,nosuid") as top:
            for name in SUBVOLUMES:
                run("btrfs", "subvolume", "create", top / name)
            (top / "@snapshots").chmod(0o700)
            progress("Copying Debian and the Blasto tools from the read-only image")
            copy_system(top)
            if secure:
                progress("Creating and checking the encrypted home partition")
                with home_setup.unlock(view, secure) as (mapper, luks, home):
                    with mounted(mapper, Path(work) / "data",
                                 "subvolid=5,compress=zstd:1,nodev,nosuid,noexec") as volume:
                        run("btrfs", "subvolume", "create", volume / "@home")
                        populate_home(top / "@root", volume)
                        run("sync", "-f", volume)
                layout(top, uuid, esp_uuid, (luks, home))
            else:
                populate_home(top / "@root", top)
                layout(top, uuid, esp_uuid)
            if windows:
                require(esp_uuid != windows.fat, "The boot filesystem IDs collide.")
                from windows_install import protect
                protect(top / "@root")
                (top / ".blasto-windows").write_text(f"{windows.layout.code} {uuid} {esp_uuid}\n")
            apply(top / "@root", plan, progress)
            delivery.install_followup(top / "@root", plan)
            progress("Configuring local sign-in")
            owner.configure(top / "@root", account, arch)
            # This is the complete allowlist for the installed system. Never copy
            # the live service, its passwordless rule or the active overlay.
            for name in installed_files(account.mode):
                run("install", "-D", "-m", "755" if os.access(PAYLOAD / name, os.X_OK) else "644",
                    PAYLOAD / name, top / "@root" / name)
            return finish(view, top, Path(work), efi, uuid, kernel, arch, progress,
                          windows_fat=windows.fat if windows else None, pair=pair)
