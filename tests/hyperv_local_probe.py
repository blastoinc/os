"""Smoke-test Linux build tools in a disposable directory. No ISO is used."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def execute(stage, args, directory, errors, source=None, expected=0):
    result = subprocess.run(args, cwd=directory, input=source, timeout=30,
                            stdout=subprocess.DEVNULL, stderr=errors)
    if result.returncode != expected:
        raise subprocess.CalledProcessError(result.returncode, stage)


def arm(directory, errors):
    """Run the equivalent of a return code check in the arm64 user emulator."""
    source = ".text\n.global _start\n_start:\n mov x0, #42\n mov x8, #93\n svc #0\n"
    execute("assemble", ["aarch64-linux-gnu-as", "-o", "test.o", "-"], directory, errors,
            source.encode())
    execute("link", ["aarch64-linux-gnu-ld", "-o", "test", "test.o"], directory, errors)
    execute("arm", ["qemu-aarch64", "./test"], directory, errors, expected=42)


def monitor(stream):
    """Use the same inherited socket as tests/boot.py."""
    def command(name):
        stream.write(json.dumps({"execute": name}).encode() + b"\n")
        stream.flush()
        for _ in range(16):
            message = json.loads(stream.readline(65536))
            if "event" not in message:
                return message["return"]
        raise ValueError("No monitor response")

    require("QMP" in json.loads(stream.readline(65536)), "Missing monitor greeting")
    command("qmp_capabilities")
    require(command("query-kvm")["enabled"] is False, "Expected software emulation")
    require(command("query-status")["running"] is True, "Expected running firmware")
    require(len(command("query-cpus-fast")) == 2, "Expected two virtual CPUs")
    command("quit")


def system(directory, errors):
    share = Path(os.environ.get("QEMU_SHARE", "/usr/share"))
    firmware = share / "OVMF"
    code = firmware / "OVMF_CODE_4M.fd"
    shutil.copyfile(firmware / "OVMF_VARS_4M.fd", directory / "vars.fd")
    execute("create", ["qemu-img", "create", "-q", "-f", "qcow2", "blank", "64M"],
            directory, errors)
    control, child = socket.socketpair()
    with control, child:
        control.settimeout(60)
        args = ["qemu-system-x86_64", "-nodefaults", "-no-reboot", "-display", "none",
                "-machine", "q35", "-cpu", "max", "-accel", "tcg,thread=single",
                "-smp", "2", "-m", "256", "-nic", "none", "-serial", "none",
                "-L", str(share / "qemu"),
                "-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                "-drive", "if=pflash,format=raw,file=vars.fd",
                "-drive", "if=none,id=os,format=qcow2,file=blank",
                "-device", "virtio-blk-pci,drive=os",
                "-chardev", f"socket,id=control,fd={child.fileno()}",
                "-mon", "chardev=control,mode=control"]
        with subprocess.Popen(args, cwd=directory, pass_fds=(child.fileno(),),
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors) as vm:
            try:
                child.close()
                with control.makefile("rwb") as stream:
                    monitor(stream)
                if vm.wait(timeout=30):
                    raise subprocess.CalledProcessError(vm.returncode, "system")
            finally:
                if vm.poll() is None:
                    vm.kill()
    execute("check", ["qemu-img", "check", "-q", "blank"], directory, errors)


def issue(errors):
    """Translate selected Linux errors to bounded labels, never print the text."""
    errors.seek(0)
    sample = errors.read(8192).lower()
    for fragment, label in ((b"operation not permitted", "denied"),
                            (b"permission denied", "denied"),
                            (b"function not implemented", "unsupported"),
                            (b"not supported", "unsupported"),
                            (b"invalid argument", "invalid"),
                            (b"no such file", "missing"),
                            (b"cannot allocate memory", "memory"),
                            (b"unable to reserve", "memory"),
                            (b"segmentation fault", "signal"),
                            (b"assertion", "assertion")):
        if fragment in sample:
            return label
    return "other"


def check(tool, name, directory):
    with tempfile.TemporaryFile(dir=directory) as errors:
        try:
            tool(directory, errors)
        except subprocess.CalledProcessError as exc:
            report = f"{exc.cmd} exit {exc.returncode}"
        except (TimeoutError, subprocess.TimeoutExpired):
            report = f"{name} timeout 0"
        except OSError as exc:
            report = f"{name} errno {exc.errno or 0}"
        except (ValueError, KeyError, TypeError):
            report = f"{name} response 0"
        else:
            return True
        print("probe", report, issue(errors), file=sys.stderr, flush=True)
    return False


def main():
    require(os.geteuid() != 0, "Use a regular account for QEMU")
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        first = check(arm, "arm", directory)
        if first:
            print("ARM program passed.", flush=True)
        second = check(system, "system", directory)
        if second:
            print("QEMU monitor passed.", flush=True)
    return 0 if first and second else 1


if __name__ == "__main__":
    sys.exit(main())
