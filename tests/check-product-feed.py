"""Exercise the real HTTPS downloader without contacting a public service."""
from contextlib import contextmanager
from pathlib import Path
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from feed_fixture import feed, published
from product_https import connection


def tls(folder):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", folder / "server.key", "-out", folder / "server.pem",
                    "-days", "2", "-subj", "/CN=Isolated OS test only",
                    "-addext", "subjectAltName=IP:127.0.0.1,IP:10.0.2.100"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   check=True, timeout=60)


@contextmanager
def serve(folder, count):
    errors = []
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(20)

        def worker():
            try:
                for _ in range(count):
                    stream, _ = server.accept()
                    with stream, stream.makefile("rb") as source, stream.makefile("wb") as output:
                        stream.settimeout(30)
                        try:
                            connection(source, output, folder)
                        except (EOFError, ssl.SSLError):
                            pass  # Expected for the untrusted certificate test.
            except Exception as error:
                errors.append(error)

        thread = Thread(target=worker, daemon=True)
        thread.start()
        yield f"https://127.0.0.1:{server.getsockname()[1]}/test"
        thread.join(timeout=20)
        if errors:
            raise errors[0]
        assert not thread.is_alive()


def test(arch):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        catalog = published(root, arch, 0)
        service = root / "delivery"
        tls(service)
        ca = service / "server.pem"
        seen = service / "requests"
        selected = ("core", *sorted(feed.LIBRARIES), "vibe")
        with serve(service, len(selected) + 3) as url:
            pinned = feed.Catalog(arch, url, catalog.entries)
            assert not seen.exists()
            for case in ("untrusted", "verified", "tampered", "missing"):
                with TemporaryDirectory() as work:
                    target = Path(work)
                    names = selected if case == "verified" else ("core",)
                    file = service / "downloads" / (pinned.entries["core"].digest + ".deb")
                    if case == "tampered":
                        data = file.read_bytes()
                        file.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
                    if case == "missing":
                        file.unlink()
                    try:
                        result = feed.download(pinned, names, target, lambda s: None,
                                               ca=None if case == "untrusted" else ca)
                    except ValueError as error:
                        assert case != "verified", error
                        assert ("checksum mismatch" in str(error)) == (case == "tampered")
                        if case == "untrusted":
                            assert not seen.exists()
                    else:
                        assert case == "verified"
                        assert set(result) == {"stack-installer", *feed.LIBRARIES, "vibe-desktop"}
                assert not target.exists()
        expected = [catalog.entries[name].digest + ".deb" for name in (*selected, "core", "core")]
        assert seen.read_text().splitlines() == expected
        print(arch, "HTTPS verified. Untrusted server, same-size tampering and missing files refused.")


if __name__ == "__main__":
    for cpu in ("amd64", "arm64"):
        test(cpu)
