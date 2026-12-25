"""Measure the Windows release signing credential gate."""
import os
from pathlib import Path
import subprocess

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
VALUES = {
    "AZURE_CLIENT_ID": "00000000-0000-0000-0000-000000000001",
    "AZURE_TENANT_ID": "00000000-0000-0000-0000-000000000002",
    "AZURE_SUBSCRIPTION_ID": "00000000-0000-0000-0000-000000000003",
    "AZURE_SIGNING_ENDPOINT": "https://eus.codesigning.azure.net",
    "AZURE_SIGNING_ACCOUNT": "blasto-signing",
    "AZURE_CERTIFICATE_PROFILE": "blasto-public",
}


def measure(arch, scenario):
    env = dict(os.environ, **VALUES)
    env.pop("AZURE_SIGNER_NAME", None)
    if 1 <= scenario <= 6:
        env[SETTINGS[scenario - 1]] = ""
    if scenario == 7:
        env["AZURE_SIGNING_ENDPOINT"] = "   "
    if scenario == 8:
        env.pop("AZURE_SIGNER_NAME", None)
    result = subprocess.run(
        ["bash", str(CHECK), "windows"], cwd=ROOT, env=env, timeout=15,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode == 0:
        return 1
    if result.returncode == 1:
        return 0
    raise SystemExit(f"windows signing check exited {result.returncode}: {result.stdout.strip()}")
