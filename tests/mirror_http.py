"""Read one QEMU guest request from stdio and return one allowlisted artifact."""
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import re
import shutil
import sys


class Response(BaseHTTPRequestHandler):
    # Run as a one-request stdio filter, without a listening socket or request log.
    def __init__(self, root, source, output):
        self.rfile, self.wfile = source, output
        self.root = root
        self.routes = json.loads((root / "routes.json").read_text())
        self.close_connection = True
        self.handle_one_request()

    def log_message(self, *args):
        pass

    def do_GET(self):
        name = self.routes.get(re.sub(r"%2[bB]", "+", self.path), "")
        if not re.fullmatch(r"(?:release-[0-2]|index-[0-2]|package)", name):
            self.send_error(404)
            return
        # The HTTP target never forms part of a host path.
        file = self.root / name
        if not file.is_file() or file.is_symlink():
            self.send_error(404)
            return
        with file.open("rb") as stream:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(file.stat().st_size))
            self.send_header("Connection", "close")
            self.end_headers()
            shutil.copyfileobj(stream, self.wfile)


if __name__ == "__main__":
    try:
        Response(Path(__file__).resolve().parent, sys.stdin.buffer, sys.stdout.buffer)
    except BrokenPipeError:
        pass
