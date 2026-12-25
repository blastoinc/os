#!/usr/bin/env python3
"""Test Linux GPG signing offline with a throwaway key. Needs no real credentials."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/sign-linux"
CHECK = ROOT / "packaging/signing/check.sh"


def fail(message):
    raise SystemExit(f"FAIL {message}")


def invoke(args, env, refuse=False):
    result = subprocess.run(args, cwd=ROOT, env=env, timeout=60, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if (result.returncode != 0) != refuse:
        fail(f"{args} exited {result.returncode}: {result.stdout[-800:]}")
    return result.stdout


def rejects(folder, expected, env, extra):
    output = invoke([TOOL, *extra], env, refuse=True)
    if expected not in output:
        fail(f"expected {expected!r} in: {output}")
    leftover = list(Path(folder).glob("*.asc")) + list(Path(folder).glob("Release.gpg"))
    leftover += [path for path in Path(folder).glob("InRelease")]
    if leftover:
        fail(f"left a signature after {expected}: {leftover}")


def fixture(folder):
    folder.mkdir()
    (folder / "blasto-desktop-amd64.iso").write_bytes(b"sample iso\n")
    (folder / "blasto-core-arm64.qcow2").write_bytes(b"sample disk\n")


def exercise(work):
    home = work / "keys"
    home.mkdir(mode=0o700)
    env = dict(os.environ, GNUPGHOME=str(home), HOME=str(work), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)

    def gpg(*args):
        return subprocess.check_output(
            ["gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
             "--passphrase", "test-only", *args],
            cwd=work, env=env, timeout=60, stdin=subprocess.DEVNULL)

    try:
        gpg("--quick-generate-key", "Blasto signing test <test@example.invalid>", "ed25519", "cert", "1d")
        fingerprint = ""
        for line in gpg("--with-colons", "--list-keys").decode().splitlines():
            if line.startswith("fpr:") and not fingerprint:
                fingerprint = line.split(":")[9]
        gpg("--quick-add-key", fingerprint, "ed25519", "sign", "1d")
        signed_env = dict(env,
                          LINUX_GPG_PRIVATE_KEY=gpg("--armor", "--export-secret-keys", fingerprint).decode(),
                          LINUX_GPG_PASSPHRASE="test-only",
                          LINUX_GPG_FINGERPRINT=fingerprint)

        signed = work / "signed"
        fixture(signed)
        invoke([TOOL, "artifacts", signed], signed_env)
        invoke([TOOL, "verify", signed], signed_env)
        for name in ("blasto-desktop-amd64.iso", "blasto-core-arm64.qcow2", "SHA256SUMS"):
            gpg("--verify", str(signed / f"{name}.asc"), str(signed / name))
        if not (signed / "blasto-release-key.asc").is_file():
            fail("missing public release key")
        (signed / "SHA256SUMS").write_bytes((signed / "SHA256SUMS").read_bytes() + b"changed\n")
        invoke([TOOL, "verify", signed], signed_env, refuse=True)

        mixed = work / "mixed"
        fixture(mixed)
        container = mixed / "blasto-cli-amd64.docker.tar"
        container.write_bytes(b"sample container\n")
        rows = []
        for path in (mixed / "blasto-core-arm64.qcow2", container, mixed / "blasto-desktop-amd64.iso"):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            rows.append(f"{digest}  {path.name}\n")
        (mixed / "SHA256SUMS").write_text("".join(sorted(rows, key=lambda row: row.split()[1])))
        invoke([TOOL, "artifacts", mixed], signed_env)
        invoke([TOOL, "verify", mixed], signed_env)
        if "blasto-cli-amd64.docker.tar" not in (mixed / "SHA256SUMS").read_text():
            fail("dropped the container checksum")
        if (mixed / "blasto-cli-amd64.docker.tar.asc").exists():
            fail("signed a container archive as a disk image")

        rejected = work / "rejected"
        fixture(rejected)
        for name in ("LINUX_GPG_PRIVATE_KEY", "LINUX_GPG_PASSPHRASE", "LINUX_GPG_FINGERPRINT"):
            missing = dict(signed_env)
            missing[name] = ""
            rejects(rejected, name, missing, ["artifacts", str(rejected)])
        rejects(rejected, "does not match LINUX_GPG_FINGERPRINT",
                dict(signed_env, LINUX_GPG_FINGERPRINT="0" * 40), ["artifacts", str(rejected)])
        rejects(rejected, "full 40-character fingerprint",
                dict(signed_env, LINUX_GPG_FINGERPRINT=fingerprint[24:]), ["artifacts", str(rejected)])
        (rejected / "blasto-desktop-amd64.iso").write_bytes(b"changed iso\n")
        (rejected / "SHA256SUMS").write_text("0" * 64 + "  blasto-desktop-amd64.iso\n")
        rejects(rejected, "SHA256SUMS does not match", signed_env, ["artifacts", str(rejected)])

        apt = work / "apt"
        apt.mkdir()
        (apt / "Release").write_text("Origin: Blasto\nLabel: Blasto OS\nSuite: trixie\n")
        invoke([TOOL, "apt", apt / "Release"], signed_env)
        invoke([TOOL, "verify-apt", apt / "Release"], signed_env)
        gpg("--verify", str(apt / "InRelease"))
        gpg("--verify", str(apt / "Release.gpg"), str(apt / "Release"))
        (apt / "Release").write_text("Origin: Other\n")
        invoke([TOOL, "verify-apt", apt / "Release"], signed_env, refuse=True)

        empty = dict(os.environ, PATH=os.environ["PATH"])
        for name in ("LINUX_GPG_PRIVATE_KEY", "LINUX_GPG_PASSPHRASE", "LINUX_GPG_FINGERPRINT"):
            empty.pop(name, None)
        output = invoke([CHECK], empty, refuse=True)
        if "these linux settings are missing" not in output:
            fail(f"unexpected missing-settings message: {output}")
        output = invoke([TOOL, "check"], empty, refuse=True)
        if "LINUX_GPG_PRIVATE_KEY" not in output:
            fail("release check did not fail closed")
        partial = dict(empty, LINUX_GPG_PRIVATE_KEY="private-fixture")
        output = invoke([CHECK], partial, refuse=True)
        if "LINUX_GPG_FINGERPRINT" not in output or "private-fixture" in output:
            fail("printed a saved setting")
        print("Signing checks passed.")
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, stdin=subprocess.DEVNULL,
                       timeout=30, check=False)


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("Use an unprivileged test account")
    os.umask(0o077)
    with TemporaryDirectory(prefix="blasto-linux-sign-") as tmp:
        exercise(Path(tmp).resolve())
