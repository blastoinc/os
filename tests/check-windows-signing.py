#!/usr/bin/env python3
"""Test the Windows signing credential gate offline. Needs no Azure credentials."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "packaging/signing/check.sh"
SETTINGS = (
    "AZURE_CLIENT_ID",
    "AZURE_TENANT_ID",
    "AZURE_SUBSCRIPTION_ID",
    "AZURE_SIGNING_ENDPOINT",
    "AZURE_SIGNING_ACCOUNT",
    "AZURE_CERTIFICATE_PROFILE",
)


def fail(message):
    raise SystemExit(f"FAIL {message}")


def invoke(env, refuse=False):
    result = subprocess.run(
        ["bash", str(CHECK), "windows"], cwd=ROOT, env=env, timeout=15,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if (result.returncode != 0) != refuse:
        fail(f"check.sh windows exited {result.returncode}: {result.stdout[-800:]}")
    return result.stdout


def main():
    ready = dict(os.environ)
    for name in SETTINGS:
        ready[name] = f"fixture-{name.lower()}"
    ready.pop("AZURE_SIGNER_NAME", None)
    output = invoke(ready)
    if "Found every windows signing setting." not in output:
        fail(f"unexpected success message: {output}")

    empty = dict(os.environ)
    for name in SETTINGS + ("AZURE_SIGNER_NAME",):
        empty.pop(name, None)
    output = invoke(empty, refuse=True)
    if "these windows settings are missing" not in output:
        fail(f"unexpected missing-settings message: {output}")
    for name in SETTINGS:
        if name not in output:
            fail(f"missing setting {name} was not named")
        partial = dict(ready)
        partial[name] = ""
        named = invoke(partial, refuse=True)
        if name not in named:
            fail(f"blank {name} was not named")
        if ready[name] in named:
            fail("printed a saved setting")

    blank = dict(ready, AZURE_SIGNING_ENDPOINT="   ")
    output = invoke(blank, refuse=True)
    if "AZURE_SIGNING_ENDPOINT" not in output:
        fail("whitespace endpoint was accepted")
    print("Windows signing checks passed.")


if __name__ == "__main__":
    if os.name == "nt":
        sys.exit("Use the Linux check host")
    main()
