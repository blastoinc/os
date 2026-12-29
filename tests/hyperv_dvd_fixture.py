"""Measure job selection and exercise the DVD checks without Windows or a network."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch
import lzma
import tarfile

from arm_dispatch_fixture import CPUS, EVENTS, MODES, REFS, enabled, require, workflow
import hyperv_media as dvd


def route(event, ref, cpu, mode, transfer, action):
    doc = workflow()
    require(set(doc["on"]) == {"workflow_dispatch"}, "Use a manual workflow")
    if EVENTS[event] not in doc["on"]:
        return 0
    option = doc["on"]["workflow_dispatch"]["inputs"]["hyperv_dvd"]
    require(option["type"] == "choice" and option["options"] == ["skip", "prepare", "boot"] and
            option["default"] == "skip" and option["required"] == "false", "Require explicit selection")
    kind, name = REFS[ref]
    context = {"github.event_name": EVENTS[event], "github.ref_type": kind, "github.ref": name,
               "inputs.guest_cpu": CPUS[cpu], "inputs.package_check": MODES[mode],
               "inputs.preview_hosts": ("skip", "verify", "")[transfer],
               "inputs.hyperv_dvd": ("skip", "prepare", "boot", "")[action]}
    check = doc["jobs"]["check"]
    job = doc["jobs"]["hyperv-dvd"]
    layout, = (s for s in check["steps"] if s.get("id") == "dvd")
    guard, = (s for s in check["steps"] if s.get("name") == "Refuse invalid Hyper-V selections")
    require(guard["run"].strip().endswith("exit 1") and
            layout["run"].splitlines()[-1] == "python3 -IB tests/hyperv_media.py layout", "Layout controls")
    require(job["needs"] == "check" and job["runs-on"] == "windows-2022" and
            doc["permissions"] == {"contents": "read"} and "permissions" not in job, "Read-only access")
    checkout, run = job["steps"]
    require(checkout["uses"] == doc["jobs"]["windows-setup"]["steps"][0]["uses"] and
            checkout["with"]["persist-credentials"] == "false" and
            run["run"] == "tests/windows/hyperv-dvd.ps1" and run["shell"] == "pwsh", "Guest command")
    require(run["env"] == {"BLASTO_HOSTED": "${{ runner.environment }}", "DVD_MODE": "${{ inputs.hyperv_dvd }}",
                           "DVD_LAYOUT": "${{ needs.check.outputs.dvd_layout }}",
                           "DVD_SHA": "${{ needs.check.outputs.dvd_sha }}"} and
            check["outputs"]["dvd_layout"] == "${{ steps.dvd.outputs.layout }}" and
            check["outputs"]["dvd_sha"] == "${{ steps.dvd.outputs.sha }}", "DVD inputs")
    selected = enabled(layout, context)
    require(enabled(job, context) == selected and enabled(checkout, context) and enabled(run, context),
            "Producer and consumer must agree")
    blocked = enabled(guard, context)
    if selected:
        require(not blocked and enabled(check, context) and not enabled(check["steps"][0], context),
                "Unexpected guest selection")
        return action
    # An ARM device-only run can skip the entire build job.
    return 3 if blocked and enabled(check, context) else 0


def transcript(case):
    nonce = "a1" * 16
    start = "BLASTO_DVD_AMD64_UEFI"
    done = "BLASTO_DVD hyperv " + nonce
    lines = (
        [start, done], ["UEFI", start, "", done, "Power down"], [], [start], [done],
        [done, start], [start, start, done], [start, done, done], [start, done[:-1] + "2"],
        [start, done.replace("hyperv", "qemu")], [start, done.upper()], [start, done + " "],
        [start, "BLASTO_DVD bus", done], [start, "BLASTO_DVD writable"], [start, "BLASTO_DVD hv_storvsc"],
        ["efi " + start, done], [start, "echo " + done], [start, done], [start, done], [start, done],
    )[case]
    data = ("\r\n".join(lines) + "\r\n").encode()
    if case == 17:
        nonce = nonce[:31]
    if case >= 18:
        data = data.ljust(128 * 1024 + case - 18, b"Q")
    dvd.verify(data, nonce)


def member(name, data):
    header = (name.ljust(16) + " " * 32 + str(len(data)).ljust(10) + "\x60\n").encode()
    return header + data + (b"\n" if len(data) % 2 else b"")


def archive(case):
    payload = BytesIO()
    key = "input.ko.xz"
    with tarfile.open(fileobj=payload, mode="w:xz", preset=0) as tar:
        f = tarfile.TarInfo(key)
        content = lzma.compress(b"module", preset=0)
        f.size = len(content)
        if case == 6:
            f.type = tarfile.SYMTYPE
            f.linkname = "module"
            f.size = 0
        tar.addfile(f, BytesIO(content))
        if case == 7:
            tar.addfile(f, BytesIO(content))
    label = "payload.tar" if case == 4 else "data.tar.xz"
    raw = (b"!<arch>\n" + member("debian-binary", b"2.0\n") + member("control.tar.xz", b"x") +
           member(label, payload.getvalue()))
    if case == 3:
        raw = raw[1:]
    if case == 9:
        raw = raw[:56] + b"9999999999" + raw[66:]
    digest = sha256(raw).hexdigest()
    with patch.object(dvd, "SLOTS", {"fixture": 7 if case == 8 else 6}):
        result = dvd.payload(raw, "0" * 64 if case == 1 else digest, len(raw) + int(case == 2),
                             {"missing" if case == 5 else key: "fixture"})
        require(result == {"fixture": b"module"}, "Expected the original module")


def layout(case):
    with patch.object(dvd, "SLOTS", {"kernel": 96}):
        field = dvd.placeholder("kernel")
        raw = dvd.TOKEN + field
        if case == 4:
            raw = field
        if case == 5:
            raw += dvd.TOKEN
        if case == 6:
            raw = raw[:-1]
        if case == 7:
            raw += field
        text, digest = dvd.encode(raw)
        if case == 1:
            digest = "0" * 64
        if case == 2:
            text = text[:-4]
        if case == 3:
            text = b64encode(lzma.compress(raw) + b"!").decode()
        if case == 8:
            text = "?" + text
        if case == 9:
            text = "X" * 24001
        with patch.object(dvd, "MAX_SIZE", len(raw) if case == 10 else 2048):
            require(dvd.decode(text, digest) == raw, "Optical layout round trip")


def measure(scenario):
    try:
        if scenario < 20:
            transcript(scenario)
        elif scenario < 30:
            archive(scenario - 20)
        elif scenario < 41:
            layout(scenario - 30)
        elif scenario == 41:
            require(len(dvd.packages()) == 3, "Debian kernel, BusyBox and GRUB")
        else:
            def offline(*unused):
                raise RuntimeError("Never fetch for a bad challenge")

            token = "g" * 32 if scenario == 42 else "b" * 32
            dvd.assemble(dvd.TOKEN * (1 if scenario == 42 else 2 if scenario == 43 else 0), token, offline)
    except (ValueError, lzma.LZMAError):
        return 0
    return 1
