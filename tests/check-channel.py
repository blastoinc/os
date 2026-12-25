#!/usr/bin/env python3
"""Exercise local publisher verification with actual APT. No network, installs or production keys."""
import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import channel


def command(*args, cwd, env, expect_error=False):
    result = subprocess.run(args, cwd=cwd, env=env, timeout=60, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if bool(result.returncode) != expect_error:
        raise RuntimeError(f"{args[0]} exited {result.returncode}\n{result.stdout[-1800:]!r}")
    return result.stdout


def client(directory, repo, ring, arch, environment):
    """Isolate every APT directory. Only the local file source and explicit public key are visible."""
    directory.mkdir()
    empty = directory / "empty"
    empty.mkdir()
    (directory / "status").touch()
    (directory / "lists/partial").mkdir(parents=True)
    (directory / "cache/archives/partial").mkdir(parents=True)
    source = directory / "channel.sources"
    source.write_text(f"Types: deb\nURIs: {repo.as_uri()}\nSuites: trixie\nComponents: main\n"
                      f"Architectures: {arch}\nSigned-By: {ring}\n")
    config = directory / "apt.conf"
    config.write_text(f'''
Dir::Etc::Parts "{empty}";
Dir::Etc::Main "/dev/null";
Dir::Etc::SourceList "{source}";
Dir::Etc::SourceParts "{empty}";
Dir::Etc::Preferences "/dev/null";
Dir::Etc::PreferencesParts "{empty}";
Dir::Etc::Trusted "{directory}/unused.gpg";
Dir::Etc::TrustedParts "{empty}";
Dir::State "{directory}";
Dir::State::status "{directory}/status";
Dir::Cache "{directory}/cache";
Dir::Log "{directory}";
APT::Architecture "{arch}";
APT::Architectures {{ "{arch}"; }};
Acquire::Languages "none";
APT::Update::Error-Mode "any";
''')
    env = dict(environment, APT_CONFIG=str(config))

    def apt(*args, error=False):
        return command("apt-get", *args, cwd=directory, env=env, expect_error=error)
    return apt


def exercise(directory, guest_input=None):
    if os.geteuid() == 0:
        raise RuntimeError("Run these local tests as an ordinary user.")
    home = directory / "gnupg"
    home.mkdir(mode=0o700)
    env = dict(os.environ, GNUPGHOME=str(home), HOME=str(directory), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)

    def gpg(*args):
        return command("gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
                       "--passphrase", "", *args, cwd=directory, env=env)
    try:
        gpg("--quick-generate-key", "Temporary APT check <apt@example.invalid>", "ed25519", "sign", "1d")
        ring = directory / "test.gpg"
        ring.write_bytes(gpg("--export"))
        out = directory / "out"
        out.mkdir()
        for arch in channel.ARCHES:
            name = f"blasto-hw-{arch}.deb"
            shutil.copyfile(ROOT / "out" / name, out / name)
        for subdir, script in (("scripts", "apt-channel"), ("release", "channel.py")):
            (directory / subdir).mkdir()
            shutil.copy(ROOT / subdir / script, directory / subdir / script)

        def cli(*args, error=False):
            return command("scripts/apt-channel", *args, cwd=directory, env=env, expect_error=error)

        def sign(content, filename):
            clear = directory / "Release"
            clear.write_bytes(content)
            dest = directory / filename
            gpg("--digest-algo", "SHA256", "--output", dest, "--clearsign", clear)
            return dest

        def assemble(signed, key=ring, error=False):
            return cli("assemble", "--inrelease", signed, "--keyring", key, error=error)

        repo = out / "apt-channel"
        files = channel.archive(out)
        prepared = cli("prepare")
        signed = sign(prepared, "InRelease")
        release = directory / "proposal"
        release.write_bytes(prepared)
        assert b"matches these guest packages" in cli("check", release)
        release.write_bytes(prepared.replace(b"Suite: trixie", b"Suite: unstable"))
        cli("check", release, error=True)
        release.write_bytes(prepared)
        # Deliberately use another public keyring without the disposable signer.
        other = Path("/usr/share/keyrings/debian-archive-keyring.pgp")
        assert other.is_file()
        assemble(signed, other, error=True)
        assert not repo.exists()
        changed = directory / "modified"
        changed.write_bytes(signed.read_bytes().replace(b"Label: Blasto OS", b"Label: Other OS"))
        assemble(changed, error=True)
        assert not repo.exists()
        now = datetime.now(timezone.utc)
        expired = sign(channel.metadata(files, now - timedelta(days=8)), "stale")
        assemble(expired, error=True)
        assert not repo.exists()
        wrong = sign(prepared.replace(b"Origin: Blasto", b"Origin: Other"), "wrong")
        assemble(wrong, error=True)
        assert not repo.exists()
        # A rebuilt package with a valid control record must invalidate the original signature.
        package = out / "blasto-hw-arm64.deb"
        original = package.read_bytes()
        package.write_bytes(original + b"\n")
        cli("check", release, error=True)
        assemble(signed, error=True)
        assert not repo.exists()
        package.write_bytes(original)
        assemble(signed)
        assemble(signed, error=True)
        assert (repo / channel.DIST / "InRelease").read_bytes() == signed.read_bytes()
        assert all((repo / name).read_bytes() == data for name, data in files.items())
        print("Rejected wrong publisher, changed metadata, expiry, unauthorized fields, package drift and reuse")
        for arch in channel.ARCHES:
            test = directory / arch
            apt = client(test, repo, ring, arch, env)
            apt("update")
            apt("download", "blasto-hw")
            downloaded, = test.glob("*.deb")
            assert downloaded.read_bytes() == (out / f"blasto-hw-{arch}.deb").read_bytes()
            downloaded.unlink()
            pool, = (repo / "pool").rglob(f"*_{arch}.deb")
            data = pool.read_bytes()
            pool.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            assert b"Hash Sum mismatch" in apt("download", "blasto-hw", error=True)
            pool.write_bytes(data)
            print(arch, "APT verified InRelease, fetched exact guest tool and rejected a damaged package")
        invalid = client(directory / "invalid", repo, other, "amd64", env)
        assert b"InRelease" in invalid("update", error=True)
        print("APT refused an archive without the required publisher certificate")
        if guest_input is not None:
            # A disposable test seed receives only the verified archive and
            # the public certificate. Keep GnuPG state inside the temp tree.
            directory = guest_input.resolve()
            if (directory.name != "test-channel" or directory.parent.name != "payload"
                    or not directory.parent.parent.name.startswith("apt-test.")
                    or directory.parents[2] != ROOT / "out"):
                raise RuntimeError("Use tests/apt-vm with a fresh staging directory.")
            directory.mkdir()
            shutil.copytree(repo, directory / "repository")
            shutil.copyfile(ring, directory / "test.gpg")
            (directory / "test.gpg").chmod(0o644)
            directory.chmod(0o755)
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, stdin=subprocess.DEVNULL,
                       timeout=30, check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest-input", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="blasto-apt-") as folder:
        exercise(Path(folder).resolve(), args.guest_input)
