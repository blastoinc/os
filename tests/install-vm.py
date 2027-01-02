#!/usr/bin/env python3
"""Install from an ISO into a new test image, eject the ISO and boot that image."""
import argparse
import base64
from contextlib import ExitStack, contextmanager
import gzip
from io import BytesIO
import json
import fcntl
import os
from pathlib import Path
import re
import secrets
import selectors
import shutil
import socket
import subprocess
import time

from boot import confirm_kvm, poweroff
import guest_network
import install_usb
import first_use
import live_kvm
import nested_kvm
import online_upgrade
import encrypted_home
import common_guest
import desktop_frame
import desktop_poweroff
import desktop_restore
import link_browser
import storage
import docker_recovery
import reduced_memory

ROOT = Path(__file__).resolve().parents[1]
SHARE = Path(os.getenv("QEMU_SHARE", "/usr/share"))


def launch(arch, profile, folder, live, channel, *, kvm=False, swap=False, kernel_media=False, network=None,
           docker_media=False, controller=None, product_server=None, restore_disk=None, windows=False, usb=False,
           desktop_disk=False, reduced=False, desktop_kvm=False, nested_boot=False, tool_digest=None,
           firmware_keyboard=False, enrolled=False, calculator=None):
    if enrolled and (arch not in ("amd64", "arm64") or profile not in ("core", "desktop")
                     or controller != "nvme" or network != ["-nic", "none"]
                     or desktop_disk != (profile == "desktop") or product_server is not None
                     or restore_disk is not None or tool_digest is not None
                     or any((kvm, swap, kernel_media, docker_media, windows, usb, reduced, desktop_kvm,
                             nested_boot, firmware_keyboard))):
        raise ValueError("Enrolled firmware needs the offline NVMe test without other devices")
    if firmware_keyboard and (profile != "desktop" or live or arch != "arm64" or
                              network != ["-nic", "none"] or controller or tool_digest is not None
                              or any((swap, kernel_media, docker_media, usb, windows, desktop_disk, reduced,
                                      kvm, desktop_kvm, nested_boot, product_server, restore_disk))):
        raise ValueError("The firmware keyboard belongs to an offline installed ARM64 Desktop guest")
    if tool_digest is not None:
        if (live or profile != "core" or network != ["-nic", "none"] or controller is not None
                or product_server is not None or restore_disk is not None or
                any((swap, kernel_media, docker_media, usb, windows, desktop_disk, reduced, kvm, desktop_kvm,
                     nested_boot))):
            raise ValueError("Attach the test publisher only to an isolated installed Core guest")
    if nested_boot and (live or not desktop_kvm):
        raise ValueError("The nested ISO needs an offline installed KVM desktop.")
    if kvm or desktop_kvm:
        edition = "desktop" if desktop_kvm else "core"
        if ((kvm and desktop_kvm) or profile != edition or network != ["-nic", "none"] or
                controller is not None or swap or usb or
                windows or kernel_media or docker_media or product_server is not None or
                restore_disk is not None or desktop_disk or reduced):
            raise ValueError("KVM requires the requested edition and one isolated test disk.")
        live_kvm.preflight(arch)
    if reduced and (live or swap or kernel_media or docker_media or controller is not None
                    or network is not None or product_server is not None or restore_disk is not None
                    or windows or usb or desktop_disk):
        raise ValueError("Reduced memory requires an isolated installed guest")
    if usb and (not live or windows or swap or kernel_media or docker_media or controller or
                product_server or restore_disk or network != ["-nic", "none"]):
        raise ValueError("USB media requires a standard isolated setup or recovery boot")
    modules = SHARE.parent / "lib/x86_64-linux-gnu/qemu"
    if "QEMU_SHARE" in os.environ and modules.is_dir():
        os.environ.setdefault("QEMU_MODULE_DIR", str(modules))
    if arch == "amd64":
        command = ["qemu-system-x86_64", "-machine", "q35"]
        code, variables = "OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd"
    else:
        command = ["qemu-system-aarch64", "-machine", "virt"]
        code, variables = "AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd"
    if enrolled:
        from secure_live import firmware
        code, variables = firmware(arch, SHARE)
        if arch == "amd64":
            command = ["qemu-system-x86_64", "-machine", "q35,smm=on",
                       "-global", "driver=cfi.pflash01,property=secure,value=on"]
        # This command uses comma-separated QEMU options. All writable files
        # belong to the trial and use fixed names below its private directory.
        if folder.resolve() != folder or any("," in str(path) for path in (folder, code, SHARE)):
            raise ValueError("Use a local test directory and firmware paths without commas")
    if not (folder / "vars.fd").exists():
        shutil.copyfile(SHARE / variables, folder / "vars.fd")
    # With multithreaded TCG we observed AAVMF stalling before GRUB on two
    # boots under load. Keep two guest CPUs but serialize their emulation.
    # Keep the same RAM when Core provides recovery for the larger Desktop test disk.
    if desktop_disk and controller is None:
        raise ValueError("The large Desktop disk belongs to a storage test.")
    memory = "4096" if controller and (desktop_disk or profile == "desktop") else "2560"
    if reduced:
        memory = str(reduced_memory.memory(profile))
    if nested_boot:
        memory = "4096"
    cpu, accelerator = ("host", "kvm") if (kvm or desktop_kvm) else ("max", "tcg,thread=single")
    command += ["-cpu", cpu, "-accel", accelerator, "-smp", "2", "-m", memory,
                "-L", str(SHARE / "qemu"), "-nodefaults", "-no-reboot",
                "-display", "none", "-monitor", "none",
                "-chardev", "stdio,id=tty,signal=off", "-serial", "chardev:tty",
                "-chardev", f"socket,id=control,fd={channel.fileno()}",
                "-mon", "chardev=control,mode=control",
                "-drive", f"if=pflash,format=raw,readonly=on,file={SHARE / code}",
                "-drive", f"if=pflash,format=raw,file={folder / 'vars.fd'}",
                "-drive", f"if=none,id=target,format=qcow2,file={folder / 'test.qcow2'}"]
    if product_server is not None:
        if profile != "desktop" or swap or controller or kernel_media or docker_media or network != ["-nic", "none"]:
            raise ValueError("Use only the isolated product adapter.")
        import guest_products
        command += guest_products.devices(product_server)
    elif live or swap or kernel_media or docker_media or network is None:
        command += ["-nic", "none"]
    else:
        command += network
    if windows:
        if (swap or kernel_media or docker_media or product_server or controller or restore_disk
                or network is not None):
            raise ValueError("Windows dual boot requires an isolated synthetic disk")
        # Let the saved firmware control disk boots. A bootindex on the disk
        # would override the chooser on each subsequent restart.
        command += ["-device", "virtio-blk-pci,drive=target,addr=0x4,serial=BLASTO-WINDOWS"]
    elif controller is not None:
        if (swap or kernel_media or docker_media or profile not in ("core", "desktop") or
                not storage.bootable(arch, controller) or network != ["-nic", "none"]):
            raise ValueError("Controller tests need one bootable offline disk.")
        command += storage.device(arch, controller)
    elif swap:
        command += ["-device", "pcie-root-port,addr=0x4,chassis=1,id=diskport",
                    "-device", "virtio-blk-pci,drive=target,id=first,bus=diskport,serial=BLASTO-TARGET,bootindex=2",
                    "-drive", f"if=none,id=occupied,format=raw,file={folder / 'occupied.raw'}"]
    else:
        command += ["-device", "virtio-blk-pci,drive=target,addr=0x4,serial=BLASTO-TARGET,bootindex=2"]
    if restore_disk is not None:
        import restore_interruption
        if live or profile != "core" or swap or kernel_media or docker_media or controller or network is not None:
            raise ValueError("An offline restore exercise needs its own isolated Core VM")
        command += restore_interruption.device(folder, restore_disk)
    if tool_digest is not None:
        import tool_upgrade
        command += tool_upgrade.drive(folder, tool_digest)
    if calculator is not None:
        import calculator_disc
        other = any((kvm, swap, kernel_media, docker_media, windows, usb, reduced, desktop_kvm,
                     nested_boot, firmware_keyboard, enrolled, desktop_disk)) or any(
                         v is not None for v in (controller, product_server, restore_disk, tool_digest))
        command += calculator_disc.attach(folder, calculator, profile=profile, live=live,
                                          network=network, other=other)
    if docker_media:
        command += docker_recovery.command(ROOT, arch)
    if kernel_media:
        media = ROOT / "out/cache" / f"recovery-{arch}" / "apps.img"
        command += ["-drive", f"if=none,id=kernels,format=raw,readonly=on,file={media}",
                    "-device", "virtio-blk-pci,drive=kernels,serial=BLASTO-KERNEL"]
    if profile == "desktop":
        command += ["-device", "virtio-gpu-pci", "-device", "virtio-keyboard-pci",
                    "-device", "virtio-tablet-pci"]
        if firmware_keyboard:
            # AAVMF does not read our VirtIO keyboard. Keep it for the guest's
            # passphrase prompt and attach a separate USB keyboard for GRUB.
            command += ["-device", "qemu-xhci,id=keys", "-device", "usb-kbd,bus=keys.0"]
    if live or nested_boot:
        images = ROOT / "out" / (arch if profile == "core" else f"{profile}-{arch}")
        if windows:
            images = ROOT / "out" / f"dual-{profile}-{arch}"
        iso = folder / "trial.iso" if enrolled else images / f"blasto-{profile}-{arch}.iso"
        if usb:
            command += install_usb.devices(iso)
        else:
            command += ["-drive", f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={iso}"]
            # The nested trial boots the installed disk first and copies the read-only CD.
            order = 3 if nested_boot else 1
            if arch == "amd64":
                command += ["-device", f"ide-cd,drive=cd,bus=ide.0,bootindex={order}"]
            else:
                command += ["-device", "virtio-scsi-pci,id=optical", "-device",
                            f"scsi-cd,bus=optical.0,drive=cd,bootindex={order}"]
    if windows:
        # A QEMU bootindex rewrites BootOrder at every restart, removing the test Windows entry.
        command = [arg.removesuffix(",bootindex=1") for arg in command]
    return subprocess.Popen(command, stdout=subprocess.PIPE, stdin=subprocess.PIPE,
                            stderr=subprocess.STDOUT, pass_fds=(channel.fileno(),))


class Serial:
    def __init__(self, proc, log, timeout, *, desktop=False):
        self.proc, self.log = proc, log
        self.desktop = desktop
        self.buffer = b""
        self.deadline = time.monotonic() + timeout

    def send(self, line):
        self.proc.stdin.write(line + b"\n")
        self.proc.stdin.flush()

    def wait(self, pattern=None):
        # Only the final wait drains the console until the guest exits. A
        # preceding read may already contain the beginning of the shutdown.
        guard = desktop_poweroff.Poweroff() if self.desktop and pattern is None else None
        if guard:
            guard.observe(self.buffer)
        with selectors.DefaultSelector() as selector:
            selector.register(self.proc.stdout, selectors.EVENT_READ)
            while True:
                if pattern is not None:
                    match = re.search(pattern, self.buffer)
                    if match:
                        self.buffer = self.buffer[match.end():]
                        return match
                left = self.deadline - time.monotonic()
                if left <= 0 or not selector.select(left):
                    raise TimeoutError(f"Timed out waiting for {pattern!r}")
                part = os.read(self.proc.stdout.fileno(), 65536)
                if not part:
                    if pattern is None:
                        return
                    raise RuntimeError(f"Exited while waiting for {pattern!r}")
                self.log.write(part)
                self.log.flush()
                if guard:
                    guard.observe(part)
                self.buffer = (self.buffer + part)[-131072:]
                for error in (b"BLASTO_TEST_FAILED", b"Kernel panic - not syncing",
                              b"UEFI Interactive Shell", b"BLASTO_LIVE_FAILED",
                              b"error: you need to load the kernel first"):
                    if error in self.buffer:
                        raise RuntimeError(error.decode())


def desktop_ready(console, failure):
    console.send(b"export DISPLAY=:0; for i in {1..240}; do pgrep -x lxqt-panel >/dev/null && "
                 b"pgrep -x pcmanfm-qt >/dev/null && xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null "
                 b"| grep -q 'window id' && break; sleep 1; done; "
                 b"pgrep -x lxqt-panel && pgrep -x pcmanfm-qt && pgrep -x openbox && sleep 15 && "
                 b"printf 'BLASTO_%s_OK\\n' PANEL" + failure)
    console.wait(b"BLASTO_PANEL_OK")


@contextmanager
def monitor(parent, *, require_kvm=False):
    parent.settimeout(30)
    with parent.makefile("rb") as stream:
        def execute(command):
            parent.sendall(json.dumps(command).encode() + b"\n")
            while True:
                reply = json.loads(stream.readline())
                if "error" in reply:
                    raise RuntimeError("QMP command failed", command["execute"])
                if "return" in reply:
                    return reply["return"]

        if "QMP" not in json.loads(stream.readline()):
            raise RuntimeError("QMP handshake failed")
        execute({"execute": "qmp_capabilities"})
        if require_kvm:
            confirm_kvm(execute({"execute": "query-kvm"}))
        yield execute


def graphical_install(console, parent, folder, failure, apps, password, engine, development=False, *,
                      unlock=None, windows_code=None, outage=None, controller=None, require_kvm=False,
                      interrupt_windows=False):
    if interrupt_windows:
        import windows_power
        windows_power.check_desktop(windows_code, password, apps or engine or development or require_kvm or
                                    unlock is not None or outage is not None or controller is not None)
    desktop_ready(console, failure)
    data = (ROOT / "tests/install-gui-guest.py").read_bytes()
    payload = base64.encodebytes(gzip.compress(data, mtime=0))
    # Keep the failure handler on the command line. A command queued after
    # the terminator would be consumed as the first /dev/tty reply by GTK.
    console.send(b"set -o pipefail\nbase64 -d <<'BLASTOGUI' | gzip -d | python3 -I -" +
                 (b" --install-docker" if engine else b"") + (b" --encrypt-home" if unlock else b"") +
                 (b" --development" if development else b"") +
                 (b" --windows" if windows_code else b"") + storage.gui_option(controller) +
                 (b" --fixture-outage" if outage else b"") +
                 (b" --fixture-apps" if apps else b"") + (b" --owner" if password else b"") +
                 failure + b"\n" + payload + b"BLASTOGUI")
    with monitor(parent, require_kvm=require_kvm) as execute:
        def screenshot(name):
            desktop_frame.capture(execute, folder / f"gui-{name}.ppm")

        exercise = ("missing", "changed", "complete") if outage else ("complete",)
        for result in exercise:
            warning = ("warning",) if development and (apps or result != "complete") else ()
            for stage in ("review", "products", *warning, "login", "confirm", result):
                if stage == "complete" and interrupt_windows:
                    console.wait(b"BLASTO_GUI_PROGRESS " + windows_power.COPY)
                    windows_power.cut(execute)
                    return
                if stage == "complete":
                    # A fast disk or an older image may finish without a visible meter.
                    if console.wait(rb"BLASTO_GUI_(METER|SHOW complete)").group(1) == b"METER":
                        screenshot("scan")
                        console.wait(b"BLASTO_GUI_SHOW complete")
                else:
                    console.wait(b"BLASTO_GUI_SHOW " + stage.encode())
                screenshot(stage if result == "complete" or stage == result else f"{result}-{stage}")
                if stage in ("missing", "changed"):
                    outage.refused(stage)
                console.send(stage.encode())
                if stage == "login" and password:
                    console.wait(b"BLASTO_GUI_SECRET ")
                    console.send(password)
                    if unlock:
                        console.wait(b"BLASTO_GUI_UNLOCK ")
                        console.send(unlock)
                if stage == "confirm" and windows_code:
                    console.wait(b"BLASTO_GUI_CODE ")
                    console.send(windows_code.encode("ascii"))
    key = console.wait(rb"BLASTO_GUI_CHECKPOINT ([0-9]{8}T[0-9]{6}Z-[a-f0-9]{12})").group(1)
    (folder / "checkpoint").write_bytes(key)


def product_checks(arch, apps, link=None):
    directory = "/usr/local/share/applications/"
    command = []
    expected = {"vibe", "pulse"} if arch == "arm64" else {"vibe"}
    if link:
        expected = {link}
    for name in ("vibe", "pulse", "bots", "command-center", "node"):
        present = apps and name in expected
        command.append(f'test {"-s" if present else "! -e"} /usr/share/doc/{name}-desktop/fixture')
        if present:
            command.append(f'dpkg-query -W {name}-desktop | grep -qw 1')
    if apps and not link:
        for name, path in (("bots", "bots/"), ("command-center", "#command-center")):
            command.append(f'grep -Fq "https://blasto.dev/{path}" {directory}blasto-{name}-setup.desktop')
    count = 1 if link else 2 if apps else 0
    command.append(f'test "$(find {directory} -name \'blasto-*-setup.desktop\' 2>/dev/null | wc -l)" = {count}')
    return (" && ".join(command) + " && ").encode()


def keyboard_reply(execute, reply):
    # Test credentials are random lowercase hex. Never log the key sequence.
    for code in [*reply, "ret"]:
        key = {"type": "qcode", "data": code}
        events = [{"type": "key", "data": {"down": down, "key": key}}
                  for down in (True, False)]
        execute({"execute": "input-send-event", "arguments": {"events": events}})


def type_owner(console, execute, password, failure):
    # The serial console is a separate session. Type on the VM keyboard
    # only when tty1 is actually waiting for each response.
    def wait_for(prompt):
        console.send(b"for i in {1..120}; do sudo -n grep -Fq '" + prompt +
                     b"' /dev/vcs1 && break; sleep 1; done; sudo -n grep -Fq '" + prompt +
                     b"' /dev/vcs1 && printf 'BLASTO_%s_READY\\n' TTY" + failure)
        console.wait(b"BLASTO_TTY_READY")

    for prompt, reply in ((b"blasto login:", "blasto"), (b"Password:", password.decode("ascii"))):
        wait_for(prompt)
        keyboard_reply(execute, reply)


def desktop_login(console, execute, password, failure, capture, link, common_phase=None, *, calculator=False,
                  restored_firefox=False):
    type_owner(console, execute, password, failure)
    desktop_ready(console, failure)
    if common_phase:
        common_guest.welcome(console, common_phase, failure)
    if calculator:
        import calculator_guest
        calculator_guest.check(console, execute, failure)
    if link:
        link_browser.check(console, link, failure, execute)
    desktop_frame.capture(execute, capture)
    if restored_firefox:
        import firefox_restored
        firefox_restored.check(console, execute, failure)
    console.send(b"DISPLAY=:0 lxqt-leave --shutdown")


def sign_in(console, password, *, unlocked=False):
    if unlocked:
        encrypted_home.wait_login(console)
    else:
        console.wait(rb"blasto login: ")
    console.send(b"blasto")
    console.wait(rb"Password: ")
    console.send(password)


def authenticate(console, password, failure):
    console.send(b"sudo -k; ! sudo -n true 2>/dev/null && "
                 b"sudo -p 'BLASTO_AUTH ' -v && sudo -n true && "
                 b"printf 'BLASTO_%s_OK\\n' ADMIN" + failure)
    console.wait(b"BLASTO_AUTH ")
    console.send(password)
    console.wait(b"BLASTO_ADMIN_OK")


def require_clean_packages(console, failure):
    # A failed audit can have empty stdout. Require success before checking its report.
    console.send(b'audit=$(dpkg --audit) && test -z "$audit" && '
                 b"printf 'BLASTO_%s_OK\\n' DPKG" + failure)
    console.wait(b"BLASTO_DPKG_OK")


def package_test(console, folder, phase, failure, *, pressure_restore=False):
    data = (ROOT / "tests/installed-update").read_bytes()
    payload = base64.encodebytes(gzip.compress(data, mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTOAPT' | gzip -d | bash -s -- " +
                 phase.encode() + (b" kvm" if pressure_restore else b"") + failure + b"\n" + payload + b"BLASTOAPT")
    if phase == "installed":
        key = console.wait(rb"BLASTO_APT_INTERRUPTED ([0-9]{8}T[0-9]{6}Z-[a-f0-9]{12})").group(1)
        if key == (folder / "checkpoint").read_bytes():
            raise RuntimeError("Expected a new checkpoint from the upgrade")
        (folder / "update-checkpoint").write_bytes(key)
    else:
        console.wait(b"BLASTO_APT_RESTORED")


def kernel_digest(arch):
    index = ROOT / "out/cache" / f"recovery-{arch}" / "packages.sha256"
    pattern = (r"([0-9a-f]{64})  \./linux-image-6\.12\.117\+deb13-" + arch +
               r"_[0-9a-zA-Z.+~-]+_" + arch + r"\.deb")
    found = [m[1] for line in index.read_text().splitlines() if (m := re.fullmatch(pattern, line))]
    if len(found) != 1 or not index.with_name("apps.img").is_file():
        raise ValueError("Prepare the matching recovery test packages first")
    return found[0].encode()


def kernel_test(console, arch, folder, phase, failure, profile):
    data = (ROOT / "tests/installed-kernel").read_bytes()
    payload = base64.encodebytes(gzip.compress(data, mtime=0))
    digest = b" " + kernel_digest(arch) if phase == "installed" else b""
    console.send(b"set -o pipefail; base64 -d <<'BLASTOKERNEL' | gzip -d | bash -s -- " +
                 phase.encode() + b" " + profile.encode() + digest + failure + b"\n" + payload + b"BLASTOKERNEL")
    if phase == "installed":
        key = console.wait(rb"BLASTO_KERNEL_SAVED ([0-9]{8}T[0-9]{6}Z-[a-f0-9]{12})").group(1)
        if key == (folder / "checkpoint").read_bytes():
            raise RuntimeError("The two-kernel checkpoint must be new")
        (folder / "update-checkpoint").write_bytes(key)
    console.wait(b"BLASTO_KERNEL_PASSED " + phase.encode())


def efi_test(console, phase, failure):
    body = Path(__file__).with_name("installed-efi").read_bytes()
    payload = base64.encodebytes(gzip.compress(body, mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTOEFI' | gzip -d | bash -s -- " +
                 phase.encode() + failure + b"\n" + payload + b"BLASTOEFI")
    console.wait(b"BLASTO_EFI_OK " + phase.encode())


def repair_test(console, arch, failure):
    loader = b"BOOTX64" if arch == "amd64" else b"BOOTAA64"
    console.send(b"blasto-install --check-efi" + failure)
    console.wait(b"The fallback file is missing")
    command = b"blasto-install --repair-efi" + failure
    challenge = rb"(?:^|[\r\n])(REPAIR EFI vda [0-9a-f]{8} [0-9a-f-]{36} [A-F0-9]{4}-[A-F0-9]{4})\r?\n"
    console.send(command)
    console.wait(challenge)
    console.send(b"")
    console.wait(b"Cancelled. No changes made.")
    console.send(command)
    console.send(console.wait(challenge).group(1))
    console.wait(rb"Added EFI/BOOT/" + loader + rb"\.EFI\.")
    console.send(command)
    console.wait(rb"The fallback file exists\. Nothing was written\.")


def run(arch, profile, folder, phase, timeout, gui=False, apps=False, password=None, apt=False, kernel=False,
        network="offline", fresh=True, docker=False, engine=False, controller=None, mirror=None, efi=False, link=None,
        download_test=None, debian_upgrade=False, unlock=None, usb=False, common_apps=False, *,
        kvm=False, desktop_iso=False, desktop_kvm=False, nested=None, pressure_restore=False, tools=None,
        cancel_setup=False, enrolled=False, calculator=None, radio_kit=None, restored_firefox=False):
    if restored_firefox:
        import calculator_disc
        calculator_disc.browser_phase(phase, calculator)
    if radio_kit is not None:
        if tools is not None or calculator is not None or enrolled or cancel_setup:
            raise ValueError("Use the offline firmware trial by itself")
        tools = radio_kit
    if calculator is not None:
        import calculator_disc
        other = any((gui, apps, apt, kernel, docker, engine, efi, debian_upgrade, usb, kvm, desktop_iso,
                     desktop_kvm, pressure_restore, cancel_setup, enrolled)) or any(
                         v is not None for v in (controller, mirror, link, download_test, unlock, nested, tools))
        calculator_disc.choose(profile, phase, fresh, bool(password), common_apps, network, other)
    if enrolled:
        import secure_install
        if (phase not in secure_install.PHASES or controller != "nvme" or not password or not fresh
                or profile not in ("core", "desktop") or arch not in ("amd64", "arm64") or network != "offline"
                or gui != (profile == "desktop" and phase == "install") or cancel_setup != (phase == "install")
                or desktop_iso != (profile == "desktop" and phase == "recover")
                or any(v is not None for v in (mirror, link, download_test, unlock, nested, tools))
                or any((apps, apt, kernel, docker, engine, efi, debian_upgrade, usb, common_apps, kvm,
                        desktop_kvm, pressure_restore))):
            raise ValueError("Use the matching unmodified phases of the enrolled installation trial")
    if cancel_setup and (phase != "install" or controller != "nvme" or not fresh or network != "offline"
                         or not password or gui != (profile == "desktop")):
        raise ValueError("Cancellation needs a fresh offline NVMe owner installation")
    if tools is not None:
        if radio_kit is None:
            import tool_upgrade
        else:
            import firmware_trial as tool_upgrade
        other = controller is not None or nested is not None or any((
            gui, apps, apt, kernel, docker, engine, mirror, efi, link, download_test, debian_upgrade, unlock,
            usb, common_apps, kvm, desktop_iso, desktop_kvm, pressure_restore))
        tool_upgrade.validate(tools, arch, phase, profile, network, password, fresh, other)
    if nested is not None:
        nested_kvm.validate(nested, arch, phase, profile=profile, network=network, owner=bool(password),
                            fresh=fresh, accelerated=desktop_kvm,
                            other=controller is not None or any((gui, apps, apt, kernel, docker, engine, mirror,
                                                                efi, link, download_test, debian_upgrade, unlock,
                                                                usb, common_apps, kvm, desktop_iso)))
    if profile == "desktop" and kernel:
        if (not password or not fresh or phase not in ("install", "installed", "previous", "current",
                                                      "recover", "restored")
                or desktop_iso != (phase == "recover") or network != "offline" or controller is not None
                or nested is not None or tools is not None
                or any((gui, apps, apt, docker, engine, mirror, efi, link, download_test,
                        debian_upgrade, unlock, usb, common_apps, kvm, desktop_kvm,
                        pressure_restore))):
            raise ValueError("Desktop kernel tests need a fresh offline guest and matching Desktop recovery ISO")
    if profile == "desktop" and efi:
        if (not password or not fresh or phase not in ("install", "installed", "repair", "repaired")
                or desktop_iso != (phase == "repair") or (gui and phase != "install")
                or network != "offline" or controller is not None or nested is not None
                or any((apps, apt, kernel, docker, engine, mirror, link, download_test, debian_upgrade,
                        unlock, usb, common_apps, kvm, desktop_kvm, pressure_restore))):
            raise ValueError("Desktop EFI repair needs its own offline disk, owner and Desktop ISO")
    elif desktop_iso:
        if phase != "recover" or profile != "desktop" or network != "offline" or gui or kvm:
            raise ValueError("The Desktop recovery ISO needs an offline restore in a Desktop VM")
        if usb and (not password or not fresh or controller is not None or
                    any((apps, apt, kernel, docker, engine, mirror, link, download_test, debian_upgrade,
                         unlock, common_apps, desktop_kvm, pressure_restore))):
            raise ValueError("USB Desktop recovery needs a new owner VM and no extra devices or apps")
    if kvm or desktop_kvm:
        edition = "desktop" if desktop_kvm else "core"
        if ((kvm and desktop_kvm) or profile != edition or not password or not fresh or
                phase not in ("install", "installed", "unchanged", "recover", "restored") or
                gui != (desktop_kvm and phase == "install") or desktop_iso != (desktop_kvm and phase == "recover") or
                network != "offline" or controller is not None or
                any((apps, apt, kernel, docker, engine, mirror, efi, link, download_test,
                     debian_upgrade, unlock, usb, common_apps))):
            raise ValueError("Use the isolated KVM installation test with a new owner.")
    if pressure_restore:
        # The pressure guest already installed the fixture. Allow only its offline recovery and audit.
        if not kvm or phase not in ("recover", "restored"):
            raise ValueError("Use the isolated KVM Core recovery test after a pressure sample.")
        apt = True
    requested_profile = profile
    live = phase in ("install", "recover", "repair")
    update = apt or kernel or docker or debian_upgrade or common_apps or tools is not None
    if phase in ("recover", "repair") and not desktop_iso:
        # By default use the smaller, matching Core ISO for both editions.
        profile = "core"
    path = folder / (phase + ".log")
    print(f"{phase} on {arch}, see {path}", flush=True)
    parent, channel = socket.socketpair()
    with parent, channel, path.open("wb") as log, ExitStack() as controls:
        options = guest_network.devices(network, phase, owner=bool(password), apps=apps,
                                        fresh=fresh, transaction=apt or kernel or docker or engine,
                                        profile=requested_profile)
        if network == "mirror" and phase == "installed":
            import guest_mirror
            options = guest_mirror.attach(options, mirror)
        server = download_test.reader if download_test and phase in ("install", "installed", "restored") else None
        proc = launch(arch, profile, folder, live, channel, kvm=kvm, desktop_kvm=desktop_kvm,
                      nested_boot=nested is not None and phase == "unchanged",
                      product_server=server, kernel_media=kernel and phase == "installed",
                      firmware_keyboard=(kernel and phase == "previous" and
                                         profile == "desktop" and arch == "arm64"),
                      tool_digest=tools[2] if tools is not None and phase == "installed" else None,
                      calculator=calculator if phase == "installed" else None,
                      network=options, controller=controller, enrolled=enrolled,
                      docker_media=docker and phase == "installed", usb=usb and live,
                      desktop_disk=controller is not None and requested_profile == "desktop")
        channel.close()
        try:
            private = BytesIO() if password else None
            console = Serial(proc, private or log, timeout, desktop=profile == "desktop")
            if profile == "core" and kernel and phase == "previous":
                # Down and Enter in GRUB on the UEFI serial console. No change
                # to the config, so the next boot must use the newer kernel.
                match = console.wait(rb"Blasto OS  \|  Linux 6\.12\.117|Linux version ")
                if match.group() == b"Linux version ":
                    raise RuntimeError("Booted without seeing the fallback menu")
                proc.stdin.write(b"\x1b[B\r")
                proc.stdin.flush()
            if not live and password:
                keyboard = None
                if profile == "desktop":
                    execute = controls.enter_context(monitor(parent, require_kvm=desktop_kvm))
                    if kernel and phase == "previous":
                        import desktop_kernel_input
                        desktop_kernel_input.select(execute, folder, console.deadline)

                    def keyboard(secret):
                        # Wait for both virtual drivers, then capture the screen
                        # before sending anything to the graphical console.
                        encrypted_home.wait_display(console)
                        capture = path.with_name(phase + "-unlock.ppm")
                        execute({"execute": "screendump", "arguments": {"filename": str(capture)}})
                        keyboard_reply(execute, secret.decode("ascii"))
                if unlock:
                    encrypted_home.unlock(console, unlock, keyboard)
                sign_in(console, password, unlocked=bool(unlock))
            console.wait(b"BLASTO_CONSOLE_READY")
            console.send(b"stty -echo && export TERM=dumb && printf 'BLASTO_%s_READY\\n' PRIVATE")
            console.wait(b"BLASTO_PRIVATE_READY")
            failure = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
            console.send(b"printf 'BLASTO_%s_READY\\n' SILENT")
            console.wait(b"BLASTO_SILENT_READY")
            if kvm or desktop_kvm:
                console.send(b'test "$(ls /sys/class/net)" = lo && test -d /sys/firmware/efi && '
                             b'test "$(readlink -e /dev/disk/by-id/virtio-BLASTO-TARGET)" = /dev/vda && '
                             b'test "$(dpkg --print-architecture)" = ' + arch.encode("ascii") +
                             b" && printf 'BLASTO_%s_OK\\n' ISOLATED" + failure)
                console.wait(b"BLASTO_ISOLATED_OK")
            if desktop_kvm and phase in ("installed", "restored"):
                live_kvm.guest_device(console, arch, phase, failure)
            if not live and password:
                authenticate(console, password, failure)
            if enrolled:
                secure_install.probe(console, failure, arch, live)
            if download_test and phase == "install":
                download_test.before(console, failure)
            if download_test and phase in ("installed", "restored"):
                download_test.login(console, phase, failure)
            if controller is not None and phase in ("install", "recover"):
                storage.report(console, controller, arch, phase, failure,
                               profile=requested_profile, desktop_iso=desktop_iso)
            if cancel_setup:
                if gui:
                    desktop_ready(console, failure)
                first_use.cancel(console, arch, profile, failure)
            if usb and live:
                install_usb.report(console, phase, failure)
            if desktop_iso:
                desktop_ready(console, failure)
                desktop_restore.report(console, arch, failure, kvm=desktop_kvm, usb=usb)
            if phase == "repair":
                repair_test(console, arch, failure)
            elif phase == "recover":
                if unlock:
                    encrypted_home.locked(console, failure)
                key = (folder / ("update-checkpoint" if update else "checkpoint")).read_bytes()
                if not re.fullmatch(rb"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", key):
                    raise ValueError("Invalid saved checkpoint")
                console.send(b"blasto-install --checkpoints" + failure)
                console.wait(key + rb"  [0-9]")
                command = b"blasto-install --restore " + key + failure
                challenge = rb"(?:^|[\r\n])(RESTORE [0-9a-f-]{36} " + key + rb")\r?\n"
                console.send(command)
                console.wait(challenge)
                console.send(b"")
                console.wait(b"Cancelled. No changes made.")
                console.send(command)
                answer = console.wait(challenge).group(1)
                console.send(answer)
                console.wait(rb"previous root is retained as @failed-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}")
                console.wait(b"eject the ISO and verify the restored system")
                if unlock:
                    encrypted_home.locked(console, failure)
            elif gui:
                graphical_install(console, parent, folder, failure, apps, password, engine,
                                  bool(download_test and download_test.catalog.development),
                                  unlock=unlock, outage=download_test if not apps else None, controller=controller,
                                  require_kvm=desktop_kvm)
            elif phase == "install":
                options = b""
                if link:
                    options = link_browser.selection(link, profile=profile, fresh=fresh, gui=gui,
                                                      apps=apps, network=network)
                elif apps:
                    options = b" --app vibe --link bots --link command-center"
                    if arch == "arm64":
                        options += b" --app pulse"
                if engine:
                    options += b" --docker"
                if unlock:
                    options += b" --encrypt-home"
                if not password:
                    options += b" --preview-account"
                command = b"blasto-install" + options + failure
                name = storage.identity(controller or "virtio")[0].encode()
                suffix = b" HOME" if unlock else b""
                challenge = rb"(?:^|[\r\n])(INSTALL " + name + rb" [0-9a-f]{8}" + suffix + rb")\r?\n"
                console.send(command)
                if unlock:
                    console.wait(b"LUKS2 protects /home only")
                if engine:
                    console.wait(b"Install Docker Engine, Compose and Buildx")
                development = apps and download_test and download_test.catalog.development
                if development:
                    console.wait(b"UNSIGNED DEVELOPMENT BUILD")
                    console.wait(b"Type DEV to allow unsigned development packages")
                    console.send(b"")
                    console.wait(b"Cancelled. No changes made.")
                    download_test.check([])
                    console.send(command)
                    console.wait(b"Type DEV to allow unsigned development packages")
                    console.send(b"DEV")
                console.wait(challenge)
                console.send(b"")
                console.wait(b"Cancelled. No changes made.")
                if development:
                    download_test.check([])
                console.send(command)
                if development:
                    console.wait(b"Type DEV to allow unsigned development packages")
                    console.send(b"DEV")
                answer = console.wait(challenge).group(1)
                console.send(answer)
                if password:
                    console.wait(rb"Local password for blasto .*: ")
                    console.send(password)
                    console.wait(b"Repeat the local password: ")
                    console.send(password)
                if unlock:
                    console.wait(rb"Unlock passphrase for /home .*: ")
                    console.send(unlock)
                    console.wait(b"Repeat the unlock passphrase: ")
                    console.send(unlock)
                key = console.wait(rb"Read-only checkpoint ([0-9]{8}T[0-9]{6}Z-[a-f0-9]{12})").group(1)
                (folder / "checkpoint").write_bytes(key)
                console.wait(b"start the VM from its virtual disk")
            else:
                if phase in ("repaired", "unchanged"):
                    state = (b'test "$(cat "$HOME/after-snapshot")" = survived && '
                             b'test "$(cat /var/tmp/blasto-after-snapshot)" = changed && ')
                elif phase == "restored":
                    state = (b'test "$(cat "$HOME/after-snapshot")" = survived && '
                             b'test ! -e /var/tmp/blasto-after-snapshot && ')
                else:
                    state = (b'printf survived >"$HOME/after-snapshot" && '
                             b'printf changed >/var/tmp/blasto-after-snapshot && '
                             b'test -s /var/tmp/blasto-after-snapshot && ')
                if update and phase == "installed":
                    state = b'printf survived >"$HOME/after-snapshot" && '
                if not password:
                    state += b'! id -nG | grep -qw sudo && ! sudo -n true 2>/dev/null && '
                checks = (
                    b'test "$(findmnt -nro FSTYPE,FSROOT -M /)" = "btrfs /@root" && '
                    b'test "$(findmnt -nro FSTYPE -M /boot/efi)" = vfat && '
                    b'test "$(findmnt -nro FSROOT -M /home)" = /@home && '
                    b'test "$(findmnt -nro FSROOT -M /var/log)" = /@log && '
                    b'test "$(findmnt -nro FSROOT -M /var/lib/docker)" = /@docker && '
                    b'test "$(findmnt -nro FSROOT -M /var/lib/containerd)" = /@containerd && '
                    b'test ! -e /etc/sudoers.d/blasto-live && test ! -e /usr/bin/blasto-install && '
                    b'test ! -e /usr/lib/blasto-live && test ! -e /usr/bin/blasto-installer && '
                    b'test -x /usr/sbin/blasto-checkpoint && test -x /usr/lib/blasto/transaction && '
                    b'apt-config dump | grep -qF "/usr/sbin/blasto-checkpoint --apt" && '
                    b'test "$(id -un)" = blasto && test "$(hello)" = "Hello, world!" && blasto-status && ' + state +
                    product_checks(arch, apps, link) + b"printf 'BLASTO_%s_OK\\n' INSTALLED"
                )
                require_clean_packages(console, failure)
                console.send(checks + failure)
                console.wait(b"BLASTO_INSTALLED_OK")
                if unlock:
                    encrypted_home.verify(console, phase, failure)
                if engine:
                    console.send(b"for i in {1..120}; do systemctl is-active --quiet docker.service "
                                 b"&& test -S /run/docker.sock && break; sleep 1; done; "
                                 b"test ! -w /run/docker.sock && ! id -nG | grep -qw docker && "
                                 b"systemctl is-enabled --quiet docker.service && "
                                 b"blasto-docker | grep -F '[restricted]' && "
                                 b"sudo -n docker version && docker compose version && docker buildx version && "
                                 b"printf 'BLASTO_%s_OK\\n' ENGINE" + failure)
                    console.wait(b"BLASTO_ENGINE_OK")
                if controller is not None:
                    storage.check(console, controller, failure)
                if efi:
                    efi_test(console, phase, failure)
                if network != "offline":
                    guest_network.check(console, network, phase, failure)
                if nested is not None:
                    nested_kvm.check(console, arch, nested, failure)
                if common_apps:
                    if calculator is not None and phase == "installed":
                        calculator_disc.connect(console, failure)
                    common_guest.check(console, profile, phase, failure, folder)
                    if calculator is not None:
                        if phase == "installed":
                            calculator_disc.disconnect(console, failure)
                        calculator_disc.marker(console, failure, phase)
                if tools is not None:
                    tool_upgrade.check(console, phase, failure, folder, tools)
                if debian_upgrade:
                    online_upgrade.check(console, phase, failure, folder)
                if apt:
                    package_test(console, folder, phase, failure, pressure_restore=pressure_restore)
                if docker:
                    docker_recovery.check(console, ROOT, arch, folder, phase, failure)
                if kernel:
                    kernel_test(console, arch, folder, phase, failure, profile)
            if gui:
                console.send(b"DISPLAY=:0 lxqt-leave --shutdown")
            elif profile == "desktop" and password and not live:
                check_welcome = common_apps or nested == "packages" or controller is not None or (
                    desktop_kvm and phase in ("installed", "restored"))
                desktop_login(console, execute, password, failure, path.with_suffix(".ppm"), link,
                              phase if check_welcome else None,
                              calculator=calculator is not None and phase == "installed",
                              restored_firefox=restored_firefox)
            elif profile == "desktop":
                if not desktop_iso:
                    desktop_ready(console, failure)
                poweroff(parent, path.with_suffix(".ppm"), proc.stdin, require_kvm=desktop_kvm)
            else:
                poweroff(parent, require_kvm=kvm)
            console.wait()
            if any(value and value in private.getvalue() for value in (password, unlock)):
                raise RuntimeError("Console input was echoed")
            if proc.wait(timeout=20):
                raise RuntimeError("Emulator failed")
        finally:
            if password:
                output = private.getvalue().replace(password, b"[redacted]")
                if unlock:
                    output = output.replace(unlock, b"[redacted]")
                log.write(output)
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    if kvm or desktop_kvm:
        print(f"{arch} {requested_profile} {phase} verified active KVM via QMP", flush=True)
    print(f"{phase} passed on {arch}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--profile", choices=("core", "desktop"), default="core")
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--boot-only", action="store_true")
    parser.add_argument("--recover", action="store_true",
                        help="Boot Core live media, restore the initial checkpoint and boot again")
    parser.add_argument("--desktop-recovery", action="store_true",
                        help="Install and restore offline with the same Desktop ISO and a temporary owner")
    parser.add_argument("--gui", action="store_true", help="Use the GTK installer on a new Desktop VM")
    fixture = parser.add_mutually_exclusive_group()
    fixture.add_argument("--fixture-apps", action="store_true",
                         help="Use the isolated signed product download fixture and verify consent and recovery")
    fixture.add_argument("--fixture-outage", action="store_true",
                         help="Reject a missing or damaged Stack Installer and finish offline on the same disk")
    parser.add_argument("--owner", action="store_true",
                        help="Set an ephemeral owner password, verify sign-in and sudo and log in on the desktop")
    parser.add_argument("--install-docker", action="store_true",
                        help="Select Docker in setup, check the owner and test the restricted daemon")
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--efi-repair", action="store_true",
                          help="Remove and rebuild the fallback loader on a fresh disposable Core or Desktop disk")
    recovery.add_argument("--apt-recover", action="store_true",
                          help="Restore a checkpoint after a real failed package upgrade in a Core test VM")
    recovery.add_argument("--kernel-recover", action="store_true",
                          help="Test real kernel hooks, GRUB fallback, removal and offline restore")
    recovery.add_argument("--docker-recover", action="store_true",
                          help="Restore the OS and verify a later Docker image and volume survive")
    parser.add_argument("--encrypt-home", action="store_true",
                        help="Exercise a separate LUKS2 home, owner sign-in and locked-home recovery")
    parser.add_argument("--usb-media", action="store_true",
                        help="Use read-only virtual USB media. Add --desktop-recovery to reuse a Desktop ISO.")
    parser.add_argument("--storage", choices=storage.CONTROLLERS,
                        help="Install and recover on one emulated storage controller")
    parser.add_argument("--network-test", choices=("isolated", "internet", "mirror", "virtual-wifi",
                                                   "wifi-lease", "wifi-sae", "adapters"),
                        default="offline", help="Test DHCP, five isolated NICs, a Debian mirror, HTTPS or virtual Wi-Fi")
    parser.add_argument("--test-common-apps", action="store_true",
                        help="Select htop on Core or Calculator on Desktop, verify a checkpoint and restore")
    parser.add_argument("--test-debian-upgrade", action="store_true",
                        help="Install iotop-c, upgrade from backports and restore the pre-upgrade Core snapshot")
    parser.add_argument("--test-product-link", choices=link_browser.PAGES,
                        help="Check a product page shortcut in Firefox after offline installation and rollback")
    parser.add_argument("--test-product", action="append", default=[],
                        help="Retired private media test. Use --fixture-apps for the isolated download path.")
    parser.add_argument("--test-first-use", action="store_true",
                        help="Cancel, preview again, install offline on NVMe, sign in twice and restore the checkpoint")
    args = parser.parse_args()
    if args.test_first_use:
        try:
            first_use.prepare(args)
        except ValueError as error:
            parser.error(str(error))
    desktop_efi = args.efi_repair and args.profile == "desktop"
    desktop_kernel = args.kernel_recover and args.profile == "desktop"
    if desktop_kernel:
        try:
            desktop_restore.validate(args, kernel=True)
            digests = install_usb.media(ROOT, args.arch, args.profile, desktop_only=True)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    if args.desktop_recovery or desktop_efi:
        try:
            desktop_restore.validate(args, efi=desktop_efi)
            if desktop_efi:
                digests = install_usb.media(ROOT, args.arch, args.profile, desktop_only=True)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    if args.fixture_apps or args.fixture_outage:
        if args.usb_media:
            parser.error("Run the offline USB test separately from product downloads.")
        if args.fixture_outage and args.install_docker:
            parser.error("Test fallback with the base OS only.")
        if args.profile != "desktop" or args.test_product_link or args.boot_only or args.network_test != "offline":
            parser.error("Use an isolated product fixture on a fresh Desktop target.")
        args.owner = args.recover = True
    if args.test_product:
        parser.error("Private package media are retired. Use --fixture-apps. Never automate service consent.")
    if args.test_product_link:
        try:
            link_browser.selection(args.test_product_link, profile=args.profile, fresh=not args.boot_only,
                                    gui=args.gui, apps=args.fixture_apps, network=args.network_test)
        except ValueError as error:
            parser.error(str(error))
        args.owner = args.recover = True
    if args.network_test == "adapters":
        args.recover = True
    if args.network_test == "mirror":
        if args.profile != "core":
            parser.error("Debian mirror tests require a fresh Core disk")
        args.recover = True
    transaction = args.apt_recover or args.kernel_recover or args.docker_recover
    if args.encrypt_home:
        try:
            encrypted_home.validate(not args.boot_only, transaction, args.storage, args.efi_repair,
                                    args.test_product_link, args.network_test)
        except ValueError as error:
            parser.error(str(error))
        args.owner = args.recover = True
    if args.install_docker:
        if transaction or args.efi_repair or args.test_product_link or args.storage:
            parser.error("Run the Docker setup test separately from recovery drills and storage or browser checks")
        args.owner = True
    if args.usb_media or args.storage or args.desktop_recovery:
        try:
            if args.usb_media:
                install_usb.validate(args)
            if args.storage:
                storage.validate_options(args)
            digests = install_usb.media(ROOT, args.arch, args.profile, desktop_only=args.desktop_recovery)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        args.owner = args.recover = True
    if args.efi_repair:
        if args.recover or args.boot_only or args.network_test != "offline":
            parser.error("EFI repair needs a new offline VM without snapshot recovery")
        args.owner = True
    if args.test_common_apps:
        try:
            common_guest.validate(args.profile, args.network_test, args.recover, args.test_debian_upgrade)
        except ValueError as error:
            parser.error(str(error))
    if args.test_debian_upgrade:
        try:
            online_upgrade.validate(args.profile, args.network_test, args.recover)
        except ValueError as error:
            parser.error(str(error))
    if args.network_test != "offline":
        args.owner = True
        try:
            guest_network.devices(args.network_test, "installed", owner=True, apps=args.fixture_apps,
                                  fresh=not args.boot_only, transaction=transaction or args.install_docker,
                                  profile=args.profile)
        except ValueError as error:
            parser.error(str(error))
    if transaction:
        args.owner = args.recover = True
        if args.profile != "core" and not desktop_kernel:
            parser.error("These package recovery tests need a new Core VM")
    if args.owner and args.boot_only:
        parser.error("Owner sign-in test needs a new VM")
    if args.docker_recover:
        docker_recovery.command(ROOT, args.arch)
    if args.kernel_recover:
        kernel_digest(args.arch)
    # Never write this ephemeral credential to argv, disk or the report.
    password = secrets.token_hex(16).encode() if args.owner else None
    extra = dict(password=password, apt=args.apt_recover, kernel=args.kernel_recover,
                 unlock=secrets.token_hex(16).encode() if args.encrypt_home else None,
                 docker=args.docker_recover, network=args.network_test,
                 fresh=not args.boot_only, engine=args.install_docker, controller=args.storage, efi=args.efi_repair,
                 link=args.test_product_link, debian_upgrade=args.test_debian_upgrade,
                 usb=args.usb_media, common_apps=args.test_common_apps)
    if args.fixture_apps and args.profile != "desktop":
        parser.error("The test products require Desktop")
    if args.gui and (args.boot_only or args.profile != "desktop"):
        parser.error("--gui needs a new Desktop disk")
    folder = ROOT / "out" / f"installed-{args.profile}-{args.arch}"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "vm.lock").open("w") as lock, ExitStack() as resources:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        disk = folder / "test.qcow2"
        if disk.is_symlink() or folder.is_symlink():
            raise ValueError("Use a dedicated test directory and a local test disk.")
        if not args.boot_only:
            if disk.exists() or disk.is_symlink():
                raise FileExistsError(f"Move {folder} aside before a fresh installation.")
            if args.fixture_apps or args.fixture_outage:
                import guest_products
                service = resources.enter_context(guest_products.service(args.arch))
                extra["download_test"] = (guest_products.Outage(service, password, args.gui)
                                          if args.fixture_outage else service)
            if args.network_test == "mirror":
                import guest_mirror
                extra["mirror"] = resources.enter_context(guest_mirror.service(args.arch))
            size = "4G" if args.profile == "core" and not (args.kernel_recover or args.docker_recover or args.install_docker) else "8G"
            if args.storage:
                size = f"{storage.disk_gib(args.profile)}G"
            if args.encrypt_home:
                size = "12G"
            subprocess.run(["qemu-img", "create", "-f", "qcow2", disk, size], check=True)
            run(args.arch, args.profile, folder, "install", args.timeout, args.gui, args.fixture_apps,
                cancel_setup=args.test_first_use, **extra)
        if desktop_efi:
            # Verify the repair disc again before the first disk boot removes the test loader.
            desktop_restore.require_same(ROOT, args.arch, digests)
        run(args.arch, args.profile, folder, "installed", args.timeout, apps=args.fixture_apps, **extra)
        if args.test_first_use:
            run(args.arch, args.profile, folder, "unchanged", args.timeout, **extra)
        if args.efi_repair:
            if desktop_efi:
                desktop_restore.require_same(ROOT, args.arch, digests)
            run(args.arch, args.profile, folder, "repair", args.timeout, desktop_iso=desktop_efi, **extra)
            if desktop_efi:
                desktop_restore.require_same(ROOT, args.arch, digests)
            run(args.arch, args.profile, folder, "repaired", args.timeout, **extra)
        if args.kernel_recover:
            run(args.arch, args.profile, folder, "previous", args.timeout, **extra)
            run(args.arch, args.profile, folder, "current", args.timeout, **extra)
        if args.recover:
            use_desktop = args.desktop_recovery or desktop_kernel
            if args.test_first_use:
                first_use.same_media(ROOT, args.arch, args.profile, digests)
            elif use_desktop:
                desktop_restore.require_same(ROOT, args.arch, digests)
            run(args.arch, args.profile, folder, "recover", args.timeout, desktop_iso=use_desktop, **extra)
            run(args.arch, args.profile, folder, "restored", args.timeout, apps=args.fixture_apps, **extra)
        subprocess.run(["qemu-img", "check", disk], check=True)
        if args.desktop_recovery or desktop_efi or desktop_kernel:
            desktop_restore.require_same(ROOT, args.arch, digests)
        elif (args.usb_media or args.storage) and digests != install_usb.media(ROOT, args.arch, args.profile):
            raise RuntimeError("The installation media changed")


if __name__ == "__main__":
    main()
