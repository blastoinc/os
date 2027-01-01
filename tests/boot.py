#!/usr/bin/env python3
"""Exercise a disposable Blasto OS disk through its actual serial console."""
import argparse
import base64
import gzip
import json
import os
from pathlib import Path
import selectors
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def checks(arch, profile, sample, kernel, mode, controllers=False, ethernet=False, usb=False,
           kvm=False, cpu_model=None, usb_controller=None, flash=False, secure=False, via_hub=False):
    script = "guest-ethernet" if ethernet else "guest-controllers" if controllers else "guest-check"
    source = (ROOT / "tests" / script).read_bytes()
    if secure:
        source = (ROOT / "tests/secure-check").read_bytes() + source
    if via_hub:
        from usb_hub import probe
        source = probe() + source
    if usb_controller is not None:
        from usb_path import PROBE
        source = PROBE + source
    if cpu_model is not None:
        from live_cpu import PROBE
        source = PROBE + source
    values = f"mode={mode} arch={arch} profile={profile} kernel={kernel} sample={'yes' if sample else 'no'}"
    values += " media=" + ("usb-copy" if flash else "usb" if usb else "default")
    values += " accelerator=" + ("kvm" if kvm else "tcg")
    # Use short lines to stay below the serial line discipline's input limit.
    payload = base64.encodebytes(gzip.compress(source, mtime=0)).decode()
    return ("set -o pipefail\n"
            "base64 -d <<'BLASTOTEST' | gzip -d | " + values + " bash -s\n" +
            payload + "BLASTOTEST\n"
            "if [ $? -ne 0 ]; then printf 'BLASTO_%s_FAILED\\n' CHECK; fi\n").encode()


def confirm_kvm(info):
    if not isinstance(info, dict) or info.get("present") is not True or info.get("enabled") is not True:
        raise RuntimeError("QEMU did not confirm active KVM acceleration")


def poweroff(sock, screenshot=None, desktop_console=None, *, require_kvm=False, check_stick=False):
    with sock:
        sock.settimeout(10)
        with sock.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("QMP handshake failed")
            commands = [{"execute": "qmp_capabilities"}]
            if require_kvm:
                commands.append({"execute": "query-kvm"})
            if check_stick:
                commands.append({"execute": "query-blockstats"})
            if screenshot:
                commands.append({"execute": "screendump", "arguments": {"filename": str(screenshot)}})
            if desktop_console is None:
                commands.append({"execute": "system_powerdown"})
            for command in commands:
                sock.sendall(json.dumps(command).encode() + b"\n")
                while True:
                    reply = json.loads(stream.readline())
                    if "error" in reply:
                        raise RuntimeError(reply)
                    if "return" in reply:
                        if command["execute"] == "query-kvm":
                            confirm_kvm(reply["return"])
                        if command["execute"] == "query-blockstats":
                            from usb_copy import check_io
                            check_io(reply["return"])
                        break
    # LXQt inhibits ACPI power events while its session is active.
    if desktop_console is not None:
        desktop_console.write(b"DISPLAY=:0 lxqt-leave --shutdown\n")
        desktop_console.flush()


def kvm_timeout(data, repeat, monitor_started, done, failed):
    """Report observed progress without including guest text in the exception."""
    if monitor_started:
        detail = "waiting for VM exit" if done else "waiting for the QEMU monitor"
        if failed:
            detail += " after guest check failure"
    else:
        detail = "no recognized boot marker" if data else "no serial output"
        # A guest may restart. Use the last marker seen, even if it belongs
        # to an earlier phase. These clues never satisfy a guest or QMP check.
        latest = -1
        for marker, label in (
            (b"BdsDxe", "UEFI firmware"),
            (b"GRUB", "GRUB"),
            (b"EFI stub:", "EFI stub"),
            (b"Booting Linux on physical CPU", "Linux kernel"),
            (b"Linux version ", "Linux kernel"),
            (b"BLASTO_LIVE_OVERLAY", "live overlay"),
            (b"BLASTO_CONSOLE_READY", "console ready"),
            (b"BLASTO_GUEST_REPORT_OK", "guest report"),
            (b"BLASTO_CLEAN_BASE", "clean base"),
            (b"BLASTO_SESSION_READY", "session ready"),
        ):
            offset = data.rfind(marker)
            if offset > latest:
                latest, detail = offset, "last marker was " + label
    return f"KVM live boot {2 if repeat else 1} of 2 timed out ({detail})."


def removable_boot(data):
    # A login shell may send a carriage return after resetting terminal
    # modes just before the first line printed by the guest check.
    marks = [line for line in data.splitlines() if line.startswith((b"BLASTO_MEDIA ", b"BLASTO_USB_READY"))]
    return marks == [b"BLASTO_MEDIA /dev/sda", b"BLASTO_USB_READY"]


def boot(arch, mode, timeout, profile="core", sample=0, kernel="none", repeat=False,
         probe=None, ethernet=False, usb=False, kvm=False, cpu_model=None, usb_controller=None, flash=None, secure=None,
         *, enrolled_usb=False, via_hub=False):
    if type(via_hub) is not bool or (via_hub and flash is None):
        raise ValueError("Use a hub only for the writable USB copy trial")
    directory = arch if profile == "core" else f"{profile}-{arch}"
    if profile == "recovery":
        directory = f"vm-recovery-{arch}"
    if usb and (mode != "live" or profile not in ("core", "desktop") or probe is not None or sample or kernel != "none"):
        raise ValueError("Use USB with a standard live ISO")
    if kvm and (mode != "live" or profile not in ("core", "desktop") or probe is not None or
                sample or kernel != "none" or usb or ethernet):
        raise ValueError("Use KVM only with a standard live optical ISO")
    launch = "live-kvm" if kvm else "live-usb" if usb else mode
    name = f"sample-{sample}" if sample else launch
    command = ["scripts/vm", arch, launch]
    if usb_controller is not None:
        from usb_path import select
        if not usb:
            raise ValueError("Controller tests require a live USB boot")
        command.append(select(usb_controller))
        name = "live-" + usb_controller
    if cpu_model is not None:
        from live_cpu import select
        if (mode != "live" or profile not in ("core", "desktop") or probe is not None
                or sample or kernel != "none" or usb or kvm or ethernet):
            raise ValueError("CPU models require an offline live optical test with TCG")
        command.append(select(arch, cpu_model))
        name += "-" + cpu_model
    if ethernet and probe is None:
        raise ValueError("Ethernet checks require a dedicated restricted launcher")
    if type(enrolled_usb) is not bool or (enrolled_usb and secure is None):
        raise ValueError("The enrolled USB copy requires the Secure Boot launcher")
    writable_stick = flash is not None or enrolled_usb
    if secure is not None:
        if (mode != "live" or profile not in ("core", "desktop") or arch not in ("amd64", "arm64") or
                probe is not None or flash is not None or sample or kernel != "none" or ethernet or usb or kvm or
                cpu_model is not None or usb_controller is not None or not callable(secure)):
            raise ValueError("Use enrolled firmware only for the isolated live trial")
        name = "live-secure-usb" if enrolled_usb else "live-secure"
    if flash is not None:
        if (mode != "live" or profile not in ("core", "desktop") or probe is not None or
                sample or kernel != "none" or ethernet or usb or kvm or cpu_model is not None or
                usb_controller is not None or not callable(flash)):
            raise ValueError("Use the writable USB copy only for the offline live exercise")
        name = "live-usb-hub" if via_hub else "live-usb-copy"
    if probe is not None:
        if (mode, profile, sample, kernel, repeat) != ("live", "core", 0, "none", False):
            raise ValueError("Device checks require a Core ISO test")
        name = "ethernet" if ethernet else "controllers"
    if repeat:
        name += "-repeat"
    if kernel != "none":
        name = kernel
    path = ROOT / "out" / directory / (name + ".log")
    path.parent.mkdir(exist_ok=True, parents=True)
    if mode == "provision" and (path.parent / f"{profile}.qcow2").exists():
        raise FileExistsError(f"Move {path.parent} aside first or use --offline-only.")
    if secure is not None and os.path.lexists(path.with_suffix(".ppm")):
        raise FileExistsError("Move the earlier Secure Boot capture aside first")
    qmp, child = socket.socketpair()
    with qmp, child, path.open("xb" if secure is not None else "wb") as log:
        started = time.monotonic()
        launcher = flash if flash is not None else probe
        if secure is not None:
            launcher = secure
        proc = subprocess.Popen(
            launcher(child.fileno()) if launcher is not None else command,
            cwd=ROOT, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=dict(os.environ, BLASTO_QMP_FD=str(child.fileno()),
                     BLASTO_PROFILE=profile, BLASTO_DISPLAY="none"),
            pass_fds=(child.fileno(),),
        )
        child.close()
        print(f"{arch} {mode} started, see {path}", flush=True)
        sent = done = failed = monitor_started = False
        ready = None
        data = bytearray()
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    remaining = started + timeout - time.monotonic()
                    if remaining <= 0 or not sel.select(remaining):
                        raise TimeoutError(f"Timed out, see {path}")
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    log.write(chunk)
                    log.flush()
                    data.extend(chunk)
                    if any(marker in data for marker in (
                            b"Kernel panic - not syncing", b"UEFI Interactive Shell",
                            b"error: you need to load the kernel first")):
                        raise RuntimeError(f"Boot failed before userspace, see {path}")
                    if mode in ("offline", "live"):
                        if not sent and b"BLASTO_CONSOLE_READY" in data:
                            proc.stdin.write(checks(arch, profile, sample, kernel, mode, probe is not None,
                                                    ethernet, usb, kvm, cpu_model, usb_controller, writable_stick,
                                                    secure is not None, via_hub=via_hub))
                            proc.stdin.flush()
                            sent = True
                        if ready is None and b"BLASTO_SESSION_READY" in data:
                            ready = time.monotonic() - started
                        failed = b"BLASTO_CHECK_FAILED" in data
                        if not done and (failed or b"BLASTO_OFFLINE_OK" in data):
                            desktop = profile == "desktop"
                            monitor_started = True
                            poweroff(qmp, path.with_suffix(".ppm") if desktop else None,
                                     proc.stdin if desktop and not failed else None, require_kvm=kvm,
                                     check_stick=writable_stick)
                            if failed and (flash is not None or secure is not None):
                                # LXQt can inhibit ACPI shutdown after a failed guest check.
                                exercise = "Secure Boot" if secure is not None else "USB"
                                raise RuntimeError(f"{exercise} guest check failed, see {path}")
                            done = True
                    else:
                        done = all(marker in data for marker in (
                            b"BLASTO_INSTALLING", b"BLASTO_BASE Debian", b"BLASTO_DHCP", b"BLASTO_PROVISIONED"))
            if profile == "docker" and mode == "provision" and b"BLASTO_DOCKER_PASSED" not in data:
                raise RuntimeError(f"Docker smoke test failed, see {path}")
            if b"failed schema validation" in data:
                raise RuntimeError(f"Invalid cloud-config in {path}")
            if usb and not removable_boot(data):
                raise RuntimeError(f"Missing removable USB boot evidence, see {path}")
            if mode == "live" and b"BLASTO_LIVE_OVERLAY" not in data:
                raise RuntimeError(f"Live overlay missing, see {path}")
            if proc.wait(timeout=10) or not done or failed or (mode != "provision" and ready is None):
                raise RuntimeError(f"{arch} {mode} failed, see {path}")
        except (TimeoutError, subprocess.TimeoutExpired):
            if not kvm:
                raise
            raise TimeoutError(kvm_timeout(data, repeat, monitor_started, done, failed)) from None
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        if usb_controller is not None:
            from usb_path import observed
            if not observed(data, usb_controller):
                raise RuntimeError(f"Unexpected live USB controller or speed, see {path}")
            print(f"{arch} {profile} verified live USB on {usb_controller}", flush=True)
        if cpu_model is not None:
            from live_cpu import verify
            verify(arch, cpu_model, bytes(data))
            print(f"{arch} {profile} verified both guest CPUs as {cpu_model}", flush=True)
        if kvm:
            print(f"{arch} {profile} live boot verified active KVM via QMP", flush=True)
        print(f"{arch} {mode} passed in {time.monotonic()-started:.1f}s", flush=True)
    return path, ready


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=["amd64", "arm64"])
    parser.add_argument("--profile", choices=["core", "desktop", "recovery", "docker"], default="core")
    media = parser.add_mutually_exclusive_group()
    media.add_argument("--live", action="store_true", help="Boot the generated ISO as an optical disc")
    media.add_argument("--live-usb", action="store_true", help="Boot the ISO as read-only emulated USB storage")
    media.add_argument("--live-kvm", action="store_true", help="Require native KVM on both live optical boots")
    parser.add_argument("--usb-controller", choices=("qemu-xhci", "nec-usb-xhci", "usb-ehci"),
                        help="Use --live-usb to verify a specific virtual controller, driver and link speed")
    parser.add_argument("--cpu-model", help="Use --live with Nehalem-v1 or EPYC-v1 on amd64, "
                                         "cortex-a53 or neoverse-n1 on arm64")
    parser.add_argument("--offline-only", action="store_true")
    parser.add_argument("--timeout", type=int, default=2400, help="seconds per boot")
    args = parser.parse_args()
    if args.usb_controller is not None and not args.live_usb:
        parser.error("Use --usb-controller only with --live-usb")
    if args.cpu_model is not None:
        from live_cpu import MODELS
        if not args.live or args.cpu_model not in MODELS[args.arch]:
            parser.error("Choose --live with a supported CPU model for this architecture")
    if args.live or args.live_usb or args.live_kvm:
        if args.profile not in ("core", "desktop") or args.offline_only:
            parser.error("Choose a Core or Desktop live test without --offline-only")
        for repeat in (False, True):
            boot(args.arch, "live", args.timeout, args.profile, repeat=repeat, usb=args.live_usb,
                 kvm=args.live_kvm, cpu_model=args.cpu_model, usb_controller=args.usb_controller)
        raise SystemExit(0)
    if not args.offline_only:
        boot(args.arch, "provision", args.timeout, args.profile)
    if args.profile == "recovery":
        if not args.offline_only:
            boot(args.arch, "offline", args.timeout, args.profile, kernel="previous")
        boot(args.arch, "offline", args.timeout, args.profile, kernel="current")
    else:
        boot(args.arch, "offline", args.timeout, args.profile)
