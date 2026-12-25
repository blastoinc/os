#!/usr/bin/env python3
"""Authenticate local candidate metadata with throwaway test certificates. No publishing."""
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory


TOOL = Path(__file__).resolve().parents[1] / "scripts/download-index"
TAG = "v0.0.0-test.1"


def exercise(work, paths):
    home = work / "gpg"
    home.mkdir(mode=0o700)
    env = dict(os.environ, HOME=str(work), GNUPGHOME=str(home), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)
    report = work / "test-release"
    ring = work / "test.pgp"
    other = work / "other.pgp"

    def invoke(*cmd, refuse=False, timeout=60):
        result = subprocess.run(cmd, cwd=work, env=env, timeout=timeout,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if (result.returncode != 0) != refuse:
            raise RuntimeError(f"{cmd[0]} returned {result.returncode}: {result.stderr[-500:]!r}")
        if refuse:
            assert b"Verified the publisher" not in result.stdout
        return result.stdout

    def gpg(*args):
        return invoke("gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
                      "--passphrase", "", *args)

    def check(*files, certificate=ring, tag=TAG, refuse=False, complete=False):
        args = ["--version", tag, "--index", report, "--keyring", certificate]
        if complete:
            args.append("--all")
        output = invoke(TOOL, "verify", *args, *files, refuse=refuse, timeout=900)
        if not refuse:
            assert f"Verified the publisher signature and {len(files)} selected".encode() in output

    # Only mutate these synthetic downloads. Extra command-line inputs are read-only.
    sample = not paths
    if sample:
        paths = [work / "blasto-desktop-arm64.iso", work / "blasto-cli-amd64.docker.tar"]
        for path in paths:
            path.write_bytes(("test payload for " + path.name).encode("ascii"))

    invoke(TOOL, "prepare", "--version", TAG, "--index", report, *paths, timeout=900)
    try:
        for name, cert in (("index", ring), ("other", other)):
            email = f"{name}@example.invalid"
            gpg("--quick-generate-key", f"Temporary download test <{email}>", "ed25519", "sign", "1d")
            cert.write_bytes(gpg("--export", email))
        sums = report / "SHA256SUMS"
        signature = report / "SHA256SUMS.asc"
        check(paths[0], refuse=True)
        gpg("--local-user", "index@example.invalid", "--armor", "--output", signature,
            "--detach-sign", sums)
        check(*paths, complete=True)
        check(paths[0])
        if len(paths) > 1:
            check(paths[0], complete=True, refuse=True)
        check(paths[0], tag="v0.0.1", refuse=True)
        check(paths[0], certificate=other, refuse=True)
        untrusted = report / "publisher.asc"
        untrusted.write_bytes(ring.read_bytes())
        check(paths[0], certificate=untrusted, refuse=True)
        for changed in (sums, report / "downloads.json", signature):
            original = changed.read_bytes()
            changed.write_bytes(b"damaged")
            check(paths[0], refuse=True)
            changed.write_bytes(original)
        if sample:
            paths[0].write_bytes(b"x" * paths[0].stat().st_size)
            check(paths[0], refuse=True)
        print(f"Checked one file and all {len(paths)} downloads. "
              "Rejected wrong publishers, altered metadata, missing signatures and wrong versions.")
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, stdin=subprocess.DEVNULL,
                       check=False, timeout=30)


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("Use an unprivileged test account")
    os.umask(0o077)
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp), [Path(path).absolute() for path in sys.argv[1:]])
