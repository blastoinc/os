"""Exercise the actual session helper with an isolated fake X server and a private terminal."""
import os
from pathlib import Path
import pty
import select
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "desktop/desktop-session"
ARGUMENTS = ["/usr/bin/startlxqt", "--", ":0", "vt1", "-keeptty", "-nolisten", "tcp"]
RETRY = b"Press Enter to retry this desktop session.\n"


def finish(proc, terminal, response):
    output = b""
    deadline = time.monotonic() + 5
    while not output.endswith(RETRY):
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
            raise TimeoutError("No desktop result")
        part = os.read(proc.stdout.fileno(), 2048)
        if not part:
            break
        output += part
        assert len(output) <= 2048
    if output:
        assert b"If the boot menu offers Basic graphics" in output and b"powered off" in output
        assert output.endswith(RETRY) and output.count(RETRY) == 1
        # Once the prompt appears the helper must stay in the foreground
        # until the user responds. A message followed by exit is not enough.
        try:
            proc.wait(timeout=0.1)
        except subprocess.TimeoutExpired:
            pass
        else:
            raise AssertionError("The desktop exited before input")
        os.write(terminal, response)
    rest, errors = proc.communicate(timeout=5)
    assert not rest and b"X server" not in errors
    if proc.returncode == 0:
        assert not output
        return 1
    assert proc.returncode == 1
    return 2 if output else 0


def measure(target, scenario):
    assert target in ("amd64", "arm64")
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder) / "test home"
        home.mkdir()
        log, called, config = (home / name for name in ("desktop.log", "called", "preview.conf"))
        if scenario not in (1, 3, 8):
            config.touch()
        if scenario in (7, 8):
            log.mkdir()
        else:
            log.write_text("prior login\n")
        fake = home / "startx"
        fake.write_text("""#!/bin/sh
printf '%s\\n' "$@" >>"$HOME/called"
echo "X server output"
echo "X server diagnostic" >&2
exit "$STATUS"
""")
        fake.chmod(0o700)
        args = [config]
        if scenario == 9:
            args = []
        if scenario == 10:
            args.append("unexpected")
        status = 0 if scenario in (0, 1) else 127 if scenario == 4 else 1
        env = {"HOME": str(home), "PATH": str(home), "STATUS": str(status)}
        response = {5: b"\x04", 11: b"echo unexpected > executed\n"}.get(scenario, b"\n")
        master, slave = pty.openpty()
        try:
            with subprocess.Popen(
                    ["/bin/sh", HELPER, *args], cwd=home, env=env,
                    stdin=subprocess.DEVNULL if scenario == 6 else slave,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                try:
                    result = finish(proc, master, response)
                finally:
                    if proc.poll() is None:
                        proc.kill()
        finally:
            os.close(slave)
            os.close(master)
        assert not (home / "executed").exists()
        if scenario in (7, 8, 9, 10):
            assert not called.exists()
        else:
            assert called.read_text().splitlines() == ARGUMENTS
            assert log.read_text() == "prior login\nX server output\nX server diagnostic\n"
        return result
