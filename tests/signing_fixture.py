"""Measure Linux release signing decisions with a throwaway key."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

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


def snapshot(folder):
    """Byte content and file identity both matter when checking retries."""
    return {p.name: (p.lstat().st_ino, p.lstat().st_mtime_ns,
                     os.readlink(p) if p.is_symlink() else p.read_bytes()) for p in folder.iterdir()}


def retained(folder, action):
    before = snapshot(folder)
    try:
        action()
        accepted = 1
    except (OSError, ValueError, subprocess.SubprocessError):
        accepted = 0
    assert snapshot(folder) == before
    return accepted


def retry(folder, outputs, arch, scenario):
    release = outputs / "Release"
    release.write_text("Origin: Blasto\nSuite: trixie\n")
    disk = outputs / f"blasto-desktop-{arch}.iso"
    key = outputs / signing.PUBLIC_KEY

    def images():
        signing.sign_artifacts(outputs)

    def apt():
        signing.sign_apt(release)

    if scenario in (13, 14):
        first, second = (images, apt) if scenario == 13 else (apt, images)
        first()
        before = snapshot(outputs)
        second()
        assert before.items() <= snapshot(outputs).items()
        signing.verify_artifacts(outputs)
        signing.verify_apt(release)
        return 1
    if scenario in (15, 16, 17, 18, 19, 20):
        action = images if scenario % 2 else apt
        action()
        if scenario in (17, 18):
            os.environ.pop("LINUX_GPG_PRIVATE_KEY")
        if scenario in (19, 20):
            (disk if scenario == 19 else release).write_bytes(b"new build\n")
        return retained(outputs, action)
    if scenario == 21:
        disk.with_suffix(".iso.asc").write_bytes(b"previous attempt")
        return retained(outputs, images)
    if scenario == 22:
        (outputs / "InRelease").write_bytes(b"previous attempt")
        return retained(outputs, apt)
    if scenario == 23:
        key.write_bytes(b"different publisher")
        return retained(outputs, images)
    if scenario == 24:
        existing = folder / "existing"
        existing.write_bytes(b"keep")
        key.symlink_to(existing)
        accepted = retained(outputs, apt)
        assert existing.read_bytes() == b"keep"
        return accepted
    if scenario == 25:
        before = snapshot(outputs)
        with signing.staging(outputs):
            try:
                images()
            except BlockingIOError:
                accepted = 0
            else:
                accepted = 1
        assert snapshot(outputs) == before
        return accepted
    if scenario == 26:
        def stop(*args):
            raise ValueError("Stopped while checking the staged candidate")

        (outputs / "SHA256SUMS").write_bytes(signing.checksum_bytes(outputs, signing.downloads(outputs)))
        with patch.object(signing, "verify_artifacts", side_effect=stop) as check:
            accepted = retained(outputs, images)
            check.assert_called_once()
            return accepted
    if scenario == 27:
        with signing.staging(outputs) as stage:
            names = ["Release.gpg", "InRelease"]
            for name in [*names, signing.PUBLIC_KEY]:
                (stage / name).write_text("new")
            # Another producer has placed the last name. Earlier links from
            # this candidate must be undone without removing the other file.
            last = outputs / names[-1]
            last.write_text("other")
            try:
                signing.publish(outputs, stage, names)
            except FileExistsError:
                assert last.read_text() == "other" and not key.exists() and not (outputs / names[0]).exists()
                return 0
            return 1
    raise AssertionError("Unknown retry fixture")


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
            if scenario >= 13:
                try:
                    return retry(folder, artifacts, arch, scenario)
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    raise AssertionError("Retry fixture setup failed") from error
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
