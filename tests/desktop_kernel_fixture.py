"""Measure the Desktop kernel recovery runner without touching a VM or host drive."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

import desktop_kernel_input
from desktop_restore_fixture import VM, media

EXTRA = {
    1: ["--gui"], 2: ["--owner"], 4: ["--recover"], 5: ["--desktop-recovery"],
    6: ["--boot-only"], 7: ["--usb-media"], 8: ["--storage", "nvme"],
    9: ["--network-test", "internet"], 10: ["--network-test", "isolated"],
    11: ["--fixture-apps"], 12: ["--fixture-outage"], 13: ["--install-docker"],
    14: ["--encrypt-home"], 15: ["--apt-recover"], 16: ["--efi-repair"],
    17: ["--docker-recover"], 18: ["--test-trial-link", "vibe"],
    19: ["--test-common-apps"], 20: ["--test-debian-upgrade"], 21: ["--test-product", "vibe"],
}
STAGES = ("install", "installed", "previous", "current", "recover", "restored")


def exercise(root, arch, case):
    profile = "core" if case == 3 else "desktop"
    args = ["install-vm.py", arch, "--profile", profile, "--kernel-recover", *EXTRA.get(case, [])]
    image, sidecar = media(root, arch, profile, b"" if case == 23 else b"test")
    if case in (22, 24):
        (image if case == 22 else sidecar).unlink()
    if case == 25:
        image.write_bytes(b"unexpected")
    if case in (26, 27):
        old = image if case == 26 else sidecar
        old.symlink_to(old.rename(old.with_name("alternate")))
    disk = root / "out" / f"installed-{profile}-{arch}" / "test.qcow2"
    if case == 28:
        disk.parent.mkdir()
        disk.write_bytes(b"untouched")

    cache = root / "out/cache" / f"recovery-{arch}"
    cache.mkdir(parents=True)
    name = f"  ./linux-image-6.12.117+deb13-{arch}_6.12.117-1_{arch}.deb\n"
    entry = "3" * 64 + name
    if case in (29, 30, 31):
        entry = {29: "", 30: entry * 2, 31: entry.replace("6.12.117", "6.12.118")}[case]
    (cache / "packages.sha256").write_text(entry)
    if case != 32:
        (cache / "apps.img").write_bytes(b"local")
    observed = []

    def record(cpu, edition, folder, stage, timeout, gui=False, apps=False, **opts):
        assert (cpu, edition, folder) == (arch, profile, disk.parent)
        assert opts["password"] and opts["kernel"] and opts["fresh"] and opts["network"] == "offline"
        assert opts.get("desktop_iso", False) == (profile == "desktop" and stage == "recover")
        assert not gui and not apps
        observed.append(stage)
        if case in (33, 34) and stage == ("current" if case == 33 else "restored"):
            # Even a different ISO with a matching, replacement checksum must be refused.
            media(root, arch, profile, b"changed")

    main = VM["main"]
    with (patch.dict(main.__globals__, ROOT=root, run=record), patch.object(sys, "argv", args),
          patch.object(subprocess, "run") as tool, redirect_stderr(io.StringIO())):
        try:
            main()
        except SystemExit as error:
            assert error.code == 2 and not observed and not tool.called
            return 0
        except (FileExistsError, ValueError):
            if case == 28:
                assert not observed and not tool.called and disk.read_bytes() == b"untouched"
            elif 29 <= case <= 32:
                assert not observed and not tool.called
            elif case in (33, 34):
                assert tuple(observed) == (STAGES[:4] if case == 33 else STAGES)
            else:
                raise
            return 0
    assert tuple(observed) == STAGES
    first, last = tool.call_args_list
    size = "8G"
    assert first.args[0] == ["qemu-img", "create", "-f", "qcow2", disk, size] and first.kwargs["check"]
    assert last.args[0] == ["qemu-img", "check", disk] and last.kwargs["check"]
    return 2 if profile == "core" else 1


def launch(root, arch, case):
    run = VM["run"]
    (root / "vars.fd").touch()
    phase = STAGES[case-35] if case in range(35, 41) else "recover"
    options = dict(kernel=True, password=b"fixture", desktop_iso=phase == "recover", network="offline")
    options.update({
        41: dict(network="isolated"), 42: dict(gui=True), 43: dict(password=None),
        44: dict(fresh=False), 45: dict(usb=True), 46: dict(controller="nvme"),
        47: dict(apt=True), 48: dict(efi=True), 49: dict(desktop_iso=False),
        50: dict(kvm=True), 51: dict(engine=True), 52: dict(download_test=True),
        53: dict(common_apps=True), 54: dict(pressure_restore=True), 55: dict(unlock=True),
    }.get(case, {}))
    if case in (56, 57):
        phase = "repair" if case == 56 else "previous"

    class Recorded(Exception):
        pass

    with (patch.dict(run.__globals__, ROOT=root),
          patch.object(subprocess, "Popen", side_effect=Recorded) as process):
        try:
            run(arch, "desktop", root, phase, 120, **options)
        except ValueError:
            assert not process.called
            return 0
        except Recorded:
            pass
    cmd = process.call_args.args[0]
    assert "-netdev" not in cmd and cmd[cmd.index("-nic") + 1] == "none"
    assert "virtio-gpu-pci" in cmd and cmd[cmd.index("-m") + 1] == "2560"
    needs_keys = arch == "arm64" and phase == "previous"
    assert ("usb-kbd,bus=keys.0" in cmd) == ("qemu-xhci,id=keys" in cmd) == needs_keys
    assert "virtio-keyboard-pci" in cmd
    drives = [cmd[i+1] for i, arg in enumerate(cmd) if arg == "-drive" and "if=pflash" not in cmd[i+1]]
    assert drives[0] == f"if=none,id=target,format=qcow2,file={root / 'test.qcow2'}"
    assert any(value.startswith("virtio-blk-pci,") and "serial=BLASTO-TARGET" in value for value in cmd)
    iso = root / "out" / f"desktop-{arch}" / f"blasto-desktop-{arch}.iso"
    disc = f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={iso}"
    media = root / "out/cache" / f"recovery-{arch}/apps.img"
    extra = []
    if phase == "installed":
        extra = [f"if=none,id=kernels,format=raw,readonly=on,file={media}"]
        assert "virtio-blk-pci,drive=kernels,serial=BLASTO-KERNEL" in cmd
    elif phase in ("install", "recover"):
        extra = [disc]
    assert drives[1:] == extra
    return 1


def menu(arch, case):
    current = f"Blasto OS | Linux 6.12.122+deb13-{arch}"
    old = current.replace("122", "117")
    title = "GNU GRUB 2.12"
    rows = {
        0: (title, current, old),
        1: (title, old, current),
        2: (title, current),
        3: (title, current, old.replace("Linux", "Graphics | Linux")),
        4: (title, current, old.replace("117", "116")),
        5: ("Welcome", current, old),
    }
    return int(desktop_kernel_input.menu_versions("\n".join(rows[case])) is not None)


def motion(path, arch, case):
    """Exercise the two-key sequence without sending a key to a real VM."""
    frame = path / "screen.ppm"
    first = "Blasto OS | Linux 6.12.122+deb13-" + arch
    second = first.replace("122", "117")
    menu_text = "\n".join(("GNU GRUB", first, second))
    if case == 22:
        menu_text = menu_text.replace("Blasto", "Debian")
    if case == 23:
        menu_text += "\n" + second
    if case == 24:
        menu_text = menu_text.replace("122", "117")
    if case == 25:
        menu_text = menu_text.replace("6.12", "6,12")
    if case == 26:
        menu_text = menu_text.replace("6.12", "6.13")

    basic = first.replace("Linux", "Basic graphics | Linux")
    if 28 <= case <= 41:
        third = {
            29: basic.replace("122", "117"),
            30: basic.replace("Basic graphics", "Recovery"),
            31: basic.replace("Basic graphics", "Graphics"),
            32: basic + "\n" + basic,
            33: basic.replace("Blasto", "Debian"),
            34: basic.replace("122", "123"),
            35: basic.replace("Linux", "Firmware"),
            36: basic + " | Linux 6.12.117",
            37: basic.replace("6.12", "6,12"),
        }.get(case, basic)
        menu_text += "\n" + third
        if case == 38:
            menu_text = "\n".join(("GNU GRUB", first, basic, second))
        if case == 39:
            menu_text = menu_text.replace(first, first.replace("Linux", "Basic | Linux"))

    def draw(index):
        header = b"P6\n96 96\n255\n"
        lines = [b"\0" * 288 for _ in range(96)]
        light = b"\x98" * 270 + b"\0" * 18
        lines[10] = lines[80] = light
        start = 16 + index * 12
        size = 12
        if case == 10:
            lines[10] = lines[0]
        elif case == 11:
            lines[12] = light
        elif case == 12:
            size = 7
        elif case == 13:
            size = 49
        elif case == 14:
            lines[8] = lines[9] = lines[7] = light
        elif case == 15:
            header = header.replace(b"P6", b"P3")
        elif case == 17 and index:
            start += 1
        elif case == 18 and index:
            lines[80], lines[75] = lines[75], lines[80]
        elif case == 19 and index:
            lines[38:50] = [light] * 12
        elif case == 27 and index:
            size = 11
        lines[start:start+size] = [light] * size
        content = header + b"".join(lines)
        frame.write_bytes(content[:-1] if case == 16 else content)

    keys = []
    elapsed = [0]

    def monitor(request):
        if request["execute"] == "send-key":
            key, = request["arguments"]["keys"]
            assert key["type"] == "qcode" and request["arguments"]["hold-time"] == 135
            keys.append(key["data"])
            return
        assert request["execute"] == "screendump"
        index = int(bool(keys))
        target = path / ("selected.ppm" if index else "boot.ppm")
        assert str(target) == request["arguments"]["filename"]
        index = {7: 0, 8: 1, 9: 2 if index else 0}.get(case, index)
        draw(index)
        target.write_bytes(frame.read_bytes())
        if case == 21 and keys:
            elapsed[0] = 10

    def recognize(*args, **kwargs):
        assert args[0][0] == "tesseract" and kwargs["check"] and kwargs["timeout"] == 8
        countdown = "\nThe highlighted entry starts automatically."
        observed = menu_text
        if keys and case == 40:
            observed = observed.rsplit("\n", 1)[0]
        if keys and case == 41:
            observed = observed.replace("122", "123")
        return subprocess.CompletedProcess(args[0], 0, observed + (countdown if not keys or case == 20 else ""))

    with (patch.object(subprocess, "run", recognize), patch.object(time, "monotonic", lambda: elapsed[0]),
          patch.object(time, "sleep", lambda duration: elapsed.__setitem__(0, elapsed[0] + duration))):
        try:
            desktop_kernel_input.select(monitor, path, 2)
        except RuntimeError:
            assert keys in ([], ["down"])
            return 0
    assert keys == ["down", "ret"]
    return 1


def measure(arch, case):
    with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        root = Path(tmp).resolve()
        if case < 35:
            return exercise(root, arch, case)
        return launch(root, arch, case)


def installed_menu(root, arch, case):
    """Run only the menu check from the guest script with a temporary config."""
    import bootmenu

    library = Path(bootmenu.__file__).resolve().parent
    path = root / "menu"
    uuid = "550e8400-e29b-41d4-a716-446655440000"
    newer, older = (f"6.12.{n}+deb13-{arch}" for n in (122, 117))
    names = [newer] if case in (42, 44) else [newer, older]
    desktop = case not in (44, 45)
    edition = "desktop" if desktop else "core"
    text = bootmenu.render(uuid, arch, names, desktop=desktop)
    if case == 46:
        text = bootmenu.render(uuid, arch, names)
    elif case == 47:
        edition = "core"
    elif case == 48:
        text = text.replace(" nomodeset", "")
    elif case == 49:
        text = text.replace("default=0", "default=1")
    elif case == 50:
        text = text.replace("Basic graphics", "Basic")
    elif case == 51:
        text = text.replace(uuid, uuid[:-1] + "1")
    elif case == 52:
        text = text.replace("\n", "\r\n")
    elif case == 53:
        names.reverse()
    elif case == 54:
        text = text.replace("menu v2", "menu v3")
    elif case == 55:
        text = text.replace("nomodeset", "nomodeset debug")
    path.write_bytes(text.encode("ascii"))
    script = Path(__file__).with_name("installed-kernel").read_text()
    before, body = script.split("<<'CHECK_MENU'\n")
    check, _ = body.split("\nCHECK_MENU\n")
    assert before.endswith('python3 -IBS - /usr/lib/blasto "$menu" "$uuid" "$arch" "$edition" "$(uname -r)" "$@" ')
    running = older if case == 43 else newer
    args = [sys.executable, "-IBS", "-", library, path, uuid, arch, edition, running, *names]
    result = subprocess.run(args, input=check.encode(), capture_output=True, timeout=10)
    if result.returncode:
        assert b"Unexpected installed kernel menu" in result.stderr or b"Refused:" in result.stderr, result.stderr
        return 0
    assert result.stdout == (b"BLASTO_BASIC_MENU_OK\n" if desktop else b"")
    return 1


def measure_menu(arch, case):
    if case < 6:
        return menu(arch, case)
    with TemporaryDirectory() as tmp:
        if case >= 42:
            return installed_menu(Path(tmp).resolve(), arch, case)
        return motion(Path(tmp).resolve(), arch, case)
