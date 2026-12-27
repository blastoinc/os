"""Choose the older installed Desktop kernel on an offline QEMU console."""
import os
import re
import subprocess
import time


def kernel_menu(text):
    """The installed GRUB menu has exactly two entries after adding the previous kernel."""
    lines = [line for line in text.lower().splitlines() if "linux" in line]
    if len(lines) != 2 or "grub" not in text.lower():
        return False
    versions = [re.search(r"\b6[.,]12[.,]([0-9]{3})\b", line) for line in lines]
    if not all(versions) or not all("blasto" in line for line in lines):
        return False
    current, older = (int(match[1]) for match in versions)
    return current > older == 117 and all("graphics" not in line for line in lines)


def highlight(frame):
    """Locate the reverse-video band below GRUB's top border in a QEMU PPM."""
    with frame.open("rb") as stream:
        header = stream.readline(16) + stream.readline(32) + stream.readline(16)
        size = re.fullmatch(rb"P6\n([1-9][0-9]{0,3}) ([1-9][0-9]{0,3})\n255\n", header)
        if not size:
            return None
        width, height = map(int, size.groups())
        if (width > 4096 or height > 3072 or
                os.fstat(stream.fileno()).st_size != len(header) + width * height * 3):
            return None
        # Two thin rules enclose the menu. Only one entry should be highlighted.
        runs = []
        for y in range(height):
            row = stream.read(width * 3)
            if row.count(0) * 5 < len(row) * 3:
                if runs and runs[-1][1] == y:
                    runs[-1][1] += 1
                else:
                    runs.append([y, y + 1])
        if len(runs) != 3:
            return None
        (top, a), (start, end), (bottom, b) = runs
        line = end - start
        if a - top > 3 or b - bottom > 3 or not 8 <= line <= 48:
            return None
        return width, height, top, bottom, start, line


def position(band, index):
    if not band:
        return False
    _, _, top, bottom, start, line = band
    gap = start - top - line * index
    return 0 < gap < line and start + line <= bottom


def entry(frame, index):
    band = highlight(frame)
    if not position(band, index):
        return None
    # The firmware font can make the final 7 in 6.12.117 look like a question
    # mark. None of the two labels contains one. Keep exact version checks.
    result = subprocess.run(["tesseract", frame, "stdout", "-l", "eng", "--psm", "6",
                             "-c", "tessedit_char_blacklist=?"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=dict(os.environ, OMP_THREAD_LIMIT="1"), timeout=8, check=True, text=True)
    if not kernel_menu(result.stdout) or (index and "automatically" in result.stdout.lower()):
        return None
    return band


def select(execute, folder, deadline):
    def send(key):
        execute({"execute": "send-key", "arguments": {
            "keys": [{"type": "qcode", "data": key}], "hold-time": 135,
        }})

    def observe(name, index):
        path = folder / name
        execute({"execute": "screendump", "arguments": {"filename": str(path)}})
        return entry(path, index)

    stop = min(deadline, time.monotonic() + 150)
    while time.monotonic() < stop:
        time.sleep(0.24)
        first = observe("boot.ppm", 0)
        if not first:
            continue
        if time.monotonic() >= stop:
            break
        send("down")
        time.sleep(0.75)
        second = observe("selected.ppm", 1)
        width, height, top, bottom, start, line = first
        if second != (width, height, top, bottom, start + line, line) or time.monotonic() >= stop:
            break
        send("ret")
        return
    raise RuntimeError("Cannot confirm the older Desktop kernel. Check GRUB captures and English Tesseract data.")
