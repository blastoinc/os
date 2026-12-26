"""Exercise the guest checks with controlled dpkg responses. Never inspect host packages."""
from pathlib import Path
import subprocess
from unittest.mock import Mock, patch

from install_kvm_fixture import VM
import windows_guest

SCRIPTS = (("apt-guest", 1), ("installed-docker", 1), ("installed-kernel", 1),
           ("installed-mirror", 2), ("installed-network", 1), ("installed-update", 3))
STUBS = r"""
dpkg() {
    [[ $# == 1 && $1 == --audit ]] || return 127
    echo audit >&2
    if [[ $REPORT == yes ]]; then echo 'partially installed package'; fi
    return "$STATUS"
}
exec_in() { echo guest-root >&2; "$@"; }
"""


def serial(windows):
    console = Mock()
    if windows:
        with patch.dict(windows_guest.VM, authenticate=Mock()):
            windows_guest.guest(console, b"test", False)
    else:
        VM["require_clean_packages"](console, windows_guest.FAIL)
    assert console.wait.call_args_list[0].args == (b"BLASTO_DPKG_OK",)
    return console.send.call_args_list[0].args[0].decode()


def guards(name, count):
    """Read the two commands as shipped. Do not run setup, mounts or any fault injection."""
    lines = Path(__file__).with_name(name).read_text().splitlines()
    strict = next(line for line in lines if line.startswith("set "))
    assert strict == "set -euo pipefail"
    starts = [i for i, line in enumerate(lines) if "dpkg --audit" in line and not line.startswith("exec_in ")]
    assert len(starts) == count
    for i in starts:
        yield "\n".join([strict, *lines[i:i+2], "echo BLASTO_DPKG_OK"])


def measure(_arch, path, response):
    if path < 2:
        checks = [serial(path == 1)]
    else:
        checks = guards(*SCRIPTS[path - 2])
    results = []
    for check in checks:
        run = subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c", STUBS + check],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
                             env={"PATH": "/nonexistent", "LC_ALL": "C",
                                  "REPORT": "yes" if response in (1, 3) else "no",
                                  "STATUS": "2" if response in (2, 3) else "0"})
        assert run.stderr.splitlines() == (["guest-root", "audit"] if path == 2 else ["audit"])
        if run.stdout == "BLASTO_DPKG_OK\n":
            assert run.returncode == 0
            results.append(1)
        else:
            if path < 2:
                assert run.stdout == "BLASTO_TEST_FAILED\n"
            else:
                assert run.returncode and not run.stdout
            results.append(0)
    assert results and len(set(results)) == 1
    return results[0]
