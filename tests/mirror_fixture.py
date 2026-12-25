"""Measure archive selection and HTTP responses without network access."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docker_bundle_fixture import build
import guest_mirror
from mirror_http import Response


def measure(arch, case):
    def release(path, output):
        if case == 3:
            raise subprocess.CalledProcessError(1, "sqv")
        return path.read_text()

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "out/cache" / f"docker-{arch}"
        payload, work = root / "out" / f"docker-packages-{arch}", root / "serve"
        source.mkdir(parents=True)
        payload.mkdir()
        work.mkdir()
        fixture = {4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10, 11: 13,
                   12: 14, 13: 19, 14: 20, 15: 21}.get(case, 0)
        build(arch, fixture, source, payload)
        if case in (16, 17):
            path = (next(payload.glob("tini*.deb")) if case == 16 else
                    next((source / "lists").glob("*trixie_InRelease")))
            path.rename(root / "moved")
            path.symlink_to(root / "moved")
        with patch.object(guest_mirror, "verify", side_effect=release):
            try:
                guest_mirror.prepare(root, work, "other" if case == 2 else arch)
            except (ValueError, subprocess.CalledProcessError):
                assert not (work / "serve.py").exists()
                return 0
        routes = json.loads((work / "routes.json").read_text())
        assert len(routes) == 10
        package, = (url for url in routes if url.endswith(".deb"))
        filename = f"tini_1.0-9_{arch}.deb"
        assert package == "/debian/pool/main/t/tini/" + filename
        assert (work / "package").read_bytes() == filename.encode()
        if case == 0:
            return 1
        if case == 1:
            # Emulate the percent-encoded plus sign in a Debian rebuild version.
            literal = package.replace("1.0-9", "1.0-9+b1")
            routes[literal] = routes.pop(package)
            (work / "routes.json").write_text(json.dumps(routes))
            target = literal.replace("+", "%2b")
        elif case in (18, 19, 20):
            marker = {18: "InRelease", 19: "Packages", 20: "/by-hash/SHA256/"}[case]
            target = next(url for url in routes if marker in url and "/trixie/" in url)
        elif case == 21:
            target = "/debian/pool/main/t/tini/other.deb"
        elif case == 22:
            target = "/routes.json"
        elif case == 23:
            target = "/../checked-0"
        elif case == 24:
            target = package + "?query=1"
        elif case == 25:
            (work / "package").unlink()
            (work / "package").symlink_to(work / "checked-0")
            target = package
        else:
            target = package
        method = "POST" if case == 26 else "GET"
        request = BytesIO(f"{method} {target} HTTP/1.1\r\nHost: lab\r\n\r\n".encode())
        response = BytesIO()
        Response(work, request, response)
        header, body = response.getvalue().split(b"\r\n\r\n", 1)
        if header.startswith((b"HTTP/1.0 404 ", b"HTTP/1.0 501 ")):
            return 2
        assert header.startswith(b"HTTP/1.0 200 ")
        assert f"Content-Length: {len(body)}".encode() in header
        if case in (1, 27):
            assert body == filename.encode()
            return 3
        assert body == (work / routes[target]).read_bytes()
        return 4
