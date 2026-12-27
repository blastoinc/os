"""Sign Linux release artifacts and APT metadata with the Blasto GPG key."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

ARTIFACT = re.compile(
    r"blasto-(core|desktop)-(amd64|arm64)\.(iso|qcow2|vmdk|vdi|vhdx)$")
DOWNLOAD = re.compile(
    r"blasto-(?:cli\.oci\.tar|cli-(?:amd64|arm64)\.docker\.tar|"
    r"(?:core|desktop)-(?:amd64|arm64)\.(?:iso|qcow2|vmdk|vdi|vhdx))$")
SUM_LINE = re.compile(r"([0-9a-f]{64})  ([A-Za-z0-9._+-]+)\n")
SETTINGS = ("LINUX_GPG_PRIVATE_KEY", "LINUX_GPG_PASSPHRASE", "LINUX_GPG_FINGERPRINT")
PUBLIC_KEY = "blasto-release-key.asc"
LIMIT = 16 * 1024 * 1024
DISK_SUFFIXES = {".iso", ".qcow2", ".vmdk", ".vdi", ".vhdx"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def present(name):
    return bool(re.search(r"\S", os.environ.get(name, "")))


def missing_settings():
    return [name for name in SETTINGS if not present(name)]


def require_credentials():
    missing = missing_settings()
    require(not missing, "Signing is on, but these linux settings are missing: "
            + " ".join(missing) + ". See docs/CODE_SIGNING.md.")
    fingerprint = re.sub(r"\s+", "", os.environ["LINUX_GPG_FINGERPRINT"]).upper()
    require(re.fullmatch(r"[0-9A-F]{40}", fingerprint),
            "LINUX_GPG_FINGERPRINT must be the full 40-character fingerprint.")
    return fingerprint


def ordinary(path, limit=None):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size > 0, f"Expected an ordinary file at {path}")
    if limit is not None:
        require(info.st_size <= limit, f"File exceeds the size limit at {path}")
    return path


def digest(path):
    with ordinary(path).open("rb") as stream:
        before = os.fstat(stream.fileno())
        value = hashlib.file_digest(stream, "sha256").hexdigest()
        after = ordinary(path).stat()
    require(os.path.samestat(before, after) and before.st_size == after.st_size
            and before.st_mtime_ns == after.st_mtime_ns, f"{path.name} changed while reading")
    return value


def downloads(directory):
    require(directory.is_dir() and not directory.is_symlink(), "Expected a local artifact directory")
    found = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if path.name.endswith(".asc") or path.name in {PUBLIC_KEY, "SHA256SUMS", "downloads.json"}:
            continue
        if DOWNLOAD.fullmatch(path.name):
            found.append(ordinary(path))
        elif path.suffix in DISK_SUFFIXES:
            raise ValueError(f"Unexpected disk image name: {path.name}")
    require(any(ARTIFACT.fullmatch(path.name) for path in found),
            "Expected at least one ISO or VM image")
    return found


def artifacts(directory):
    return [path for path in downloads(directory) if ARTIFACT.fullmatch(path.name)]


def checksum_bytes(directory, files):
    rows = [f"{digest(path)}  {path.name}\n" for path in files]
    catalog = directory / "downloads.json"
    if catalog.exists() or catalog.is_symlink():
        rows.append(f"{digest(ordinary(catalog, LIMIT))}  downloads.json\n")
    return "".join(rows).encode("ascii")


def reviewed_sums(directory, files, sums=None):
    sums = ordinary(sums if sums is not None else directory / "SHA256SUMS", LIMIT)
    data = sums.read_bytes()
    require(data.endswith(b"\n"), "SHA256SUMS does not match the ISO and VM images")
    listed = {}
    for line in data.decode("ascii").splitlines(keepends=True):
        match = SUM_LINE.fullmatch(line)
        require(match, "SHA256SUMS does not match the ISO and VM images")
        digest_hex, name = match.groups()
        require(name not in listed, "SHA256SUMS does not match the ISO and VM images")
        listed[name] = digest_hex
    expected = {path.name for path in files}
    catalog = directory / "downloads.json"
    if catalog.exists() or catalog.is_symlink():
        expected.add("downloads.json")
        require(listed.get("downloads.json") == digest(ordinary(catalog, LIMIT)),
                "SHA256SUMS does not match the ISO and VM images")
    require(set(listed) == expected, "SHA256SUMS does not match the ISO and VM images")
    for path in files:
        require(listed[path.name] == digest(path),
                "SHA256SUMS does not match the ISO and VM images")
    return sums


def checksums(directory, files, stage):
    sums = directory / "SHA256SUMS"
    if sums.exists() or sums.is_symlink():
        return reviewed_sums(directory, files)
    encoded = checksum_bytes(directory, files)
    sums = stage / "SHA256SUMS"
    with sums.open("xb") as dest:
        dest.write(encoded)
    return sums


def gpg(home, *args, stdin=None, check=True):
    env = dict(os.environ, GNUPGHOME=str(home), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)
    result = subprocess.run(
        ["gpg", "--no-options", "--batch", "--quiet", "--homedir", str(home), *args],
        input=stdin, env=env, timeout=60, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise ValueError(detail or "GnuPG stopped")
    return result


def listed_fingerprints(home, secret):
    flag = "--list-secret-keys" if secret else "--list-keys"
    text = gpg(home, "--with-colons", flag).stdout.decode("ascii", "replace")
    found = [line.split(":")[9] for line in text.splitlines() if line.startswith("fpr:")]
    require(found, "The imported key has no fingerprint")
    return found


def signer_from(status):
    signer = ""
    for line in status.decode("ascii", "replace").splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "VALIDSIG":
            signer = parts[-1]
    return signer


class KeySession:
    def __init__(self):
        self.fingerprint = require_credentials()
        self._tmp = None
        self.private = None
        self.public = None

    def __enter__(self):
        self._tmp = TemporaryDirectory(prefix="blasto-linux-gpg-")
        root = Path(self._tmp.name)
        self.private = root / "private"
        self.public = root / "public"
        self.private.mkdir(mode=0o700)
        self.public.mkdir(mode=0o700)
        try:
            gpg(self.private, "--import", stdin=os.environ["LINUX_GPG_PRIVATE_KEY"].encode())
            require(self.fingerprint in listed_fingerprints(self.private, True),
                    "The private key does not match LINUX_GPG_FINGERPRINT.")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        for home in (self.private, self.public):
            if home is not None:
                subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "all"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=30, check=False)
        if self._tmp is not None:
            self._tmp.cleanup()
        return False

    def passphrase(self):
        return (os.environ["LINUX_GPG_PASSPHRASE"] + "\n").encode()

    def detach(self, source, dest):
        ordinary(source)
        require(not os.path.lexists(dest), "Use an empty signing workspace.")
        gpg(self.private, "--pinentry-mode", "loopback", "--passphrase-fd", "0",
            "--local-user", self.fingerprint, "--digest-algo", "SHA512", "--armor",
            "--detach-sign", "--output", str(dest), str(source), stdin=self.passphrase())
        require(dest.is_file() and dest.stat().st_size > 0, f"Missing signature for {source.name}")

    def clearsign(self, source, dest):
        ordinary(source, LIMIT)
        require(not os.path.lexists(dest), "Use an empty signing workspace.")
        gpg(self.private, "--pinentry-mode", "loopback", "--passphrase-fd", "0",
            "--local-user", self.fingerprint, "--digest-algo", "SHA512",
            "--clearsign", "--output", str(dest), str(source), stdin=self.passphrase())
        require(dest.is_file() and dest.stat().st_size > 0,
                f"Missing clearsignature for {source.name}")

    def export_public(self, dest):
        exported = gpg(self.private, "--armor", "--export", self.fingerprint).stdout
        require(exported.startswith(b"-----BEGIN PGP PUBLIC KEY BLOCK-----"),
                "Could not export the public release key")
        with dest.open("xb") as stream:
            stream.write(exported)
        self.import_public(exported)

    def import_public(self, exported):
        gpg(self.public, "--import", stdin=exported)
        require(self.fingerprint in listed_fingerprints(self.public, False),
                "The published public key does not match LINUX_GPG_FINGERPRINT.")

    def verify_detached(self, signature, source):
        ordinary(signature, LIMIT)
        ordinary(source)
        result = gpg(self.public, "--status-fd", "1", "--verify", str(signature), str(source),
                     check=False)
        require(result.returncode == 0, f"The signature for {source.name} is not valid.")
        require(signer_from(result.stdout) == self.fingerprint,
                f"Unexpected signer for {source.name}.")

    def verify_clearsign(self, source, clear):
        ordinary(source, LIMIT)
        result = gpg(self.public, "--status-fd", "1", "--decrypt", "--output", str(clear),
                     str(source), check=False)
        require(result.returncode == 0, f"The signature for {source.name} is not valid.")
        require(signer_from(result.stdout) == self.fingerprint,
                f"Unexpected signer for {source.name}.")
        return ordinary(clear, LIMIT).read_bytes()


@contextmanager
def staging(directory):
    """Keep incomplete outputs private. Cooperating signers use the same directory lock."""
    handle = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with TemporaryDirectory(prefix=".sign-", dir=directory) as tmp:
            yield Path(tmp)
    finally:
        os.close(handle)


def publish(directory, stage, names):
    """Install complete files without replacing previous work, including on a failed retry."""
    linked = []
    try:
        for name in (PUBLIC_KEY, *names):
            source = ordinary(stage / name, LIMIT)
            target = directory / name
            # APT and the image list may share a directory and one publisher.
            if name == PUBLIC_KEY and os.path.lexists(target):
                require(ordinary(target, LIMIT).read_bytes() == source.read_bytes(),
                        "The existing publisher key differs. Use a fresh release directory.")
                continue
            os.link(source, target)
            linked.append((source, target))
    except BaseException:
        # Undo only links to this run's private files. Never remove a replacement.
        for source, target in reversed(linked):
            try:
                if os.path.samestat(source.lstat(), target.lstat()):
                    target.unlink()
            except FileNotFoundError:
                pass
        raise


def sign_artifacts(directory):
    with staging(directory) as stage:
        files = downloads(directory)
        images = [path for path in files if ARTIFACT.fullmatch(path.name)]
        names = [path.name + ".asc" for path in images] + ["SHA256SUMS.asc"]
        if any(os.path.lexists(directory / name) for name in names):
            # A retry may verify a complete set. Never fill in or replace a partial set.
            return verify_artifacts(directory)
        sums = checksums(directory, files, stage)
        with KeySession() as keys:
            for path in (*images, sums):
                keys.detach(path, stage / (path.name + ".asc"))
            keys.export_public(stage / PUBLIC_KEY)
            verify_artifacts(directory, keys, stage, sums)
        if sums.parent == stage:
            names.insert(0, sums.name)
        publish(directory, stage, names)
    print(f"Signed {len(images)} ISO or VM image(s) and SHA256SUMS with {require_credentials()}.")


def verify_artifacts(directory, keys=None, stage=None, sums=None):
    outputs = stage if stage is not None else directory
    files = downloads(directory)
    images = [path for path in files if ARTIFACT.fullmatch(path.name)]
    sums = reviewed_sums(directory, files, sums)
    public = ordinary(outputs / PUBLIC_KEY, LIMIT)
    owned = keys is None
    session = KeySession() if owned else None
    active = session.__enter__() if owned else keys
    try:
        if owned:
            active.import_public(public.read_bytes())
        else:
            require(public.read_bytes().startswith(b"-----BEGIN PGP PUBLIC KEY BLOCK-----"),
                    "Expected the armored public release key")
        for path in (*images, sums):
            active.verify_detached(outputs / f"{path.name}.asc", path)
        subprocess.run(["sha256sum", "--check", "--strict", sums.absolute()], cwd=directory,
                       check=True, timeout=120, stdin=subprocess.DEVNULL)
    finally:
        if owned:
            session.__exit__(None, None, None)
    if owned:
        print(f"Verified ISO, VM image and checksum signatures against {require_credentials()}.")


def apt_paths(release, stage=None):
    release = ordinary(release, LIMIT)
    require(release.name not in ("InRelease", "Release.gpg", PUBLIC_KEY), "Use the unsigned APT Release file.")
    folder = stage if stage is not None else release.parent
    return release, folder / "InRelease", folder / "Release.gpg", folder / PUBLIC_KEY


def sign_apt(release):
    with staging(release.parent) as stage:
        source, inrelease, detached, _ = apt_paths(release)
        if any(os.path.lexists(path) for path in (inrelease, detached)):
            return verify_apt(source)
        with KeySession() as keys:
            keys.clearsign(source, stage / inrelease.name)
            keys.detach(source, stage / detached.name)
            keys.export_public(stage / PUBLIC_KEY)
            verify_apt(source, keys, stage)
        publish(source.parent, stage, [detached.name, inrelease.name])
    print(f"Signed APT Release metadata as InRelease and Release.gpg with {require_credentials()}.")


def verify_apt(release, keys=None, stage=None):
    source, inrelease, detached, public = apt_paths(release, stage)
    owned = keys is None
    session = KeySession() if owned else None
    active = session.__enter__() if owned else keys
    try:
        if owned:
            active.import_public(ordinary(public, LIMIT).read_bytes())
        recovered = active.verify_clearsign(inrelease, active.public.parent / "Release.clear")
        expected = source.read_bytes()
        require(recovered.rstrip(b"\n") == expected.rstrip(b"\n"),
                "InRelease does not match the Release file")
        active.verify_detached(detached, source)
    finally:
        if owned:
            session.__exit__(None, None, None)
    if owned:
        print(f"Verified InRelease and Release.gpg against {require_credentials()}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Fail closed when Linux signing credentials are missing")
    artifacts_cmd = commands.add_parser("artifacts", help="Sign ISO and VM images plus SHA256SUMS")
    artifacts_cmd.add_argument("directory", type=Path)
    verify_cmd = commands.add_parser("verify",
                                     help="Verify artifact signatures against the pinned fingerprint")
    verify_cmd.add_argument("directory", type=Path)
    apt_cmd = commands.add_parser("apt", help="Sign APT Release metadata as InRelease and Release.gpg")
    apt_cmd.add_argument("release", type=Path)
    apt_verify = commands.add_parser(
        "verify-apt", help="Verify APT metadata signatures against the pinned fingerprint")
    apt_verify.add_argument("release", type=Path)
    args = parser.parse_args()
    if args.action == "check":
        fingerprint = require_credentials()
        print(f"Found every linux signing setting for {fingerprint}.")
        return
    if args.action == "artifacts":
        sign_artifacts(args.directory.resolve())
    elif args.action == "verify":
        verify_artifacts(args.directory.resolve())
    elif args.action == "apt":
        sign_apt(args.release.resolve())
    else:
        verify_apt(args.release.resolve())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Linux signing stopped. {error}")
