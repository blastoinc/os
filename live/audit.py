"""Check the new live filesystem before compression. Never print the machine ID."""
from pathlib import Path
import hashlib
import re
import subprocess
import sys


# The OS tools and branding are separate from the products served by Blasto.
# Reject residual package records too. A removed package can leave configuration.
PRODUCTS = {"vibe", "bots", "pulse", "node", "command-center", "core", "admin", "stack-installer",
            "core-safety", "blasto-stack", "blasto-stack-installer"}
PRODUCTS |= {name + "-desktop" for name in PRODUCTS} | {"blasto-" + name for name in PRODUCTS}


def check_products(records):
    for name in records:
        if name.split(":")[0] in PRODUCTS:
            raise ValueError("Rebuild from a clean base without Blasto product packages")


def check_installer_paths(names):
    for path in names:
        target = Path(path.lower())
        if (target.suffix in (".deb", ".appimage", ".rpm") or
                {"app-runtime", "apps", "stack-installer", "blasto-stack"} & set(target.parts)):
            raise ValueError("Product packages do not belong in the live installer")


def check_bytes(image, marker):
    if not re.fullmatch(b"[0-9a-f]{32}", marker):
        raise ValueError("Expected the provisioned build machine identity")
    with image.open("rb") as disk:
        tail = b""
        while data := disk.read(1024 * 1024):
            if marker in tail + data:
                raise ValueError("Old machine identity still present in the filesystem")
            tail = data[-31:]


def read(image, path):
    result = subprocess.run(["debugfs", "-R", f"cat {path}", image], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True, timeout=60)
    if not result.stdout:
        raise ValueError(f"Missing {path}. Rebuild the guest from the current sources")
    return result.stdout


DISPLAY_RULE = "71-blasto-display.rules"


def verify_display_rule(content):
    expected = Path(__file__).resolve().parents[1] / "desktop" / DISPLAY_RULE
    if content != expected.read_bytes():
        raise ValueError("Rebuild Desktop with the current EFI display rule")


def verify_desktop_cache(arch, requested, manifest):
    if arch not in ("amd64", "arm64"):
        raise ValueError("Unknown desktop architecture")
    found = set()
    for line in manifest.splitlines():
        match = re.fullmatch(r"[0-9a-f]{64}  \./([a-z0-9.+-]+)_[^/\s_]+_(amd64|arm64|all)\.deb", line)
        if not match or match[2] not in (arch, "all") or match[1] in found:
            raise ValueError("Invalid desktop package cache. Rebuild the desktop profile")
        found.add(match[1])
    missing = set(requested.split()) - found
    if missing:
        raise ValueError(f"Run scripts/cache-profile {arch} desktop. Missing " + ", ".join(sorted(missing)))


def verify_source(text, profile, arch, packages, version):
    identity = {"ID=debian", "VERSION_CODENAME=trixie", "IMAGE_ID=blasto-os",
                'PRETTY_NAME="Blasto OS (Debian 13, development)"'}
    if profile == "desktop":
        identity.add("LOGO=blasto-os")
        required = {"python3-gi": arch, "gir1.2-gtk-3.0": arch, "firefox-esr": arch,
                    "qtxdg-tools": arch, "desktop-file-utils": arch, "xdg-utils": "all",
                    "pkexec": arch, "xdg-user-dirs": arch, "adwaita-icon-theme": "all",
                    "librsvg2-common": arch, "xserver-xorg-video-fbdev": arch}
        for key, cpu in required.items():
            if not any(row.startswith(key + "\t") and row.endswith("\t" + cpu)
                       for row in packages.splitlines()):
                raise ValueError(f"Rebuild Desktop with {key} for {cpu}")
    check_products(line.split("\t", 1)[0] for line in packages.splitlines())
    rows = [line for line in packages.splitlines() if line.startswith("blasto-hw\t")]
    if (profile not in ("core", "desktop") or arch not in ("amd64", "arm64")
            or not identity <= set(text.splitlines())
            or not version or rows != [f"blasto-hw\t{version}\t{arch}"]):
        raise ValueError("Rebuild the guest with the current Blasto OS identity and tool package")


def audit(mode, image, state, *args):
    status = read(image, "/var/lib/dpkg/status")
    check_products(line[9:].strip().decode("ascii") for line in status.splitlines() if line.startswith(b"Package: "))
    fingerprint = hashlib.sha256(status).digest()
    if mode == "before":
        profile, arch, listing = args
        version = subprocess.check_output(["dpkg-deb", "-f", f"out/blasto-hw-{arch}.deb", "Version"],
                                          text=True, timeout=30).strip()
        verify_source(read(image, "/etc/os-release").decode(), profile, arch, Path(listing).read_text(), version)
        if profile == "desktop":
            verify_display_rule(read(image, "/usr/lib/udev/rules.d/" + DISPLAY_RULE))
        marker = read(image, "/etc/machine-id").strip()
        with state.open("xb") as stream:
            stream.write(fingerprint + marker)
    elif mode == "after":
        original = state.read_bytes()
        if original[:32] != fingerprint:
            raise ValueError("Package database changed during copy")
        check_bytes(image, original[32:])
    else:
        raise ValueError("Expected before or after")


if __name__ == "__main__":
    try:
        if sys.argv[1] == "desktop-cache":
            verify_desktop_cache(sys.argv[2], Path("vm/desktop.packages").read_text(), Path(sys.argv[3]).read_text())
        else:
            audit(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), *sys.argv[4:])
    except (OSError, ValueError, subprocess.SubprocessError) as failure:
        sys.exit(f"Build-state check stopped. {failure}")
