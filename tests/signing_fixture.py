"""Measure Linux release signing decisions with a throwaway key."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import signing


def keys(folder):
    home = folder / "keys"
    home.mkdir(mode=0o700)
    env = dict(os.environ, GNUPGHOME=str(home), HOME=str(folder), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)

    def gpg(*args):
        return subprocess.check_output(
            ["gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
             "--passphrase", "test-only", *args],
            cwd=folder, env=env, timeout=60, stdin=subprocess.DEVNULL)

    gpg("--quick-generate-key", "Blasto signing fixture <fixture@example.invalid>",
        "ed25519", "cert", "1d")
    fingerprint = next(line.split(":")[9] for line in gpg("--with-colons", "--list-keys").decode().splitlines()
                       if line.startswith("fpr:"))
    gpg("--quick-add-key", fingerprint, "ed25519", "sign", "1d")
    return {
        "LINUX_GPG_PRIVATE_KEY": gpg("--armor", "--export-secret-keys", fingerprint).decode(),
        "LINUX_GPG_PASSPHRASE": "test-only",
        "LINUX_GPG_FINGERPRINT": fingerprint,
    }, env


def measure(arch, scenario):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        credentials, env = keys(folder)
        previous = {name: os.environ.get(name) for name in signing.SETTINGS}
        try:
            os.environ.update(credentials)
            artifacts = folder / "artifacts"
            artifacts.mkdir()
            (artifacts / f"blasto-desktop-{arch}.iso").write_bytes(b"iso " + arch.encode())
            (artifacts / f"blasto-core-{arch}.qcow2").write_bytes(b"disk " + arch.encode())
            apt = folder / "apt"
            apt.mkdir()
            (apt / "Release").write_text("Origin: Blasto\nSuite: trixie\n")
            if scenario == 1:
                os.environ["LINUX_GPG_PRIVATE_KEY"] = ""
            if scenario == 2:
                os.environ["LINUX_GPG_PASSPHRASE"] = ""
            if scenario == 3:
                os.environ["LINUX_GPG_FINGERPRINT"] = ""
            if scenario == 4:
                os.environ["LINUX_GPG_FINGERPRINT"] = "0" * 40
            if scenario == 5:
                os.environ["LINUX_GPG_FINGERPRINT"] = credentials["LINUX_GPG_FINGERPRINT"][24:]
            if scenario == 6:
                (artifacts / "SHA256SUMS").write_text("0" * 64 + f"  blasto-desktop-{arch}.iso\n")
            if scenario == 8:
                signing.sign_apt(apt / "Release")
                (apt / "Release").write_text("Origin: Other\n")
                signing.verify_apt(apt / "Release")
                return 1
            if scenario == 9:
                signing.verify_artifacts(artifacts)
                return 1
            if scenario == 10:
                signing.sign_artifacts(artifacts)
                other = folder / "other"
                other.mkdir()
                other_keys, _ = keys(other)
                os.environ.update(other_keys)
                signing.verify_artifacts(artifacts)
                return 1
            if scenario == 7:
                signing.sign_apt(apt / "Release")
                signing.verify_apt(apt / "Release")
                return 1
            if scenario in (11, 12):
                container = artifacts / f"blasto-cli-{arch}.docker.tar"
                container.write_bytes(b"container " + arch.encode())
                digest = hashlib.sha256(container.read_bytes()).hexdigest()
                if scenario == 12:
                    digest = "0" * 64
                rows = []
                for path in (artifacts / f"blasto-core-{arch}.qcow2",
                             artifacts / f"blasto-desktop-{arch}.iso", container):
                    value = digest if path == container else hashlib.sha256(path.read_bytes()).hexdigest()
                    rows.append(f"{value}  {path.name}\n")
                (artifacts / "SHA256SUMS").write_text("".join(rows))
            signing.sign_artifacts(artifacts)
            signing.verify_artifacts(artifacts)
            if scenario == 11:
                require_sums = (artifacts / "SHA256SUMS").read_text()
                if f"blasto-cli-{arch}.docker.tar" not in require_sums:
                    return 0
                if (artifacts / f"blasto-cli-{arch}.docker.tar.asc").exists():
                    return 0
            return 1
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
            subprocess.run(["gpgconf", "--homedir", str(folder / "keys"), "--kill", "all"],
                           env=env, stdin=subprocess.DEVNULL, timeout=30, check=False)
