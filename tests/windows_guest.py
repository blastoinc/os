"""Offline test for a single, freshly generated dual-boot fixture."""
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
import socket
import struct
import subprocess

import windows_power

VM = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))
FAIL = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
CHALLENGE = rb"(?:^|[\r\n])(INSTALL vda [0-9a-f]{8})\r?\n"
KEY = rb"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"


def boot_order(folder, *, registered=True):
    from virt.firmware.varstore import edk2
    variables = edk2.Edk2VarStore(str(folder / "vars.fd")).get_varlist()
    order = [v for (v,) in struct.iter_unpack("<H", variables["BootOrder"].data)]
    if not order or order[0] != (0x100 if registered else 0x21) or order.count(0x21) != 1:
        raise AssertionError("Unexpected default or missing Windows option")
    if ("Boot0100" in variables) != registered:
        raise AssertionError("Unexpected chooser registration")
    return variables["Boot0021"].data


def audit(folder, low, high, *, pristine=False):
    disk = folder / "test.qcow2"
    subprocess.run(["qemu-img", "check", "-f", "qcow2", disk], check=True, stdout=subprocess.DEVNULL)
    info = json.loads(subprocess.check_output(["qemu-img", "map", "--output=json", "-f", "qcow2", disk]))
    changed = windows_power.written_ranges(info)
    if pristine:
        if changed:
            raise AssertionError("The observation layer received unexpected writes")
        print("Test disk has no new writes in the observation layer", flush=True)
        return
    if any(start < low or start + size > high for start, size in changed):
        raise AssertionError("A write landed outside the Blasto reservation")
    if not changed:
        raise AssertionError("No installed system on the test disk")
    print("Every changed disk cluster is inside the two Blasto partitions", flush=True)


def auth(console, password):
    console.wait(rb"Local password for blasto .*: ")
    console.send(password)
    console.wait(b"Repeat the local password: ")
    console.send(password)


def unchanged(console):
    console.send(b"awk '$3 == \"vda\" { seen++; writes += $10 + $17 } "
                 b"END { exit seen != 1 || writes != 0 }' /proc/diskstats && "
                 b"printf 'BLASTO_%s_CLEAN\\n' TARGET" + FAIL)
    console.wait(b"BLASTO_TARGET_CLEAN")


def ntfs_refusal(console, phase):
    reason = (b"The NTFS length disagrees with the Windows partition" if phase == "stale"
              else b"The Windows backup boot sector is missing or different")
    for args in (b" --preview", b""):
        console.send(b"blasto-install" + args + b" </dev/null; test $? = 1 && "
                     b"printf 'BLASTO_%s_STOPPED\\n' NTFS" + FAIL)
        console.wait(reason)
        console.wait(b"BLASTO_NTFS_STOPPED")
        unchanged(console)
    print("Rejected NTFS", phase, "in preview and setup with zero writes", flush=True)


def check_consent(console, password, code):
    console.send(b'report=$(blasto-guest) && grep -qF "[windows] Run blasto-install --preview" <<<"$report" && '
                 b'grep -qF "Windows reservation and host compatibility remain unverified." <<<"$report" && '
                 b'! grep -qi "blank" <<<"$report" && printf \'BLASTO_%s_HINT\\n\' DUAL' + FAIL)
    console.wait(b"BLASTO_DUAL_HINT")
    unchanged(console)
    console.send(b"blasto-install --preview && printf 'BLASTO_%s_PREVIEW\\n' DUAL" + FAIL)
    console.wait(b"INSTALL ALONGSIDE WINDOWS")
    console.wait(b"Format only /dev/vda5")
    console.wait(b"BLASTO_DUAL_PREVIEW")
    console.send(b"blasto-install" + FAIL)
    console.wait(CHALLENGE)
    console.send(b"")
    console.wait(b"Cancelled. No changes made.")
    console.send(b"blasto-install && printf 'BLASTO_%s_FAILED\\n' TEST")
    challenge = console.wait(CHALLENGE).group(1)
    incorrect = ("0" if code[0] != "0" else "1") + code[1:]
    console.send(challenge + b" " + incorrect.encode())
    auth(console, password)
    console.wait(b"Dual boot refused")
    unchanged(console)
    print("Preview, cancel and wrong Windows code made zero disk writes", flush=True)


def submit(console, password, code, *, refuse=False):
    console.send(b"blasto-install" + (b" && printf 'BLASTO_%s_FAILED\\n' TEST" if refuse else FAIL))
    console.send(console.wait(CHALLENGE).group(1) + b" " + code.encode())
    auth(console, password)
    console.wait(b"Checking every block of both")
    print("Checking the dedicated partitions", flush=True)


def setup(console, password, code):
    submit(console, password, code)
    console.wait(b"Creating filesystems only inside")
    print("Copying the OS", flush=True)
    key = console.wait(rb"Read-only checkpoint (" + KEY + rb")").group(1)
    console.wait(b"wait 10 seconds for Windows")
    print("Checkpoint and firmware registration completed", flush=True)
    return key


def recover(console, key):
    console.send(b"blasto-install --checkpoints" + FAIL)
    console.wait(key + rb"  [0-9]")
    console.send(b"blasto-install --restore " + key + FAIL)
    reply = console.wait(rb"(?:^|[\r\n])(RESTORE [0-9a-f-]{36} " + key + rb")\r?\n")
    console.send(reply.group(1))
    console.wait(rb"previous root is retained as @failed-")
    console.wait(b"eject the ISO and verify the restored system")


def guest(console, password, restored):
    VM["authenticate"](console, password, FAIL)
    VM["require_clean_packages"](console, FAIL)
    sentinel = (b"test ! -e /etc/blasto-marker && test -e ~/keep" if restored else
                b"sudo -n touch /etc/blasto-marker && touch ~/keep")
    console.send(b'test -f /etc/growroot-disabled && test -f /etc/cloud/cloud-init.disabled && '
                 b'test "$(findmnt -nro FSTYPE,FSROOT -M /)" = "btrfs /@root" && '
                 b'test "$(findmnt -nro SOURCE -M /boot/efi)" = /dev/vda5 && '
                 b'test "$(findmnt -nro FSROOT -M /home)" = /@home && '
                 b'sudo -n test -s /boot/efi/EFI/Blasto/chooser.efi && '
                 b'test ! -e /usr/lib/blasto-live && test ! -e /usr/bin/blasto-install && '
                 b'test ! -e /etc/sudoers.d/blasto-live && ' +
                 sentinel + b" && printf 'BLASTO_%s_OK\\n' SYSTEM" + FAIL)
    console.wait(b"BLASTO_SYSTEM_OK")


def show_desktop(console, parent, folder, phase, password):
    with VM["monitor"](parent) as execute:
        VM["desktop_login"](console, execute, password, FAIL, folder / (phase + ".ppm"), None)


def exercise(arch, profile, folder, phase, password, code, key=None, timeout=3600):
    if (arch not in ("arm64", "amd64") or profile not in ("core", "desktop") or
            phase not in windows_power.PHASES + ("stale", "missing", "setup", "recover", "windows", "installed", "restored")):
        raise ValueError("Choose a defined phase of the synthetic Windows test")
    parent, channel = socket.socketpair()
    live = phase in ("stale", "missing", "setup", "recover", "occupied", "interrupt", "retry")
    print(arch, phase, flush=True)
    with parent, channel, BytesIO() as private:
        if live:
            from windows_image import boot_media
            boot_media(arch, folder)
        proc = VM["launch"](arch, profile, folder, live, channel, windows=True)
        channel.close()
        try:
            console = VM["Serial"](proc, private, timeout)
            if not live:
                if phase != "original":
                    # This phrase is the menu item, distinct from our firmware entry.
                    console.wait(rb"Blasto OS(?: +)?(?:\x1b\[|\r|\n|\|)")
                if phase in ("windows", "original"):
                    console.wait(b"Hello World!")
                    print("Default choice reached the Windows-path EFI test program", flush=True)
                    # No OS has started. Exit from the test EFI application.
                    with VM["monitor"](parent) as execute:
                        execute({"execute": "quit"})
                else:
                    proc.stdin.write(b"\x1b[B\r")
                    proc.stdin.flush()
                    VM["sign_in"](console, password)
            if phase not in ("windows", "original"):
                console.wait(b"BLASTO_CONSOLE_READY")
                console.send(b"stty -echo && export TERM=dumb && printf 'BLASTO_%s_READY\\n' PRIVATE" + FAIL)
                console.wait(b"BLASTO_PRIVATE_READY")
                desktop = profile == "desktop"
                if phase == "interrupt":
                    if desktop:
                        VM["graphical_install"](console, parent, folder, FAIL, False, password, False,
                                                windows_code=code, interrupt_windows=True)
                    else:
                        submit(console, password, code)
                        console.wait(windows_power.COPY)
                        with VM["monitor"](parent) as execute:
                            windows_power.cut(execute)
                elif phase in ("stale", "missing"):
                    ntfs_refusal(console, phase)
                    if desktop:
                        VM["desktop_ready"](console, FAIL)
                        VM["poweroff"](parent, None, proc.stdin)
                elif phase in ("occupied", "retry"):
                    submit(console, password, code, refuse=True)
                    console.wait(rb"Dual boot refused \(preserve-existing\)")
                    unchanged(console)
                    if desktop:
                        VM["desktop_ready"](console, FAIL)
                        VM["poweroff"](parent, None, proc.stdin)
                elif phase == "setup":
                    check_consent(console, password, code)
                    if desktop:
                        VM["graphical_install"](console, parent, folder, FAIL, False, password, False,
                                                windows_code=code)
                        key = (folder / "checkpoint").read_bytes()
                        console.send(b"DISPLAY=:0 lxqt-leave --shutdown")
                    else:
                        key = setup(console, password, code)
                elif phase == "recover":
                    recover(console, key)
                    if desktop:
                        VM["desktop_ready"](console, FAIL)
                        VM["poweroff"](parent, None, proc.stdin)
                else:
                    guest(console, password, phase == "restored")
                    if desktop:
                        show_desktop(console, parent, folder, phase, password)
                if not desktop and phase != "interrupt":
                    VM["poweroff"](parent)
            console.wait()
            if proc.wait(timeout=30):
                raise RuntimeError("Emulator failed")
            if phase == "interrupt":
                if not windows_power.interrupted(private.getvalue(), profile):
                    raise RuntimeError("Missing or inconsistent system copy evidence")
                print("Cut power during the system copy", flush=True)
            if password in private.getvalue():
                raise RuntimeError("Console input was echoed")
            return key
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            proc.stdin.close()
            proc.stdout.close()
            (folder / (phase + ".log")).write_bytes(private.getvalue().replace(password, b"[redacted]"))
