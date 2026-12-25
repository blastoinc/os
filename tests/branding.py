"""Test the actual offline branding builder with a temporary asset tree."""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def exercise(target, scenario):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "scripts").mkdir()
        tool = base / "scripts/brand-assets"
        shutil.copy2(ROOT / "scripts/brand-assets", tool)
        assets = base / "branding"
        shutil.copytree(ROOT / "branding", assets, symlinks=True)
        dest = base / target
        dest.mkdir()
        arg = "--verify"
        if scenario == 1:
            (assets / "blasto-lockup-dark.svg").unlink()
        elif scenario == 2:
            with (assets / "blasto-mark-solid-512.png").open("ab") as icon:
                icon.write(b"changed")
        elif scenario == 3:
            pins = assets / "SHA256SUMS"
            pins.write_text("\n".join(pins.read_text().splitlines()[:-1]) + "\n")
        elif scenario == 4:
            file = assets / "blasto-lockup-light.svg"
            file.rename(base / "linked.svg")
            file.symlink_to(base / "linked.svg")
        elif scenario == 5:
            arg = dest
            (dest / "screen.png").write_bytes(b"keep")
        result = subprocess.run([tool, arg], cwd=base, capture_output=True, timeout=15)
        if scenario == 5 and (dest / "screen.png").read_bytes() != b"keep":
            raise ValueError("Overwrote existing wallpaper")
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr)
        return result.returncode


def sizes(folder):
    result = {}
    for path in folder.glob("*.png"):
        with path.open("rb") as image:
            header = image.read(24)
        if header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
            raise ValueError(path)
        result[path.name] = struct.unpack(">II", header[16:])
    return result


def render():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        subprocess.run([ROOT / "scripts/brand-assets", path], check=True, timeout=90)
        expected = {"screen.png": (1920, 1080), "horizon.png": (1920, 1080),
                    "lockup.png": (636, 201), "blasto-os.png": (512, 512)}
        if sizes(path) != expected:
            raise ValueError(sizes(path))
        if (path / "screen.png").read_bytes() == (path / "horizon.png").read_bytes():
            raise ValueError("Wordmark absent from desktop")
        if (path / "blasto-os.png").read_bytes() != (ROOT / "branding/blasto-mark-solid-512.png").read_bytes():
            raise ValueError("App icon changed")
        scene = ET.parse(ROOT / "desktop/screen.svg").getroot()
        names = [item.get("{http://www.w3.org/1999/xlink}href")
                 for item in scene.findall("{http://www.w3.org/2000/svg}image")]
        if names != ["horizon.svg", "../branding/blasto-lockup-dark.svg"]:
            raise ValueError(names)
        print("Local wordmark, original icon and two wallpaper renders passed")


if __name__ == "__main__":
    render()
