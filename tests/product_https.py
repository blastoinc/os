"""One TLS request through a restricted QEMU guest forward, with no host listener."""
from pathlib import Path
import re
import signal
import ssl
import sys


def connection(source, sink, directory):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / "server.pem", directory / "server.key")
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    session = context.wrap_bio(incoming, outgoing, server_side=True)

    def flush():
        while outgoing.pending:
            sink.write(outgoing.read())
        sink.flush()

    def process(call, *args):
        while True:
            try:
                result = call(*args)
                flush()
                return result
            except ssl.SSLWantReadError:
                flush()
                chunk = source.read1(16384)
                if not chunk:
                    raise EOFError("Connection closed")
                incoming.write(chunk)

    process(session.do_handshake)
    request = bytearray()
    while b"\r\n\r\n" not in request and len(request) < 8192:
        part = process(session.read, 8192)
        if not part:
            return
        request.extend(part)
    match = re.fullmatch(rb"GET /test/([0-9a-f]{64}\.deb) HTTP/1\.[01]", request.split(b"\r\n")[0])
    if not match or not request.endswith(b"\r\n\r\n") or len(request) > 8192:
        process(session.write, b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        return
    name = match[1].decode("ascii")
    file = directory / "downloads" / name
    with (directory / "requests").open("a", encoding="ascii") as requests:
        requests.write(name + "\n")
    if not file.is_file() or file.is_symlink() or file.stat().st_size > 4 * 1024**2:
        process(session.write, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
        return
    body = file.read_bytes()
    head = (f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\n"
            "Content-Type: application/octet-stream\r\nConnection: close\r\n\r\n")
    process(session.write, head.encode("ascii"))
    for pos in range(0, len(body), 16384):
        process(session.write, body[pos:pos + 16384])


if __name__ == "__main__":
    signal.alarm(60)
    try:
        connection(sys.stdin.buffer, sys.stdout.buffer, Path(__file__).resolve().parent)
    except (EOFError, OSError):
        sys.exit(1)
