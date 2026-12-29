"""Check prerequisites for a private VM trial without launching a VM or vendor app."""
from dataclasses import dataclass
from pathlib import Path
import platform
import stat
import subprocess
import sys


PRODUCTS = {
    "parallels": ("Darwin", "Parallels Desktop"),
    "fusion": ("Darwin", "VMware Fusion"),
    "workstation": ("Windows", "VMware Workstation"),
    "hyper-v": ("Windows", "Hyper-V"),
}
SAMPLES = {"macos-15": ("Darwin", "arm64"), "macos-15-intel": ("Darwin", "amd64"),
           "windows-2022": ("Windows", "amd64")}
ACTIONS = {
    "host": "Choose a product for this operating system.",
    "cpu": "Confirm the native CPU before selecting an ISO.",
    "windows-arm": "The Windows host trials currently require x86-64. Windows on ARM remains unverified.",
    "app": "Check the application location. The usual installation path was missing or unreadable.",
    "virtualization": "Check virtualization support on this host. Keep host security settings intact.",
    "service": "Check the local Hyper-V management service and its PowerShell tools.",
    "access": "The local Hyper-V host could not be read. Check with the host administrator.",
    "manual": "Confirm the product version, license and guest settings in the VM test sheet.",
}


@dataclass(frozen=True)
class Report:
    product: str
    cpu: str
    support: str
    software: str
    action: str

    def line(self):
        return (f"{self.product} media={self.cpu} support={self.support} "
                f"software={self.software} next={self.action}")


def command(args, choices):
    """Keep arbitrary output, diagnostics and host details out of reports."""
    try:
        answer = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=20, check=True)
        value = answer.stdout.decode("ascii").removesuffix("\n").removesuffix("\r")
        if value in choices:
            return value
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    return "unknown"


def sysctl(name):
    return command(["/usr/sbin/sysctl", "-n", name], ("0", "1"))


def mac_cpu():
    # An x86-64 Python process can run under Rosetta on Apple silicon.
    machine = platform.machine()
    if machine not in ("arm64", "x86_64"):
        return "unknown"
    flags = ("", "0", "1")
    apple = command(["/usr/sbin/sysctl", "-in", "hw.optional.arm64"], flags)
    if apple == "1":
        return "arm64"
    if machine == "x86_64":
        translated = command(["/usr/sbin/sysctl", "-in", "sysctl.proc_translated"], flags)
        if translated == "1":
            return "arm64"
        # On Intel Macs the optional fields may be absent. A failed query
        # is different from a successful query for an absent field.
        if apple in ("", "0") and translated in ("", "0"):
            vendor = command(["/usr/sbin/sysctl", "-n", "machdep.cpu.vendor"], ("GenuineIntel",))
            if vendor == "GenuineIntel":
                return "amd64"
    return "unknown"


def windows_cpu():
    # Ask Windows for the native OS architecture, even from translated Python.
    import ctypes
    try:
        library = ctypes.WinDLL("kernel32", use_last_error=True)
        check = library.IsWow64Process2
        word = ctypes.c_ushort
        check.argtypes = [ctypes.c_void_p, ctypes.POINTER(word), ctypes.POINTER(word)]
        check.restype = ctypes.c_int
        process, native = word(), word()
        if check(ctypes.c_void_p(-1), ctypes.byref(process), ctypes.byref(native)):
            return {0x8664: "amd64", 0xaa64: "arm64"}.get(native.value, "unknown")
    except (OSError, AttributeError):
        pass
    return "unknown"


def marker(path):
    # A default path is a hint. Never open the candidate or follow a link.
    try:
        for part in [*reversed(path.parents), path]:
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                return False
            if part == path:
                return stat.S_ISREG(info.st_mode) and info.st_size > 0
            if not stat.S_ISDIR(info.st_mode):
                return False
    except OSError:
        pass
    return False


def system_folder():
    # Ask the OS directly. Ignore WINDIR, PATH and user-selected application roots.
    import ctypes
    try:
        buf = ctypes.create_unicode_buffer(260)
        length = ctypes.WinDLL("kernel32").GetSystemDirectoryW(buf, len(buf))
        if 0 < length < len(buf):
            directory = Path(buf.value)
            if directory.is_absolute() and len(directory.drive) == 2:
                return directory
    except (OSError, AttributeError):
        pass
    return None


def application(product):
    if product == "workstation":
        # Only check the two usual installation roots on the system drive.
        directory = system_folder()
        if directory:
            for folder in ("Program Files (x86)", "Program Files"):
                if marker(Path(directory.anchor) / folder / "VMware/VMware Workstation/vmware.exe"):
                    return "default-path"
    elif product in ("fusion", "parallels"):
        bundle = PRODUCTS[product][1] + ".app"
        if marker(Path("/Applications") / bundle / "Contents/Info.plist"):
            return "default-path"
    return "unconfirmed"


def workstation_support():
    # PF_VIRT_FIRMWARE_ENABLED can be clear on an active hypervisor.
    # A negative result is inconclusive. Never recommend changing host settings.
    import ctypes
    try:
        if ctypes.WinDLL("kernel32").IsProcessorFeaturePresent(21):
            return "reported"
    except (OSError, AttributeError):
        pass
    return "unconfirmed"


HYPER_V = r"""
$ErrorActionPreference = 'Stop'
$WarningPreference = 'SilentlyContinue'
$env:PSModulePath = "$PSHOME\Modules"
try {
    $svc = Get-Service -Name vmms
    if ($svc.Status -ne 'Running') { 'stopped'; exit 0 }
    Import-Module Hyper-V -ErrorAction Stop
    $null = Get-Command -Module Hyper-V -Name Get-VMHost -CommandType Cmdlet
} catch { 'unconfirmed'; exit 0 }
try {
    $local = Get-VMHost -ErrorAction Stop
    if ($null -eq $local) { 'unreadable' } else { 'local-host' }
} catch { 'unreadable' }
"""


def hyper_v():
    directory = system_folder()
    if not directory:
        return "unknown"
    exe = directory / "WindowsPowerShell/v1.0/powershell.exe"
    return command([str(exe), "-NonInteractive", "-NoProfile", "-Command", HYPER_V],
                   ("stopped", "unconfirmed", "unreadable", "local-host"))


def observe(product):
    system = platform.system()
    if product not in PRODUCTS:
        raise ValueError("Choose one VM product")
    if PRODUCTS[product][0] != system:
        return Report(product, "none", "unchecked", "unchecked", "host")
    cpu = mac_cpu() if system == "Darwin" else windows_cpu()
    if cpu not in ("amd64", "arm64"):
        return Report(product, "none", "unchecked", "unchecked", "cpu")
    if system == "Windows" and cpu != "amd64":
        return Report(product, "none", "unchecked", "unchecked", "windows-arm")
    if product == "hyper-v":
        service = hyper_v()
        action = {"local-host": "manual", "unreadable": "access"}.get(service, "service")
        return Report(product, cpu, "unchecked", service, action)
    if system == "Darwin":
        support = {"1": "reported", "0": "unavailable"}.get(sysctl("kern.hv_support"), "unconfirmed")
    else:
        support = workstation_support()
    app = application(product)
    action = "manual" if support == "reported" else "virtualization"
    return Report(product, cpu, support, app, "app" if app != "default-path" else action)


def main(args):
    if len(args) == 1 and args[0] in PRODUCTS:
        record = observe(args[0])
        print(record.line())
        print(ACTIONS[record.action])
        print("No VM was started. An installation and recovery test is still required.")
        return 0 if record.action == "manual" else 1
    if len(args) == 2 and args[0] == "--observe" and args[1] in SAMPLES:
        system, cpu = SAMPLES[args[1]]
        for name, (family, _) in PRODUCTS.items():
            if family == system:
                record = observe(name)
                if record.cpu != cpu:
                    raise ValueError("Runner architecture does not match the test")
                print(record.line())
        print("Observation only. No virtual machines were listed or started.")
        return 0
    raise ValueError("Choose parallels, fusion, workstation or hyper-v")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
