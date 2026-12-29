"""Measure host decisions with controlled native calls and local file markers."""
from contextlib import redirect_stdout
import ctypes
from io import StringIO
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import preview_host as host


CASES = (
    "m1", "fusion-arm", "intel", "fusion-intel", "rosetta", "translated", "translated-zero",
    "old-intel", "old-vendor", "arm-conflict", "bad-mac", "malformed-apple", "translation-timeout",
    "mac-error", "mac-vt-zero", "mac-vt-missing", "mac-vt-invalid", "mac-vt-timeout",
    "missing-parallels", "missing-fusion", "missing-both", "workstation", "other-root",
    "workstation-off", "workstation-missing", "workstation-unavailable", "hyper-v", "hyper-v-stopped",
    "hyper-v-absent", "hyper-v-denied", "hyper-v-error", "hyper-v-timeout", "hyper-v-output",
    "hyper-v-path", "windows-arm", "hyper-v-arm", "windows-error", "windows-32", "windows-api",
    "mac-on-pc", "pc-on-mac", "linux", "unknown", "extra", "sample-mac", "sample-intel",
    "sample-windows", "wrong-sample", "wrong-family", "unlisted-sample", "marker", "empty", "folder",
    "symlink", "parent-link", "missing", "reparse", "permission", "windows-exception", "binary-output",
)
PRIVATE = "TEST_PRIVATE_MACHINE"
STATES = {
    "host": 1, "cpu": 2, "windows-arm": 3, "app": 4, "virtualization": 6, "manual": 8,
    "service": 10, "access": 11,
}


def local_marker(case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Check only paths under the private test directory.
        folder = root / "Application"
        folder.mkdir()
        path = folder / "marker"
        if case == "reparse":
            info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
            with patch.object(Path, "lstat", return_value=info):
                result = host.marker(path)
        elif case == "permission":
            with patch.object(Path, "lstat", side_effect=PermissionError(PRIVATE)):
                result = host.marker(path)
        else:
            if case == "folder":
                path.mkdir()
            elif case == "symlink":
                other = root / "other"
                other.write_text(PRIVATE)
                path.symlink_to(other)
            elif case == "empty":
                path.touch()
            elif case != "missing":
                path.write_text(PRIVATE)
                if case == "parent-link":
                    (root / "redirect").symlink_to(folder)
                    path = root / "redirect/marker"
            result = host.marker(path)
        return 13 if result else 14


def native_cpu(case, handle, process, native):
    assert handle.value == ctypes.c_void_p(-1).value
    if case == "windows-exception":
        raise OSError(PRIVATE)
    if case == "windows-error":
        return 0
    code = {"windows-arm": 0xaa64, "hyper-v-arm": 0xaa64, "windows-32": 0x14c}.get(case, 0x8664)
    ctypes.cast(native, ctypes.POINTER(ctypes.c_ushort))[0] = code
    return 1


def simulate(case, family, machine, args):
    mac_intel = machine == "x86_64"
    settings = {
        "hw.optional.arm64": "0" if mac_intel else "1",
        "sysctl.proc_translated": "0",
        "machdep.cpu.vendor": "GenuineIntel",
        "kern.hv_support": "1",
    }
    if case in ("old-intel", "old-vendor"):
        settings.update({"hw.optional.arm64": "", "sysctl.proc_translated": ""})
    if case == "old-vendor":
        settings["machdep.cpu.vendor"] = PRIVATE
    if case in ("rosetta", "translated", "translated-zero"):
        settings["hw.optional.arm64"] = {"rosetta": "1", "translated": "", "translated-zero": "0"}[case]
        settings["sysctl.proc_translated"] = "1"
    if case == "arm-conflict":
        settings["hw.optional.arm64"] = "0"
    if case == "malformed-apple":
        settings["hw.optional.arm64"] = "0\n" + PRIVATE
    if case in ("mac-vt-zero", "missing-both"):
        settings["kern.hv_support"] = "0"
    if case == "mac-vt-invalid":
        settings["kern.hv_support"] = "1\n" + PRIVATE

    def command(argv, **opts):
        assert opts == {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
                        "stderr": subprocess.DEVNULL, "timeout": 20, "check": True}
        if family == "Darwin":
            assert argv[0] == "/usr/sbin/sysctl" and len(argv) == 3 and argv[1] in ("-in", "-n")
            key = argv[2]
            if (key == "kern.hv_support" and case == "mac-vt-timeout" or
                    key == "sysctl.proc_translated" and case == "translation-timeout"):
                raise subprocess.TimeoutExpired(argv, 20)
            if ((case == "mac-error" and key == "hw.optional.arm64") or
                    (case == "mac-vt-missing" and key == "kern.hv_support")):
                raise FileNotFoundError(PRIVATE)
            value = (settings[key] + "\n").encode()
        else:
            assert argv == ["/local/System32/WindowsPowerShell/v1.0/powershell.exe",
                            "-NonInteractive", "-NoProfile", "-Command", host.HYPER_V]
            assert "Get-VMHost -ErrorAction Stop" in argv[-1] and "Get-VM " not in argv[-1]
            if case == "hyper-v-timeout":
                raise subprocess.TimeoutExpired(argv, 20)
            if case == "hyper-v-error":
                raise subprocess.CalledProcessError(1, argv, output=b"local-host\n", stderr=PRIVATE)
            key = {"hyper-v-stopped": "stopped", "hyper-v-absent": "unconfirmed",
                   "sample-windows": "unconfirmed", "hyper-v-denied": "unreadable",
                   "hyper-v-output": "local-host\n" + PRIVATE}.get(case, "local-host")
            value = b"\xff" if case == "binary-output" else (key + "\r\n").encode()
        return SimpleNamespace(stdout=value)

    def marker(path):
        if family == "Darwin":
            assert str(path) in ("/Applications/Parallels Desktop.app/Contents/Info.plist",
                                 "/Applications/VMware Fusion.app/Contents/Info.plist")
        else:
            assert path.name == "vmware.exe" and "VMware Workstation" in str(path)
        if case == "other-root":
            return "(x86)" not in str(path)
        return case not in ("workstation-missing", "missing-parallels", "missing-fusion",
                            "missing-both", "sample-intel", "sample-windows")

    library = Mock()
    library.IsWow64Process2.side_effect = lambda *values: native_cpu(case, *values)
    if case == "windows-api":
        del library.IsWow64Process2
    library.IsProcessorFeaturePresent.return_value = int(case != "workstation-off")
    folder = None if case in ("workstation-unavailable", "hyper-v-path") else Path("/local/System32")
    output = StringIO()
    with (patch.object(host.platform, "system", return_value=family),
          patch.object(host.platform, "machine", return_value=machine),
          patch.object(host, "system_folder", return_value=folder) as directory,
          patch.object(ctypes, "WinDLL", create=True, return_value=library),
          patch.object(host.subprocess, "run", side_effect=command) as execute,
          patch.object(host, "marker", side_effect=marker) as present,
          patch.object(host, "observe", wraps=host.observe) as called,
          redirect_stdout(output)):
        try:
            code = host.main(args)
        except ValueError:
            assert PRIVATE not in output.getvalue()
            return 0
        lines = output.getvalue().splitlines()
        assert PRIVATE not in output.getvalue() and "/local" not in output.getvalue()
        if args[0] == "--observe":
            assert code == 0 and called.call_count == 2 and len(lines) == 3
            assert lines[-1].startswith("Observation only.") and "No virtual machines" in lines[-1]
            assert [line.split()[0] for line in lines[:2]] == (
                ["parallels", "fusion"] if family == "Darwin" else ["workstation", "hyper-v"])
            labels = {line.split()[1] for line in lines[:2]}
            assert len(labels) == 1
            return {"media=amd64": 15, "media=arm64": 16}[labels.pop()]
        assert len(lines) == 3 and called.call_count == 1
        product, cpu, support, app, action = lines[0].split()
        assert product == args[0] and "No VM was started" in lines[2]
        state = action.removeprefix("next=")
        assert lines[1] == host.ACTIONS[state] and code == int(state != "manual")
        if state in ("cpu", "windows-arm", "host"):
            assert not directory.called and not present.called and cpu == "media=none"
            assert not execute.called or family == "Darwin"
            return STATES[state]
        if product == "hyper-v":
            assert cpu == "media=amd64" and support == "support=unchecked" and not present.called
            if state == "manual":
                assert app == "software=local-host"
                return 12
            return STATES[state]
        if product == "workstation":
            assert not execute.called
            library.IsProcessorFeaturePresent.assert_called_once_with(21)
        if case == "missing-both":
            assert support == "support=unavailable" and app == "software=unconfirmed"
        if state == "manual":
            assert support == "support=reported" and app == "software=default-path"
        assert cpu in ("media=amd64", "media=arm64")
        return STATES[state] + (cpu == "media=arm64")


def measure(index):
    case = CASES[index]
    if case in ("marker", "empty", "folder", "symlink", "parent-link", "missing", "reparse", "permission"):
        return local_marker(case)
    family, machine = "Darwin", "arm64"
    if case in ("intel", "fusion-intel", "rosetta", "translated", "translated-zero", "old-intel",
                "old-vendor", "malformed-apple", "translation-timeout", "mac-error", "mac-vt-missing",
                "missing-fusion", "sample-intel"):
        machine = "x86_64"
    if case == "bad-mac":
        machine = "unknown"
    names = {"mac-on-pc": "parallels", "pc-on-mac": "workstation", "linux": "fusion",
             "unknown": "other", "missing-fusion": "fusion"}
    if case.startswith(("windows-", "hyper-v", "workstation")) or case in (
            "sample-windows", "wrong-family", "mac-on-pc", "other-root", "binary-output"):
        family, machine = "Windows", "AMD64"
    if case == "linux":
        family = "Linux"
    if case.startswith("hyper-v") or case == "binary-output":
        product = "hyper-v"
    elif case.startswith("fusion"):
        product = "fusion"
    else:
        product = names.get(case, "workstation" if family == "Windows" else "parallels")
    sample = {"sample-mac": "macos-15", "sample-intel": "macos-15-intel",
              "sample-windows": "windows-2022", "wrong-sample": "macos-15-intel",
              "wrong-family": "macos-15", "unlisted-sample": "other"}
    args = ["--observe", sample[case]] if case in sample else [product]
    if case == "extra":
        args.append(PRIVATE)
    return simulate(case, family, machine, args)
