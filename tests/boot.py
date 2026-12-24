#!/usr/bin/env python3
"""Exercise a disposable Blasto OS disk through its actual serial console."""
import argparse
import json
import os
from pathlib import Path
import selectors
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
CHECK = """bash -se <<'BLASTOTEST'
set -o pipefail
test "$(id -un)" = blasto
test "$(id -u)" != 0
test "$(dpkg --print-architecture)" = ARCH
test ! -e /dev/disk/by-label/CIDATA
test "$(ls /sys/class/net)" = lo
test "$(hello)" = 'Hello, world!'
test "$(dpkg-query -W -f='${Status}' blasto-hw)" = 'install ok installed'
if command -v rustc || command -v blasto; then exit 1; fi
blasto-hw | grep -F '[absent]'
/usr/lib/blasto/adviser present blocked untested unknown | grep -F '[switch]'
blasto-status
test ! -e /usr/lib/snapd/snapd
test ! -e /usr/sbin/sshd
printf 'BLASTO_%s_OK\\n' OFFLINE
BLASTOTEST
"""


def poweroff(sock):
    with sock:
        sock.settimeout(10)
        with sock.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("QMP handshake failed")
            for command in ("qmp_capabilities", "system_powerdown"):
                sock.sendall(json.dumps({"execute": command}).encode() + b"\n")
                while True:
                    reply = json.loads(stream.readline())
                    if "error" in reply:
                        raise RuntimeError(reply)
                    if "return" in reply:
                        break


def boot(arch, mode, timeout):
    path = ROOT / "out" / arch / (mode + ".log")
    path.parent.mkdir(exist_ok=True, parents=True)
    qmp, child = socket.socketpair()
    with path.open("wb") as log, qmp, child:
        started = time.monotonic()
        proc = subprocess.Popen(
            ["scripts/vm", arch, mode], cwd=ROOT, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=dict(os.environ, BLASTO_QMP_FD=str(child.fileno())), pass_fds=(child.fileno(),),
        )
        child.close()
        print(f"{arch} {mode} started, see {path}", flush=True)
        sent = done = False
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
                    if mode == "offline":
                        if not sent and b"BLASTO_CONSOLE_READY" in data:
                            proc.stdin.write(CHECK.replace("ARCH", arch).encode())
                            proc.stdin.flush()
                            sent = True
                        if not done and b"BLASTO_OFFLINE_OK" in data:
                            poweroff(qmp)
                            done = True
                    else:
                        done = all(marker in data for marker in (
                            b"BLASTO_INSTALLING", b"BLASTO_DHCP", b"BLASTO_PROVISIONED"))
            if b"failed schema validation" in data:
                raise RuntimeError(f"Invalid cloud-config in {path}")
            if proc.wait(timeout=10) or not done:
                raise RuntimeError(f"{arch} {mode} failed, see {path}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        print(f"{arch} {mode} passed in {time.monotonic()-started:.1f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=["amd64", "arm64"])
    parser.add_argument("--offline-only", action="store_true")
    parser.add_argument("--timeout", type=int, default=420, help="seconds per boot")
    args = parser.parse_args()
    if not args.offline_only:
        boot(args.arch, "provision", args.timeout)
    boot(args.arch, "offline", args.timeout)
