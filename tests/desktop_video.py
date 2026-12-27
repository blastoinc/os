"""Decode a short, locally generated VP8 chart in the real Firefox window of a live test VM."""
import base64
import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

# Red, green and blue bands. Each rotation lasts two seconds.
COLORS = (bytes((218, 56, 48)), bytes((32, 173, 79)), bytes((41, 96, 219)))
ORDER = (0, 1, 2, 0, 1, 2, 0)


def make_clip():
    def band(phase):
        line = b"".join(COLORS[(phase+i) % 3] * 112 for i in range(3))
        return line * 192 * 8

    # No filesystem inputs, network, microphone or prebuilt media.
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-video_size", "336x192", "-framerate", "4", "-i", "pipe:0", "-an", "-pix_fmt", "yuv420p",
           "-vcodec", "libvpx", "-threads", "1", "-g", "8", "-b:v", "100k", "-f", "webm", "pipe:1"]
    data = subprocess.run(cmd, input=b"".join(map(band, range(3))), stdout=subprocess.PIPE,
                          check=True, timeout=45).stdout
    if len(data) > 32768 or not data.startswith(b"\x1a\x45\xdf\xa3") or b"V_VP8" not in data:
        raise ValueError("Expected a small VP8 WebM from FFmpeg")
    return data


def phase(path, size):
    w, h = size
    if not (640 <= w <= 8192 and 480 <= h <= 8192):
        return None
    header = f"P6\n{w} {h}\n255\n".encode()
    if path.is_symlink() or not path.is_file():
        return None
    with path.open("rb") as image:
        if image.read(len(header)) != header or os.fstat(image.fileno()).st_size != len(header) + w*h*3:
            return None
        order = []
        for x in (w//4, w//2, 3*w//4):
            samples = []
            for y in range(8, 13):
                image.seek(len(header) + 3*(w*(h*y//20) + x))
                pixel = image.read(3)
                if len(pixel) != 3:
                    return None
                for i, reference in enumerate(COLORS):
                    if max(abs(a-b) for a, b in zip(pixel, reference)) <= 24:
                        samples.append(i)
            matches = [i for i in range(3) if samples.count(i) >= 4]
            if not matches:
                return None
            order.append(matches[0])
    if order == [(order[0]+i) % 3 for i in range(3)]:
        return order[0]
    return None


def advance(count, observed):
    if observed is None or (count and observed == ORDER[count-1]):
        return count
    if observed == ORDER[count]:
        return count + 1
    # Do not combine partial loops across a reversed or skipped transition.
    return int(observed == 0)


def watch(console, execute, path, size, clip):
    console.wait(b"BLASTO_VIDEO_READY")
    console.send(base64.encodebytes(clip) + b".")
    checksum = hashlib.sha256(clip).hexdigest().encode()
    console.wait(b"BLASTO_VIDEO_WINDOW " + checksum + rb"\r*\n")
    print("Started Firefox ESR with a temporary profile", flush=True)
    deadline = min(console.deadline, time.monotonic() + 240)
    count = 0
    with TemporaryDirectory(dir=path) as folder:
        while time.monotonic() < deadline:
            frame = Path(folder).resolve() / "sample.ppm"
            execute({"execute": "screendump", "arguments": {"filename": str(frame)}})
            step = advance(count, phase(frame, size))
            if step > count:
                os.replace(frame, path / f"video-{step}.ppm")
            else:
                frame.unlink()
            count = step
            if count == len(ORDER):
                console.send(b"finished")
                console.wait(b"BLASTO_VIDEO_CLOSED")
                print("Firefox showed two full VP8 color cycles", flush=True)
                return
            time.sleep(0.35)
    raise RuntimeError("Did not see two full VP8 cycles on the virtual display")
