"""Measure single-host build inputs and replies. No package setup or VM starts."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

import hyperv_local as host
import hyperv_local_builder as builder


REF = "9" * 40
BOOT = b"Passed both live boots. Local development image: out/amd64/blasto-core-amd64.iso"
DESKTOP = b"Passed both live boots. Local development image: out/desktop-amd64/blasto-desktop-amd64.iso"
HASH = b"4" * 64
REPORT = b"390309888 " + HASH + b"\n"


def archive(n=0, extra="another"):
    source = BytesIO()
    with tarfile.open(fileobj=source, mode="w", pax_headers={"comment": REF}) as stream:
        entries = ["scripts/build-iso", "scripts/check", "tests/hyperv_exchange.py",
                   "release/preview.py", "vm/images.sha512", "src/file.blasto"]
        names = {3: "/test", 4: "../file", 5: "x/../file", 6: "a\\b",
                 7: "C:/test", 8: ".git/config", 9: "out/test", 10: "docs/screenshots/a",
                 11: "a.ISO", 12: "a.deb", 13: "a.exe", 14: "a.zip", 15: "scripts/check"}
        if n == 16:
            entries.remove("scripts/build-iso")
        for name in entries + [names.get(n, extra)]:
            member = tarfile.TarInfo(name)
            if name.startswith("scripts/") and n != 17:
                member.mode = 0o755
            if n == 18 and name == "another":
                member.type = tarfile.SYMTYPE
                member.linkname = "scripts/check"
            if n == 19 and name == "another":
                member.mode = 0o4755
            if n == 20 and name == "release/preview.py":
                member.type = tarfile.DIRTYPE
            stream.addfile(member)
    return source.getvalue()


def evidence(n):
    paths = ("evidence/windows/dual-complete.png",
             "evidence/amd64/product-choices.png",
             "evidence/Blasto-OS-066-Windows-Screens.zip",
             "evidence/amd64/Blasto-OS-Product-Setup.zip",
             "evidence/arm64/Blasto-OS-Product-Setup.zip",
             "evidence/Blasto-OS-066-Windows-Screens-copy.ZIP")
    with patch.object(builder.subprocess, "check_output", return_value=archive(extra=paths[n])):
        try:
            builder.collect(REF)
        except ValueError:
            return 0
    return 1


def sources(n):
    data = archive(n)
    if n == 21:
        data = b""
    builder.validate(data, "a" * 40 if n == 1 else "main" if n == 2 else REF)


def result(n):
    log = {22: b"", 23: BOOT + b"\nfailed", 24: BOOT.replace(b"core", b"desktop")}.get(n, BOOT)
    counts = {25: 256 << 20, 26: (256 << 20) - 1, 27: 640 << 20, 28: (640 << 20) + 1}
    report = {29: REPORT[:-1], 30: REPORT + b"other\n", 31: REPORT.replace(HASH, b"4" * 63),
              32: REPORT.replace(HASH, b"Z" * 64), 33: REPORT[:-1] + b"\r\n"}.get(n, REPORT)
    if n in counts:
        report = str(counts[n]).encode() + b" " + HASH + b"\n"
    builder.receipt(log, report)


def desktop(n):
    if n == 61:
        builder.build(None, "", "", "windows-kit")
        return
    counts = {54: 640 << 20, 55: (640 << 20) + 1, 56: 1024 << 20, 57: (1024 << 20) + 1}
    profile = {58: "core", 59: "windows-kit"}.get(n, "desktop")
    log = BOOT if n == 53 else DESKTOP
    report = str(counts.get(n, 795664384)).encode() + b" " + HASH + b"\n"
    builder.receipt(log, report, profile)


def build(n):
    profile = "desktop" if n in (60, 62) else "core"
    count = 795664384 if profile == "desktop" else 390309888
    report = str(count).encode() + b" " + HASH + b"\n"
    data = archive()
    calls = []

    def run(arguments, source, timeout=180):
        assert arguments[:3] == ["--distribution", "BlastoProbe-example", "--user"]
        assert arguments[4:7] == ["--exec", "/usr/bin/env", "-i"]
        step = len(calls)
        calls.append(step)
        assert arguments[3] == ("root" if step == 0 else "builder")
        if profile == "desktop" and step == 2:
            assert arguments[-3:] == ["/usr/bin/python3", "-IB", "-"] and source == builder.ARTWORK
            if n == 62:
                raise ValueError("Simulated rendering failure")
            return b""
        if profile == "desktop" and step > 2:
            step -= 1
        if step == 0:
            assert source == builder.DEPS and b"--no-install-recommends" in source
            assert b"useradd " in source and b'rustup "$@"\n' in source and b"inkscape" not in source
            shell = arguments.index("/bin/sh")
            assert arguments[shell:] == ["/bin/sh", "-s"] + (["--", "inkscape"] if profile == "desktop" else [])
        elif step == 1:
            assert source == data and arguments[-2:] == [builder.EXTRACT, sha256(source).hexdigest()]
        elif step == 2:
            assert source == builder.COMPILERS and b" | sha256sum -c -" in source
        elif step == 3:
            assert source == (builder.BUILD_DESKTOP if n == 60 else builder.BUILD)
            assert source.splitlines()[-1] == b"scripts/build-iso amd64 " + profile.encode()
            assert b"--windows" not in source and b"PRODUCT" not in source
        else:
            assert step == 4 and source == builder.CHECK and b"verify.build_input(root, sys.argv[1])" in source
            assert arguments[-1] == profile
        if n == 35 + step:
            raise ValueError("Simulated WSL failure")
        return {3: (DESKTOP if n == 60 else BOOT) + b"\n", 4: report}.get(step, b"")

    with patch.object(builder.subprocess, "check_output", return_value=data) as git, redirect_stdout(StringIO()):
        try:
            size, digest = builder.build(run, "BlastoProbe-example", REF, profile)
        finally:
            git.assert_called_once_with([
                "git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar",
                REF, "--", ".", ":(exclude)docs/screenshots/**",
                ":(exclude,literal)evidence/Blasto-OS-066-Windows-Screens.zip",
                ":(exclude,literal)evidence/amd64/Blasto-OS-Product-Setup.zip"], timeout=90)
            assert len(calls) == {34: 5, 60: 6, 62: 3}.get(n, n - 34)
    assert size == count and digest == HASH.decode()


def failure(n):
    # Simulate terminal output containing paths or workflow commands. None
    # of it may pass through. A hint must never convert a failure to success.
    cases = [(b"", b"", "unknown unknown"),
             (b"compiler.tar.gz: OK", b"Could not resolve example", "toolchain network"),
             (b"blasto-hw-arm64.deb", b"command not found", "tools missing"),
             (b"one.blastospec | arm64 | 13 matched", b"AssertionError", "checks assertion"),
             (b"Windows signing checks passed.", b"curl: (22)", "inputs download"),
             (b"amd64 provision started,", b"timed out", "provision timeout"),
             (b"amd64 offline started,", b"Out of memory", "offline memory"),
             (b"amd64 offline passed in 15s", b"no space left on device", "export space"),
             (b"amd64 provision started,\namd64 live started,", b"Permission denied", "live permission"),
             (b"", b"No such file" + b"x" * 16384, "unknown unknown"),
             (b"compiler.tar.gz: OK", b"certificate verify failed", "toolchain certificate"),
             (b"", b"System call not implemented", "unknown unsupported")]
    out, err, label = cases[n]
    args = ["--distribution", "test", "--user", "builder", "--exec", "/bin/sh", "-s"]
    reply = host.subprocess.CompletedProcess(args, 1, b"::error::private\n" + out, b"\xffprivate " + err)
    stream = StringIO()
    with patch.dict(host.os.environ, {"SystemRoot": "root", "LOCALAPPDATA": "profile"}), \
            patch.object(host.subprocess, "run", return_value=reply), redirect_stdout(stream):
        try:
            host.wsl(args, builder.BUILD)
        except ValueError as exc:
            assert str(exc) == "WSL exited with status 1"
            assert stream.getvalue() == f"Build hint {label}\n"
            raise


def render(n):
    """Run the real WSL input with a small, local stand-in for brand-assets."""
    with TemporaryDirectory() as home:
        tool = Path(home) / "source/scripts/brand-assets"
        tool.parent.mkdir(parents=True)
        tool.write_text(r"""#!/usr/bin/python3 -I
from pathlib import Path
import sys
folder = Path(sys.argv[1])
assert len(sys.argv) == 2 and not list(folder.iterdir())
for filename in ("screen.png", "horizon.png", "lockup.png", "blasto-os.png"):
    (folder / filename).write_bytes(b"\x89PNG\r\n\x1a\n")
""" + {
            1: "sys.exit(1)\n",
            2: "(folder / 'screen.png').unlink()\n",
            3: "(folder / 'horizon.png').write_bytes(b'broken')\n",
            4: "(folder / 'lockup.png').write_bytes(b'\\x89PN')\n",
            5: "(folder / 'blasto-os.png').unlink()\n",
        }.get(n, ""))
        tool.chmod(0o700)
        check = subprocess.run([sys.executable, "-IB", "-"], input=builder.ARTWORK,
                               env={"HOME": home, "PATH": "/usr/bin:/bin"}, timeout=10, capture_output=True)
        return int(check.returncode == 0)


def measure(scenario):
    try:
        if scenario < 22:
            sources(scenario)
        elif scenario < 34:
            result(scenario)
        elif scenario < 40 or scenario in (60, 62):
            build(scenario)
        elif scenario < 52:
            failure(scenario - 40)
        else:
            desktop(scenario)
    except ValueError:
        return 0
    return 1
