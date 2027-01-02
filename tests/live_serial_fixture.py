"""Exercise the early shell function with private runtime and console paths."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RULES = {"ttyAMA0": "90-blasto-serial.rules", "ttyS0": "90-blasto-serial-ttyS0.rules"}
CASES = (
    ("ttyAMA0\n", "terminal", "ttyAMA0"),  # only
    ("tty0 ttyAMA0\n", "terminal", "ttyAMA0"),  # last
    ("ttyAMA0 tty0\n", "terminal", "ttyAMA0"),  # first
    ("ttyS0 ttyAMA0 tty1\n", "terminal", "ttyAMA0"),  # middle
    ("tty0\n", "terminal", "ttyAMA0"),  # video
    ("ttyS0\n", "terminal", "ttyAMA0"),  # intel
    ("ttyAMA1\n", "terminal", "ttyAMA0"),  # other
    ("ttyAMA01\n", "terminal", "ttyAMA0"),  # prefix
    ("plttyAMA0\n", "terminal", "ttyAMA0"),  # substring
    ("ttyAMA0,115200\n", "terminal", "ttyAMA0"),  # serial-parameters
    ("\n", "terminal", "ttyAMA0"),  # empty
    (None, "terminal", "ttyAMA0"),  # unreadable
    ("ttyAMA0", "terminal", "ttyAMA0"),  # truncated
    ("ttyAMA0\n", "absent", "ttyAMA0"),  # no-node
    ("ttyAMA0\n", "file", "ttyAMA0"),  # regular
    ("ttyAMA0\n", "dir", "ttyAMA0"),  # directory
    ("tty0\nttyAMA0\n", "terminal", "ttyAMA0"),  # other-line
    ("ttyAMA*\n", "terminal", "ttyAMA0"),  # literal
    ("  ttyAMA0  \n", "terminal", "ttyAMA0"),  # whitespace
    ("ttyAMA0 tty0 ttyAMA0\n", "terminal", "ttyAMA0"),  # repeated
    ("ttyAMA0\n", "sibling", "ttyAMA0"),  # runtime
    ("ttyAMA1 ttyS0\n", "sibling", "ttyAMA0"),  # default
    ("ttyAMA0\n", "full", "ttyAMA0"),  # full
    ("ttyAMA0\n", "blocked", "ttyAMA0"),  # unwritable
    ("tty0 ttyAMA2\n", "full", "ttyAMA0"),  # no-write
    ("ttyS0\n", "terminal", "ttyS0"),  # s0-only
    ("tty0 ttyS0\n", "terminal", "ttyS0"),  # s0-last
    ("ttyS0 tty0\n", "terminal", "ttyS0"),  # s0-first
    ("ttyAMA0 ttyS0 tty1\n", "terminal", "ttyS0"),  # s0-middle
    ("tty0\n", "terminal", "ttyS0"),  # s0-video
    ("ttyAMA0\n", "terminal", "ttyS0"),  # s0-pl011
    ("ttyS1\n", "terminal", "ttyS0"),  # s0-other
    ("ttyS01\n", "terminal", "ttyS0"),  # s0-prefix
    ("plttyS0\n", "terminal", "ttyS0"),  # s0-substring
    ("ttyS0,115200\n", "terminal", "ttyS0"),  # s0-serial-parameters
    ("\n", "terminal", "ttyS0"),  # s0-empty
    (None, "terminal", "ttyS0"),  # s0-unreadable
    ("ttyS0", "terminal", "ttyS0"),  # s0-truncated
    ("ttyS0\n", "absent", "ttyS0"),  # s0-no-node
    ("ttyS0\n", "file", "ttyS0"),  # s0-regular
    ("ttyS0\n", "dir", "ttyS0"),  # s0-directory
    ("tty0\nttyS0\n", "terminal", "ttyS0"),  # s0-other-line
    ("ttyS*\n", "terminal", "ttyS0"),  # s0-literal
    ("  ttyS0  \n", "terminal", "ttyS0"),  # s0-whitespace
    ("ttyS0 tty0 ttyS0\n", "terminal", "ttyS0"),  # s0-repeated
    ("ttyS0\n", "sibling", "ttyS0"),  # s0-runtime
    ("ttyS1 ttyAMA0\n", "sibling", "ttyS0"),  # s0-default
    ("ttyS0\n", "full", "ttyS0"),  # s0-full
    ("ttyS0\n", "blocked", "ttyS0"),  # s0-unwritable
    ("tty0 ttyS2\n", "full", "ttyS0"),  # s0-no-write
    ("ttyS0 tty0 ttyAMA0\n", "terminal", "both"),  # both
    ("ttyAMA0\n", "terminal", "both"),  # arm-only
    ("ttyS0\n", "terminal", "both"),  # pc-only
    ("tty0 ttyS1 ttyAMA1\n", "sibling", "both"),  # neither
    ("ttyS1\n", "sibling", "ttyS1"),  # bad-selection
    ("tty0  ttyS0\n", "terminal", ""),  # empty-selection
    ("ttyS*\n", "terminal", "ttyS*"),  # invalid-name
    ("ttyAMA0 ttyS0\n", "blocked-arm", "both"),  # arm-warning
    ("ttyAMA0 ttyS0\n", "blocked-pc", "both"),  # pc-warning
)


def rule(port):
    return (f'ACTION=="add|change", SUBSYSTEM=="tty", KERNEL=="{port}", '
            f'TEST=="/run/systemd/generator/getty.target.wants/serial-getty@{port}.service", '
            f'ENV{{SYSTEMD_WANTS}}+="serial-getty@{port}.service"\n').encode()


def program(both):
    source = (ROOT / "live/init").read_text()
    name = "live_serial_retry() ("
    body = "".join(
        f"live_serial_retry /dev/{port} /sys/class/tty/console/active /run {port} ||\n"
        f'    echo "Could not set up the live {port} login retry" >/dev/console\n'
        for port in RULES)
    assert source.count(name) == source.count(body + "echo BLASTO_LIVE_OVERLAY") == 1
    shell = source[source.index(name):source.index(body)]
    if not both:
        return shell + 'live_serial_retry "$@"\n'
    # Execute both calls and their error handling. Keep the real console untouched.
    for port in RULES:
        body = body.replace(f"/dev/{port} /sys/class/tty/console/active /run", '"$1" "$2" "$3"')
    return shell + body.replace(">/dev/console", ">&2")


def measure(scenario):
    report, layout, port = CASES[scenario]
    both = port == "both"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = root / "run"
        run.mkdir()
        settings = run / "udev/rules.d"
        sibling = settings / "80-other.rules"
        node = Path("/dev/null")  # Only for the character device test.
        if layout in ("absent", "file", "dir"):
            node = root / "port"
            if layout == "dir":
                node.mkdir()
            if layout == "file":
                node.touch()
        if layout == "full":
            (run / "udev").touch()
        blocked = {"blocked": port, "blocked-arm": "ttyAMA0", "blocked-pc": "ttyS0"}.get(layout)
        if blocked:
            (settings / RULES[blocked]).mkdir(parents=True)
        if layout == "sibling":
            sibling.parent.mkdir(parents=True)
            sibling.write_bytes(b"other")
        active = root / "active"
        if report is not None:
            active.write_bytes(report.encode())
        before = {p: p.read_bytes() for p in run.rglob("*") if p.is_file()}
        trial = subprocess.run(["/bin/sh", "-c", program(both), "check", node, active, run, port],
                               cwd=root, env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=5)
        assert not trial.stdout
        after = {p: p.read_bytes() for p in run.rglob("*") if p.is_file()}
        if trial.returncode:
            assert not both and before == after and trial.stderr
            return 2
        if both:
            expected = dict(before)
            for device, name in RULES.items():
                if device in report.split() and device != blocked:
                    expected[settings / name] = rule(device)
            assert after == expected
            if blocked:
                warning = f"Could not set up the live {blocked} login retry".encode()
                assert trial.stderr.count(warning) == trial.stderr.count(b"login retry") == 1
                return 2
        assert not trial.stderr
        if after == before:
            return 0
        if not both:
            assert after == {**before, settings / RULES[port]: rule(port)}
        return 1
