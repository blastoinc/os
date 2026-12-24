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


def checks(arch, profile, sample, kernel, mode):
    source = (ROOT / "tests/guest-check").read_text()
    values = f"mode={mode} arch={arch} profile={profile} kernel={kernel} sample={'yes' if sample else 'no'}"
    return (values + " bash -s <<'BLASTOTEST'\n" + source +
            "BLASTOTEST\n" + "if [ $? -ne 0 ]; then printf 'BLASTO_%s_FAILED\\n' CHECK; fi\n").encode()


def poweroff(sock, screenshot=None):
    with sock:
        sock.settimeout(10)
        with sock.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("QMP handshake failed")
            commands = [{"execute": "qmp_capabilities"}]
            if screenshot:
                commands.append({"execute": "screendump", "arguments": {"filename": str(screenshot)}})
            commands.append({"execute": "system_powerdown"})
            for command in commands:
                sock.sendall(json.dumps(command).encode() + b"\n")
                while True:
                    reply = json.loads(stream.readline())
                    if "error" in reply:
                        raise RuntimeError(reply)
                    if "return" in reply:
                        break


def boot(arch, mode, timeout, profile="core", sample=0, kernel="none", repeat=False):
    directory = arch if profile == "core" else f"{profile}-{arch}"
    if profile == "recovery":
        directory = f"vm-recovery-{arch}"
    name = f"sample-{sample}" if sample else mode
    if repeat:
        name += "-repeat"
    if kernel != "none":
        name = kernel
    path = ROOT / "out" / directory / (name + ".log")
    path.parent.mkdir(exist_ok=True, parents=True)
    if mode == "provision" and (path.parent / f"{profile}.qcow2").exists():
        raise FileExistsError(f"Move {path.parent} aside first or use --offline-only.")
    qmp, child = socket.socketpair()
    with path.open("wb") as log, qmp, child:
        started = time.monotonic()
        proc = subprocess.Popen(
            ["scripts/vm", arch, mode], cwd=ROOT, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=dict(os.environ, BLASTO_QMP_FD=str(child.fileno()),
                     BLASTO_PROFILE=profile, BLASTO_DISPLAY="none"),
            pass_fds=(child.fileno(),),
        )
        child.close()
        print(f"{arch} {mode} started, see {path}", flush=True)
        sent = done = failed = False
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
                    if mode in ("offline", "live"):
                        if not sent and b"BLASTO_CONSOLE_READY" in data:
                            proc.stdin.write(checks(arch, profile, sample, kernel, mode))
                            proc.stdin.flush()
                            sent = True
                        if ready is None and b"BLASTO_SESSION_READY" in data:
                            ready = time.monotonic() - started
                        failed = b"BLASTO_CHECK_FAILED" in data
                        if not done and (failed or b"BLASTO_OFFLINE_OK" in data):
                            poweroff(qmp, path.with_suffix(".ppm") if profile == "desktop" else None)
                            done = True
                    else:
                        done = all(marker in data for marker in (
                            b"BLASTO_INSTALLING", b"BLASTO_DHCP", b"BLASTO_PROVISIONED"))
            if profile == "docker" and mode == "provision" and b"BLASTO_DOCKER_PASSED" not in data:
                raise RuntimeError(f"Docker smoke test failed, see {path}")
            if b"failed schema validation" in data:
                raise RuntimeError(f"Invalid cloud-config in {path}")
            if mode == "live" and b"BLASTO_LIVE_OVERLAY" not in data:
                raise RuntimeError(f"Live overlay missing, see {path}")
            if proc.wait(timeout=10) or not done or failed or (mode != "provision" and ready is None):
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
    return path, ready


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=["amd64", "arm64"])
    parser.add_argument("--profile", choices=["core", "desktop", "recovery", "docker"], default="core")
    parser.add_argument("--live", action="store_true", help="Boot only the generated ISO")
    parser.add_argument("--offline-only", action="store_true")
    parser.add_argument("--timeout", type=int, default=2400, help="seconds per boot")
    args = parser.parse_args()
    if args.live:
        if args.profile not in ("core", "desktop") or args.offline_only:
            parser.error("Use --live with core or desktop and no --offline-only")
        boot(args.arch, "live", args.timeout, args.profile)
        boot(args.arch, "live", args.timeout, args.profile, repeat=True)
        raise SystemExit(0)
    if not args.offline_only:
        boot(args.arch, "provision", args.timeout, args.profile)
    if args.profile == "recovery":
        if not args.offline_only:
            boot(args.arch, "offline", args.timeout, args.profile, kernel="previous")
        boot(args.arch, "offline", args.timeout, args.profile, kernel="current")
    else:
        boot(args.arch, "offline", args.timeout, args.profile)
