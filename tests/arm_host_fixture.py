"""Measure host and file checks on synthetic temporary inputs. Never launch a binary."""
from pathlib import Path
from tempfile import TemporaryDirectory

import arm_host


def measure(case, arch):
    if 31 <= case <= 40:
        import network_fixture
        phase = (29, 30, 31, 32, 33, 34, 35, 37, 29, 29)[case - 31]
        options = {39: ("tcg", "kvm"), 40: ("other",)}.get(case, ("tcg",))
        return int(network_fixture.connected(arch, phase, *options) == 2)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        header = bytearray(64)
        header[:7] = b"\x7fELF\x02\x01\x01"
        header[16:20] = b"\x02\0\xb7\0"
        for name in arm_host.TOOLS:
            (folder / (name + ".rs")).write_text(name)
            path = folder / (name + "-arm64")
            path.write_bytes(header)
            path.chmod(0o700)
        compiler = folder / "blasto"
        compiler.write_bytes(header)
        compiler.chmod(0o700)
        extra = folder / "other.rs"
        extra.write_text("other")
        source, exe = folder / "budget.rs", folder / "budget-arm64"
        if case == 25:
            source.write_bytes(b"x" * (1024 * 1024))
        expected = arm_host.generated(folder)
        if case == 6:
            expected = ""
        elif case == 7:
            expected = expected.upper()
        elif case == 8:
            source.unlink()
        elif case == 9:
            source.write_text("modified")
        elif case == 10:
            extra.write_text("ignored?")
        elif case == 11:
            (folder / "new.rs").write_text("extra")
        elif case == 12:
            source.write_bytes(b"")
        elif case in (13, 17):
            item = source if case == 13 else exe
            item.rename(folder / "actual")
            item.symlink_to("actual")
        elif case == 14:
            (folder / "bad name.rs").write_text("bad")
        elif case == 15:
            source.write_bytes(b"x" * (1024 * 1024 + 1))
        elif case == 16:
            exe.unlink()
        elif case == 18:
            exe.chmod(0o600)
        elif case == 19:
            exe.write_bytes(header[:20])
        elif 20 <= case <= 24:
            offset, value = ((4, 1), (5, 2), (16, 1), (18, 62), (16, 3))[case - 20]
            header[offset] = value
            exe.write_bytes(header)
        elif case == 26:
            compiler = None
        elif case == 27:
            header[18] = 62
            compiler.write_bytes(header)
        elif case == 28:
            compiler.write_bytes(b"#!/bin/sh\n")
        elif case == 29:
            (folder / "common-app.rs").unlink()
        elif case == 30:
            (folder / "common-app-arm64").unlink()
        elif 41 <= case <= 58:
            names = ("account-action", "engine-choice", "efi-action", "firmware-action",
                     "home-action", "storage-action", "kernel-action", "install", "recovery")
            suffix = ".rs" if case % 2 else "-arm64"
            (folder / (names[(case - 41) // 2] + suffix)).unlink()
        try:
            arm_host.check(folder, expected, compiler=compiler, system="Darwin" if case == 1 else "Linux",
                           machine="x86_64" if case == 2 else "aarch64", uid=0 if case == 3 else 1000,
                           euid={3: 0, 4: 1001}.get(case, 1000), prefix=["qemu-aarch64"] if case == 5 else [])
        except ValueError:
            return 0
        return 1


def launches(case, arch):
    # Synthetic Popen events exercise the observer without starting a process.
    root = Path("/test/build")
    observer = arm_host.Launches(root, arch)
    command = root / f"install-{arch}"
    other = "amd64" if arch == "arm64" else "arm64"
    binary = {1: "qemu-aarch64", 2: "/bin/sh", 3: root / f"install-{other}",
              4: command.name, 5: root / "sub" / command.name, 8: bytes(command)}.get(case, command)
    observer("open" if case == 6 else "subprocess.Popen", (binary, [command]))
    if case == 9:
        observer.begin()
    if case == 10:
        observer("subprocess.Popen", (root / f"recovery-{arch}",))
    try:
        observer.verify(("install", "recovery") if case in (7, 10) else ("install",))
    except ValueError:
        return 0
    return 1
