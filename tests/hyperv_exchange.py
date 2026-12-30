"""Transfer the synthetic sample or a freshly built Linux Core ISO between hosted jobs.

Use stock OpenSSL CMS. Both runners and GitHub's artifact service must be trusted.
Use fixed paths. The only uploads are the temporary public certificate, encrypted
packet and public checksums. Never accept a Windows setup kit or a user path.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time

REPO = "blastoinc/os"
SAMPLE = bytes(range(256)) * 4096
STEPS = {"Windows": ("key", "wait", "open", "forget"), "Linux": ("wait", "seal")}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def context(env, system, step):
    expected = {"GITHUB_REPOSITORY": REPO, "GITHUB_EVENT_NAME": "workflow_dispatch",
                "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main",
                "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                "RUNNER_OS": system, "RUNNER_ARCH": "X64"}
    require(env.get("BLASTO_TRIAL") in ("sample", MEDIA) and step in STEPS.get(system, ()) and
            all(env.get(k) == v for k, v in expected.items()),
            "Select the manual hosted test on main.")
    for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
        require(re.fullmatch("[1-9][0-9]{0,18}", env.get(k, "")), "Missing run identity.")
    require(re.fullmatch("[a-f0-9]{40}", env.get("GITHUB_SHA", "")), "Missing commit.")
    return {"commit": env["GITHUB_SHA"], "run": env["GITHUB_RUN_ID"],
            "attempt": env["GITHUB_RUN_ATTEMPT"], "trial": env["BLASTO_TRIAL"]}


def subject(ctx):
    return "blasto-" + hashlib.sha256(json.dumps(ctx, sort_keys=True).encode()).hexdigest()[:48]


def openssl(*args):
    p = subprocess.run(["openssl", *args], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    require(p.returncode == 0, "OpenSSL could not complete the selected operation.")
    return p.stdout


def ordinary(file):
    return (file.is_file() and not file.is_symlink() and file.resolve() == file
            and file.stat().st_nlink == 1)


def incoming(directory, names):
    require(directory.is_dir() and directory.resolve() == directory and
            sorted(p.name for p in directory.iterdir()) == sorted(names) and
            all(ordinary(directory / n) for n in names), "Unexpected artifact layout.")


def verified_cert(certificate, ctx):
    require(ordinary(certificate) and 0 < certificate.stat().st_size <= 8192,
            "Expected one recipient certificate.")
    data = certificate.read_bytes().replace(b"\r\n", b"\n")
    canonical = openssl("x509", "-in", certificate, "-outform", "PEM")
    require(canonical.replace(b"\r\n", b"\n") == data,
            "Expected only the public certificate.")
    openssl("x509", "-in", certificate, "-noout", "-checkend", "60")
    name = openssl("x509", "-in", certificate, "-noout", "-subject", "-nameopt", "RFC2253").strip()
    require(name == ("subject=CN=" + subject(ctx)).encode(), "Certificate for a different run.")
    return hashlib.sha256(data).hexdigest()


def make_key(base, ctx):
    key = base / "private.pem"
    require(not key.exists() and not key.is_symlink(), "Expected a fresh temporary directory.")
    folder = base / "recipient"
    folder.mkdir(mode=0o700)
    certificate = folder / "recipient.pem"
    openssl("req", "-x509", "-newkey", "rsa:3072", "-noenc", "-sha256", "-days", "1",
            "-subj", "/CN=" + subject(ctx), "-addext", "basicConstraints=critical,CA:FALSE",
            "-addext", "keyUsage=critical,keyEncipherment", "-addext", "extendedKeyUsage=emailProtection",
            "-keyout", key, "-out", certificate)
    incoming(folder, ["recipient.pem"])
    verified_cert(certificate, ctx)
    require(ordinary(key), "Missing temporary key.")


def digest(file):
    with file.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


MEDIA = "core-live"
LOW, HIGH = 256 * 1024**2, 640 * 1024**2
LABEL = re.compile(rb"BLASTO_LIVE_[A-F0-9]{20}")
ISO = "blasto-core-amd64.iso"


def check_size(count, trial):
    require(type(count) is int and ((trial == "sample" and count == len(SAMPLE)) or
            (trial == MEDIA and LOW <= count <= HIGH)), "Unexpected transfer size.")


def volume_size(count, profile):
    if profile == "core":
        check_size(count, MEDIA)
    else:
        require(profile == "desktop" and type(count) is int and HIGH < count <= 1024 * 1024**2,
                "Expected a standard Desktop ISO size.")


def check_iso(file, profile="core"):
    require(ordinary(file), "Expected a local ISO.")
    volume_size(file.stat().st_size, profile)
    with file.open("rb") as stream:
        stream.seek(16 * 2048)
        header = stream.read(2048)
    require(header[:7] == b"\x01CD001\x01" and LABEL.fullmatch(header[40:72]),
            "Expected the standard Blasto live volume.")


def build_input(repo, profile="core"):
    # Test a new standard build, never media from a release or a dual-boot job.
    out = repo / "out"
    require(profile in ("core", "desktop"), "Only standard Linux media.")
    for route in ("dual-core-amd64", "dual-desktop-amd64", "windows-kits"):
        require(not (out / route).exists() and not (out / route).is_symlink(),
                "Use a clean job without Windows setup files.")
    folder = "amd64" if profile == "core" else "desktop-amd64"
    source = out / folder / ("blasto-" + profile + "-amd64.iso")
    check_iso(source, profile)
    note = source.with_suffix(".iso.sha256")
    before = digest(source)
    require(ordinary(note) and note.stat().st_size < 128 and
            note.read_bytes() == (before + "  " + source.name + "\n").encode(),
            "Expected the digest from the two Linux live boots.")
    # The ordinary preview inspector checks the EFI layout, ties the volume
    # to all three boot files and rejects Windows and product setup media.
    sys.path.insert(0, str(repo / "release"))
    import preview
    require(preview.ROOT == repo, "Expected the same checkout.")
    with tempfile.TemporaryDirectory() as temp:
        preview.payload(source, "amd64", profile, Path(temp), windows=False)
    require(before == digest(source), "Image changed during inspection.")
    return source


def validate_packet(box, count):
    require(ordinary(box) and count < box.stat().st_size < count + 8192, "Unexpected packet.")


def write_input(base, ctx):
    if ctx["trial"] == MEDIA:
        return build_input(Path(__file__).resolve().parents[1])
    require(ctx["trial"] == "sample", "Unknown data selection.")
    plain = base / "sample.bin"
    with plain.open("xb") as f:
        f.write(SAMPLE)
    return plain


def seal(base, ctx):
    incoming(base / "recipient", ["recipient.pem"])
    certificate = base / "recipient" / "recipient.pem"
    cert = verified_cert(certificate, ctx)
    plain = write_input(base, ctx)
    size = plain.stat().st_size
    check_size(size, ctx["trial"])
    checksum = digest(plain)
    out = base / "sealed"
    out.mkdir(mode=0o700)
    box = out / "packet.cms"
    openssl("cms", "-encrypt", "-binary", "-aes-256-gcm", "-outform", "DER",
            "-in", plain, "-out", box, "-recip", certificate,
            "-keyopt", "rsa_padding_mode:oaep", "-keyopt", "rsa_oaep_md:sha256",
            "-keyopt", "rsa_mgf1_md:sha256")
    validate_packet(box, size)
    require(digest(plain) == checksum, "Test input changed.")
    with (out / "checks.json").open("x") as f:
        json.dump(dict(ctx, recipient=cert, sha256=checksum, size=size), f, sort_keys=True)
    incoming(out, ["checks.json", "packet.cms"])


def receive(base, ctx):
    incoming(base / "recipient", ["recipient.pem"])
    incoming(base / "sealed", ["packet.cms", "checks.json"])
    cert = base / "recipient" / "recipient.pem"
    key = base / "private.pem"
    box = base / "sealed" / "packet.cms"
    note = box.with_name("checks.json")
    require(ordinary(key) and note.stat().st_size <= 1024, "Unexpected packet.")
    record = json.loads(note.read_bytes())
    require(type(record) is dict, "Expected a transfer record.")
    count = record.get("size")
    check_size(count, ctx["trial"])
    validate_packet(box, count)
    check = record.get("sha256")
    require(type(check) is str and re.fullmatch("[0-9a-f]{64}", check), "Missing SHA-256.")
    expected = dict(ctx, recipient=verified_cert(cert, ctx), size=count, sha256=check)
    require(record == expected, "Unexpected run metadata.")
    result = base / "received.bin"
    final = base / ISO
    require(all(not p.exists() and not p.is_symlink() for p in (result, final)), "Occupied destination.")
    try:
        openssl("cms", "-decrypt", "-binary", "-inform", "DER", "-in", box,
                "-out", result, "-recip", cert, "-inkey", key)
        require(ordinary(result) and result.stat().st_size == count and digest(result) == check,
                "Received bytes do not match the input.")
        if ctx["trial"] == MEDIA:
            check_iso(result)
            # No final ISO path until OpenSSL, SHA-256 and the volume checks pass.
            os.link(result, final)
        else:
            require(result.read_bytes() == SAMPLE, "Unexpected sample bytes.")
    finally:
        result.unlink(missing_ok=True)


def forget(base):
    key = base / "private.pem"
    if key.exists() or key.is_symlink():
        require(ordinary(key), "Unexpected key location.")
        key.unlink()


def artifact(items, name, limit=2 * 1024**2):
    files = [f for f in items["artifacts"] if f["name"] == name]
    if not files:
        return False
    require(len(files) == 1 and files[0]["expired"] is False and
            type(files[0]["size_in_bytes"]) is int and 0 < files[0]["size_in_bytes"] < limit, "Unexpected artifact.")
    return True


def read_api(path):
    for attempt in range(3):
        try:
            p = subprocess.run(["gh", "api", path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=30)
            if p.returncode == 0:
                return json.loads(p.stdout)
        except subprocess.TimeoutExpired:
            pass
        if attempt < 2:
            time.sleep(5)
    raise ValueError("Could not check the current run.")


def check_builder(info):
    # A failed Linux build cannot produce an acceptable result. Do not occupy
    # a hosted Windows runner for the remainder of the entire build timeout.
    builds = [j for j in info["jobs"] if j["name"] == "sender"]
    require(len(builds) <= 1 and all(j["status"] != "completed" or
            j["conclusion"] == "success" for j in builds), "The Linux job did not succeed.")


def wait_for_peer(ctx, system):
    kind = "sealed" if system == "Windows" else "recipient"
    name = f"hv-{kind}-{ctx['run']}-{ctx['attempt']}"
    path = f"repos/{REPO}/actions/runs/{ctx['run']}/artifacts?name={name}"
    # Only this step gets the read-only Actions token. The pinned download
    # action checks the artifact digest and is scoped to the current run.
    large = kind == "sealed" and ctx["trial"] == MEDIA
    limit = time.monotonic() + (90 * 60 if large else 480)
    while time.monotonic() < limit:
        ready = artifact(read_api(path), name, HIGH + 1024**2 if large else 2 * 1024**2)
        if large:
            jobs = f"repos/{REPO}/actions/runs/{ctx['run']}/attempts/{ctx['attempt']}/jobs"
            check_builder(read_api(jobs))
        if ready:
            return
        time.sleep(30 if large else 10)
    raise ValueError("The other job did not finish in time.")


def main(step):
    system = platform.system()
    ctx = context(os.environ, system, step)
    if step == "wait":
        return wait_for_peer(ctx, system)
    base = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True) / "hv-exchange"
    if step == "key":
        base.mkdir(mode=0o700)
    if step == "forget" and not base.exists():
        return
    require(base.is_dir() and base.resolve() == base, "Unexpected temporary directory.")
    if step == "forget":
        forget(base)
        iso = base / ISO
        if iso.exists():
            require(ctx["trial"] == MEDIA and ordinary(iso), "Unexpected cleanup target.")
            iso.unlink()
            print("Removed the temporary Core ISO.")
        print("Removed the temporary recipient key.")
    elif step == "key":
        make_key(base, ctx)
        print("Prepared a public certificate for this run.")
    elif step == "seal":
        seal(base, ctx)
        if ctx["trial"] == MEDIA:
            print("Sealed the standard Core ISO for the Windows job.")
        else:
            print("Sealed the synthetic sample for the Windows job.")
    elif step == "open":
        try:
            receive(base, ctx)
        finally:
            forget(base)
        if ctx["trial"] == MEDIA:
            print("Verified the Core ISO before Hyper-V startup.", digest(base / ISO))
        else:
            print("Verified all 1048576 sample bytes on Windows.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else "")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        sys.exit("Manual transfer failed. " + type(e).__name__)
