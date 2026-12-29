"""Exchange a synthetic sample between two jobs of a single manual Actions run.

Use the stock OpenSSL CMS command. GitHub supplies the sender and recipient
through immutable, run-scoped artifacts. Do not transfer a secret key, publish
a plaintext sample or accept a caller-selected path.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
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
                "RUNNER_OS": system, "RUNNER_ARCH": "X64", "BLASTO_TRIAL": "sample"}
    require(step in STEPS.get(system, ()) and all(env.get(k) == v for k, v in expected.items()),
            "Select the manual hosted sample on main.")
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


def seal(base, ctx):
    incoming(base / "recipient", ["recipient.pem"])
    certificate = base / "recipient" / "recipient.pem"
    cert = verified_cert(certificate, ctx)
    plain = base / "sample.bin"
    with plain.open("xb") as f:
        f.write(SAMPLE)
    out = base / "sealed"
    out.mkdir(mode=0o700)
    box = out / "packet.cms"
    openssl("cms", "-encrypt", "-binary", "-aes-256-gcm", "-outform", "DER",
            "-in", plain, "-out", box, "-recip", certificate,
            "-keyopt", "rsa_padding_mode:oaep", "-keyopt", "rsa_oaep_md:sha256",
            "-keyopt", "rsa_mgf1_md:sha256")
    require(ordinary(box) and len(SAMPLE) < box.stat().st_size < len(SAMPLE) + 8192, "Unexpected packet.")
    with (out / "checks.json").open("x") as f:
        json.dump(dict(ctx, recipient=cert, sha256=digest(plain)), f, sort_keys=True)
    incoming(out, ["checks.json", "packet.cms"])


def receive(base, ctx):
    incoming(base / "recipient", ["recipient.pem"])
    incoming(base / "sealed", ["packet.cms", "checks.json"])
    cert = base / "recipient" / "recipient.pem"
    key = base / "private.pem"
    box = base / "sealed" / "packet.cms"
    note = box.with_name("checks.json")
    require(ordinary(key) and len(SAMPLE) < box.stat().st_size < len(SAMPLE) + 8192 and
            note.stat().st_size <= 1024, "Unexpected packet.")
    expected = dict(ctx, recipient=verified_cert(cert, ctx), sha256=hashlib.sha256(SAMPLE).hexdigest())
    require(json.loads(note.read_bytes()) == expected, "Unexpected run or sample.")
    result = base / "received.bin"
    require(not result.exists() and not result.is_symlink(), "Expected an empty destination.")
    try:
        openssl("cms", "-decrypt", "-binary", "-inform", "DER", "-in", box,
                "-out", result, "-recip", cert, "-inkey", key)
        require(ordinary(result) and result.read_bytes() == SAMPLE, "Unexpected sample bytes.")
    finally:
        result.unlink(missing_ok=True)


def forget(base):
    key = base / "private.pem"
    if key.exists() or key.is_symlink():
        require(ordinary(key), "Unexpected key location.")
        key.unlink()


def artifact(items, name):
    files = [f for f in items["artifacts"] if f["name"] == name]
    if not files:
        return False
    require(len(files) == 1 and files[0]["expired"] is False and
            0 < files[0]["size_in_bytes"] < 2 * 1024 * 1024, "Unexpected artifact.")
    return True


def wait_for_peer(ctx, system):
    kind = "sealed" if system == "Windows" else "recipient"
    name = f"hv-{kind}-{ctx['run']}-{ctx['attempt']}"
    path = f"repos/{REPO}/actions/runs/{ctx['run']}/artifacts?name={name}"
    # Only this step gets the read-only Actions token. The pinned download
    # action checks the artifact digest and is scoped to the current run.
    limit = time.monotonic() + 480
    while time.monotonic() < limit:
        p = subprocess.run(["gh", "api", path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=30)
        require(p.returncode == 0, "Could not check the current run.")
        if artifact(json.loads(p.stdout), name):
            return
        time.sleep(10)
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
        print("Removed the temporary recipient key.")
    elif step == "key":
        make_key(base, ctx)
        print("Prepared a public certificate for this run.")
    elif step == "seal":
        seal(base, ctx)
        print("Sealed the synthetic sample for the Windows job.")
    elif step == "open":
        try:
            receive(base, ctx)
        finally:
            forget(base)
        print("Verified all 1048576 sample bytes on Windows.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else "")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        sys.exit("Manual transfer failed. " + type(e).__name__)
