"""Exercise mixed optional selections and service links without opening a browser."""
from pathlib import Path
import os
import subprocess
import tempfile

from stack_fixture import FIXTURES, ROOT, fixture, stack


def check(arch):
    policy = [ROOT / "out" / f"app-choice-{arch}"]
    if arch == "arm64":
        policy = ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu"), *policy]
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        source, dest = folder / "source", folder / "apps"
        assert stack.packages(dest, arch) == {}
        assert stack.decide({}, "desktop", arch, {}, policy) == ({}, {})
        fixture(source, arch)
        stack.stage(source, arch, FIXTURES / "publisher.asc", dest)
        inventory = stack.packages(dest, arch)

        def choose(mapping, profile="desktop"):
            return stack.decide(mapping, profile, arch, inventory, policy)

        for mapping, profile in (({"vibe": "install"}, "core"), ({"bots": "install"}, "desktop"),
                                 ({"vibe": "install-link"}, "core"), ({"bots": "install-link"}, "desktop"),
                                 ({"command-center": "install-link"}, "desktop"),
                                 ({"vibe": "activate"}, "desktop"), ({"pulse": False}, "desktop"),
                                 ({"trial_days": 365}, "desktop"), ({"../file": "link"}, "desktop"),
                                 ({"vibe": "install", "other": "link"}, "desktop")):
            try:
                choose(mapping, profile)
            except ValueError:
                pass
            else:
                raise AssertionError(mapping)
        chosen, links = choose({"vibe": "install-link", "pulse": "install", "node": "link"})
        assert set(chosen) == {"vibe", "pulse"}
        assert links == {"vibe": "https://blasto.dev/trial/?plan=vibe", "node": "https://blasto.dev/node/"}
        chosen, links = choose({"vibe": "install", "bots": "link", "command-center": "link"})
        assert set(chosen) == {"vibe"}
        assert links == {"bots": "https://blasto.dev/trial/?plan=bots",
                         "command-center": "https://blasto.dev/#command-center"}
        assert set(choose({"pulse": "install", "vibe": "install"})[0]) == {"pulse", "vibe"}
        target = folder / "target"
        stack.write_links(target, {})
        assert not target.exists()
        stack.write_links(target, links)
        launchers = list(target.rglob("*.desktop"))
        assert len(launchers) == 2
        for path in launchers:
            subprocess.run(["desktop-file-validate", path], check=True)
            text = path.read_text()
            assert "Exec=/usr/bin/xdg-open" in text and "Autostart" not in text
        print(f"{arch} skip, mixed selection, unavailable apps, menu links and input validation passed")


for cpu in ("amd64", "arm64"):
    check(cpu)
