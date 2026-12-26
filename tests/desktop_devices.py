"""Check the test USB event sequence and QEMU's output-only sound recording."""
import array
import math
import sys
import wave

import desktop_frame


def backdrop(frame, size):
    """Sample both sides of the stock Blasto wallpaper, clear of the entry and panel."""
    width, height = size
    with frame.open("rb") as image:
        if (image.readline(16) != b"P6\n" or image.readline(32) != f"{width} {height}\n".encode()
                or image.readline(16) != b"255\n"):
            return ()
        start = image.tell()
        samples = []
        for x in (width // 11, width * 10 // 11):
            side = []
            for n in range(4, 28):
                y = height * n // 32
                image.seek(start + 3 * (y * width + x))
                side.append(image.read(3))
            # A panel and the input window can be visible on an unfinished black or white desktop.
            if len(set(side)) < 8 or any(len(rgb) != 3 for rgb in side):
                return ()
            samples.extend(side)
        return tuple(samples)


def capture_display(execute, target, size, expected, *, original=None):
    if size != expected:
        raise ValueError("GTK reports an unexpected resolution")
    reference = None
    if original is not None:
        reference = backdrop(original, size)
        if not reference:
            raise ValueError("No baseline for the restored mode")

    def ready(frame):
        colors = backdrop(frame, size)
        # Let the cursor or small transient overlay obscure a few samples.
        return colors and (reference is None or sum(a == b for a, b in zip(colors, reference)) >= 40)

    desktop_frame.capture(execute, target, confirm=ready)


def pointer(width, height, x, y):
    if not (1 < width <= 16384 and 1 < height <= 16384 and 0 < x < width and 0 < y < height):
        raise ValueError("Pointer target is outside the desktop")
    return [{"type": "abs", "data": {"axis": axis, "value": round(coord * 32767 / (extent - 1))}}
            for axis, extent, coord in (("x", width, x), ("y", height, y))]


def press(button):
    if button == "left":
        kind, data = "btn", {"button": "left"}
    elif button in ("b", "l", "a", "s", "t", "o", "ret"):
        kind, data = "key", {"key": {"type": "qcode", "data": button}}
    else:
        raise ValueError("Unexpected input event")
    return [{"type": kind, "data": dict(data, down=down)} for down in (True, False)]


def tone_samples(rate, frequency):
    phases = [2 * math.pi * frequency * i / rate for i in range(rate // 20)]
    return [math.cos(x) for x in phases], [math.sin(x) for x in phases]


def recognizable(samples, tone):
    # A matching sinusoid must account for most of the block's energy.
    # A volume change or unknown starting phase does not change its pitch.
    energy = sum(x * x for x in samples)
    if energy < len(samples) * 32 ** 2:
        return False
    projection = sum(sum(sample * coefficient for sample, coefficient in zip(samples, basis)) ** 2
                     for basis in tone)
    return 2 * projection > 0.6 * len(samples) * energy


def verify_recording(file):
    """Require 200 ms of each pitch in order, in complete 50 ms blocks."""
    with wave.open(str(file), "rb") as stream:
        rate = stream.getframerate()
        if (stream.getsampwidth() != 2 or stream.getnchannels() != 2 or
                rate not in (44100, 48000) or stream.getcomptype() != "NONE"):
            raise ValueError("Expected a stereo PCM recording")
        matched = []
        for frequency in (440, 880):
            basis = tone_samples(rate, frequency)
            count = 0
            while count < 4:
                raw = stream.readframes(rate // 20)
                if len(raw) != (rate // 20) * 4:
                    raise ValueError(f"Could not confirm {frequency} Hz from the guest")
                block = array.array("h", raw)
                if sys.byteorder != "little":
                    block.byteswap()
                if all(recognizable(block[channel::2], basis) for channel in (0, 1)):
                    count += 1
            matched.append(frequency)
        return tuple(matched)
