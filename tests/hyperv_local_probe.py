"""Smoke-test Linux build tools in a disposable directory. No ISO is used."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def arm(directory):
    """Run the equivalent of a return code check in the arm64 user emulator."""
    source = ".text\n.global _start\n_start:\n mov x0, #42\n mov x8, #93\n svc #0\n"
    subprocess.run(["aarch64-linux-gnu-as", "-o", "test.o", "-"], check=True,
                   cwd=directory, input=source.encode(), timeout=30)
    subprocess.run(["aarch64-linux-gnu-ld", "-o", "test", "test.o"], check=True,
                   cwd=directory, timeout=30)
    result = subprocess.run(["qemu-aarch64", "./test"], cwd=directory, timeout=30)
    require(result.returncode == 42, "The arm64 program returned the wrong result")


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


def system(directory, share):
    firmware = share / "OVMF"
    code = firmware / "OVMF_CODE_4M.fd"
    shutil.copyfile(firmware / "OVMF_VARS_4M.fd", directory / "vars.fd")
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "blank", "64M"],
                   check=True, cwd=directory, timeout=30)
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
                              stdin=subprocess.DEVNULL) as vm:
            try:
                child.close()
                with control.makefile("rwb") as stream:
                    monitor(stream)
                require(vm.wait(timeout=30) == 0, "Unexpected QEMU exit")
            finally:
                if vm.poll() is None:
                    vm.kill()
    subprocess.run(["qemu-img", "check", "-q", "blank"], cwd=directory, check=True, timeout=30)


def main():
    require(os.geteuid() != 0, "Use a regular account for QEMU")
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        arm(directory)
        print("ARM program passed.", flush=True)
        system(directory, Path(os.environ.get("QEMU_SHARE", "/usr/share")))
    print("QEMU monitor passed.", flush=True)


if __name__ == "__main__":
    main()
