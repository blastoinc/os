#!/usr/bin/env python3
"""Unplug the scanned disk after confirmation and compare the entire replacement."""
import argparse
import json
from pathlib import Path
import runpy
import socket
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def marker(path):
    # A sparse occupied disk, including data outside ordinary filesystem labels.
    with path.open("xb") as out:
        for offset in (0, 1024 * 1024, 2 * 1024**3, 4 * 1024**3 - 512):
            out.seek(offset)
            out.write(b"Preserve this disk.\n")
        out.truncate(4 * 1024**3)


def exercise(parent, console):
    parent.settimeout(180)
    with parent.makefile("rb") as stream:
        removed = False

        def reply():
            nonlocal removed
            result = json.loads(stream.readline())
            if "error" in result or result.get("event") == "DEVICE_UNPLUG_GUEST_ERROR":
                raise RuntimeError(result)
            if result.get("event") == "DEVICE_DELETED" and result["data"].get("device") == "first":
                removed = True
            return result

        def execute(command, **args):
            parent.sendall(json.dumps({"execute": command, "arguments": args}).encode() + b"\n")
            while "return" not in reply():
                pass

        if "QMP" not in reply():
            raise RuntimeError("QMP handshake failed")
        execute("qmp_capabilities")
        console.wait(b"BLASTO_CONSOLE_READY")
        console.send(b"stty -echo; export TERM=dumb")
        console.send(b"before=$(cat /sys/block/vda/diskseq) && test -n \"$before\" "
                     b"|| printf 'BLASTO_%s_FAILED\\n' TEST")
        console.send(b"if blasto-install --preview-account; then printf 'BLASTO_%s_FAILED\\n' TEST; "
                     b"else printf 'BLASTO_%s_STOPPED\\n' INSTALLER; fi")
        answer = console.wait(rb"(?:^|[\r\n])(INSTALL vda [0-9a-f]{8})\r?\n").group(1)
        console.send(answer)
        console.wait(b"Creating the EFI partition and Btrfs filesystem")
        execute("device_del", id="first")
        while not removed:
            reply()
        execute("device_add", driver="virtio-blk-pci", drive="occupied", id="second",
                bus="diskport", serial="BLASTO-TARGET")
        console.wait(b"BLASTO_INSTALLER_STOPPED")
        # Linux can keep the old vd name reserved while the exclusive
        # descriptor is open. Require a new kernel identity in either case.
        console.send(b"for i in {1..90}; do "
                     b"second=$(lsblk -dno NAME,SERIAL | awk '$2==\"BLASTO-TARGET\" {print $1}'); "
                     b'if [[ $second =~ ^vd[a-z]+$ ]]; then '
                     b'after=$(cat "/sys/block/$second/diskseq") && '
                     b'[[ $after =~ ^[0-9]+$ && $after != "$before" ]] && break; fi; sleep 1; done; '
                     b'[[ $second =~ ^vd[a-z]+$ && $after =~ ^[0-9]+$ && $after != "$before" ]] && '
                     b"printf 'BLASTO_%s_ATTACHED\\n' SECOND || printf 'BLASTO_%s_FAILED\\n' TEST")
        console.wait(b"BLASTO_SECOND_ATTACHED")
        execute("system_powerdown")
        console.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    out = ROOT / "out"
    with tempfile.TemporaryDirectory(prefix="replace-", dir=out) as name:
        folder = Path(name)
        marker(folder / "original.raw")
        marker(folder / "occupied.raw")
        subprocess.run(["qemu-img", "create", "-f", "qcow2", folder / "test.qcow2", "4G"], check=True)
        parent, channel = socket.socketpair()
        with parent, channel, (out / f"replace-{args.arch}.log").open("wb") as log:
            proc = VM["launch"](args.arch, "core", folder, True, channel, swap=True)
            channel.close()
            try:
                exercise(parent, VM["Serial"](proc, log, args.timeout))
                if proc.wait(timeout=20):
                    raise RuntimeError("Emulator failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        subprocess.run(["qemu-img", "compare", "-s", "-f", "raw", "-F", "raw",
                        folder / "occupied.raw", folder / "original.raw"], check=True)
        print(f"Disk replacement stopped installation and preserved every byte on {args.arch}")


if __name__ == "__main__":
    main()
