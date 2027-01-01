"""Use local signed Debian samples. Never contact a publisher or run an app."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from feed_packages import PUBLISHER
import stack_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
import product_release as release

VERSION = "1.0.0"
SITE = "https://github.com/blastoinc/"
ASSET = "https://release-assets.githubusercontent.com/github-production-release-asset/1/2?sp=r&sig=a%2Bb%3D&jwt=c.d-e_f"
# The first answer from GitHub. Anything except one redirect to the asset host must stop.
ANSWERS = {48: "200 ", 49: "302 ", 50: "302 " + ASSET.replace("https:", "http:"),
           51: "302 https://example.invalid/file", 52: "302 https://objects.githubusercontent.com/file",
           53: "302 " + ASSET.replace(".com/", ".com.example.invalid/"),
           54: "302 " + ASSET.replace("//", "//release-assets.githubusercontent.com@example.invalid/", 1),
           55: "302 " + ASSET.replace(".com/", ".com:8443/"), 56: "302 " + ASSET + "\nhttps://example.invalid/",
           57: "301 " + ASSET, 58: "302 " + ASSET + "a" * 4096}
PRODUCTS = ("vibe", "core", "bots", "pulse", "command-center", "node")


def body(folder, name, arch, case):
    src = folder / "sample"
    meta = src / "DEBIAN"
    meta.mkdir(parents=True)
    meta.chmod(0o755)
    if case == 21:
        name = "other-client"
    if case == 22:
        arch = "arm64" if arch == "amd64" else "amd64"
    version = "1.1.0" if case == 23 else VERSION
    (meta / "control").write_text(f"""Package: {name}
Version: {version}
Architecture: {arch}
Installed-Size: 1
Maintainer: Fixture <sample@example.invalid>
Description: Sample for the Blasto OS release check
""")
    command = src / "usr/bin/blasto-stack"
    command.parent.mkdir(parents=True)
    if name == "stack-installer" and case != 24:
        command.write_text("Fixture only. No installer.\n")
        command.chmod(0o644 if case == 46 else 0o755)
    sample = folder / "sample.deb"
    subprocess.run(["dpkg-deb", "-Znone", "--root-owner-group", "--build", src, sample],
                   check=True, stdout=subprocess.DEVNULL, timeout=30)
    if case == 25:
        stack_fixture.incomplete(sample, 13)
    return sample.read_bytes()


def release_files(tmp, product, cpu, case, key):
    home = tmp / "gpg"
    home.mkdir(mode=0o700)
    env = dict(os.environ, GNUPGHOME=str(home), HOME=str(tmp), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)

    def sign(*args, data=b""):
        return subprocess.check_output(["gpg", "--no-options", "--batch", "--pinentry-mode",
                                        "loopback", "--passphrase", "", *args],
                                       env=env, input=data, stderr=subprocess.PIPE, timeout=45)

    other = "amd64" if cpu == "arm64" else "arm64"
    package = "stack-installer" if product == "core" else product + "-desktop"
    archive = body(tmp, package, cpu, case)
    name = f"Sample-{VERSION}-{cpu}.deb"
    alt = {13: f"Sample-{VERSION}-{other}.deb", 14: f"Sample-1.0.1-{cpu}.deb",
           15: "dir/" + name, 17: "../" + name, 43: name + "?extra", 47: f"Sample-{VERSION}.deb"}
    name = alt.get(case, name)
    try:
        sign("--quick-generate-key", "Release sample <sample@example.invalid>", "ed25519", "sign", "1d")
        key.write_bytes(sign("--export"))
        proof = sign("--armor", "--detach-sign", data=b"other" if case == 20 else archive)
        files = {name: archive, name + ".asc": proof, "Unrelated.dmg": b"unrelated"}
        if case == 9:
            del files[name]
        if case == 10:
            del files[name + ".asc"]
        if case == 12:
            files["Other-" + name] = archive
        if case == 38:
            files[f"Sample-{VERSION}-{other}.deb"] = b"other"
        if case == 39:
            files["blasto-release-key.asc"] = key.read_bytes()
        if case == 45:
            files["Other-" + name + ".asc"] = files.pop(name + ".asc")
        if 60 <= case <= 63:
            # Node 1.0.5 also lists an x64 alias without its own detached signature.
            alias = "Sample-linux-x64.deb"
            if case == 60:
                files[alias] = archive if cpu == "amd64" else b"other"
            elif case == 61:
                files = {alias: archive, alias + ".asc": proof}
            elif case == 62:
                files[alias + ".asc"] = files.pop(name + ".asc")
            else:
                files[f"Sample-linux-{cpu}.deb"] = archive
        index = b"".join(f"{sha256(data).hexdigest()}  {n}\n".encode() for n, data in files.items())
        if case == 11:
            index += index.splitlines(keepends=True)[0]
        if case == 16:
            index += b"bad\n"
        if case == 42:
            index = b"x" + index[1:]
        files["SHA256SUMS"] = index
        files["SHA256SUMS.asc"] = sign("--armor", "--detach-sign", data=index)
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, check=True, timeout=20)
    if case == 7:
        files["SHA256SUMS"] += b"changed"
    if case == 8:
        files["SHA256SUMS.asc"] = proof
    if case == 18:
        files[name + ".asc"] += b"changed"
    if case == 19:
        files[name] += b"changed"
    return files


def transport(tmp, case):
    url = SITE + "node-desktop/releases/download/v1.0.0/SHA256SUMS"
    dest = tmp / "sums"
    calls = []

    def request(cmd, **options):
        assert cmd[:2] == ["/usr/bin/curl", "-q"] and "--location" not in cmd and "-L" not in cmd
        assert cmd[cmd.index("--proto") + 1] == "=https" and cmd[cmd.index("--max-time") + 1] == "600"
        address, output = cmd[cmd.index("--url") + 1], cmd[cmd.index("--output") + 1]
        limit, report = cmd[cmd.index("--max-filesize") + 1], cmd[cmd.index("--write-out") + 1]
        calls.append(address)
        if len(calls) == 1:
            assert (address, output, limit) == (url, "/dev/null", "65536")
            assert report == "%{response_code} %{redirect_url}"
            return subprocess.CompletedProcess(cmd, 22 if case == 59 else 0,
                                               ANSWERS.get(case, "302 " + ASSET).encode())
        assert calls == [url, ASSET]
        assert (output, limit, report) == (str(dest), "16", "%{response_code}")
        if case == 41:
            raise subprocess.TimeoutExpired(cmd, 620)
        if case == 40:
            (tmp / "other").write_bytes(b"response")
            dest.symlink_to("other")
        elif case != 37:
            dest.write_bytes(b"d" * {34: 0, 35: 17}.get(case, 16))
        return subprocess.CompletedProcess(cmd, 22 if case == 33 else 0, b"302" if case == 32 else b"200")

    with patch.object(subprocess, "run", request):
        try:
            release.fetch(url, dest, 16)
        finally:
            assert len(calls) == (1 if case >= 48 else 2)
            assert case < 48 or not dest.exists()


def exercise(cpu, case):
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        if 32 <= case <= 37 or case in (40, 41) or 48 <= case <= 59:
            return transport(tmp, case)
        key = tmp / "release.pgp"
        product = PRODUCTS[case] if case < 6 else "core" if case in (24, 46) else "node"
        directory = "stack-installer" if product == "core" else product + "-desktop"
        base = SITE + directory + "/releases/download/v1.0.0/"
        files = {}
        if case in (6, 39):
            files = release_files(tmp, product, cpu, case, key)
            key = PUBLISHER
        elif case == 27:
            key.symlink_to(PUBLISHER)
        elif case in (26, 28, 29, 30, 31):
            key = PUBLISHER
        elif case != 44:
            files = release_files(tmp, product, cpu, case, key)

        requests = []

        def read(url, dest, limit):
            assert case not in (27, 28, 29, 30, 31, 44)
            if case == 26:
                raise ValueError("Unavailable")
            assert url == base + dest.name and dest.name in files
            assert dest.name not in requests
            assert limit == (512 * 1024**2 if dest.name.endswith(".deb") else 65536)
            requests.append(dest.name)
            dest.write_bytes(files[dest.name])

        version = {28: "latest", 29: "1.0.0/other"}.get(case, VERSION)
        with patch.object(release, "fetch", read):
            try:
                result = release.check("i386" if case == 31 else cpu,
                                       "other" if case == 30 else product, version, key)
            finally:
                if 6 <= case <= 17 or case in (39, 42, 43, 45, 47, 61, 62, 63):
                    assert requests == ["SHA256SUMS", "SHA256SUMS.asc"]
                if case == 18:
                    assert len(requests) == 3 and requests[2].endswith(".deb.asc")
        if case == 60:
            chosen = f"Sample-{VERSION}-{cpu}.deb"
            assert requests == ["SHA256SUMS", "SHA256SUMS.asc", chosen + ".asc", chosen]
        assert len(requests) == 4 and result.arch == cpu and result.version == VERSION
        assert result.digest == sha256(files[requests[-1]]).hexdigest()


def measure(cpu, case):
    try:
        exercise(cpu, case)
    except (ValueError, subprocess.TimeoutExpired):
        return 0
    return 1
