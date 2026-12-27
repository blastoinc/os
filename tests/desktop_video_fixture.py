"""Use synthetic PPM frames, a simulated clock and a stub encoder. A real test needs QEMU."""
import base64
from contextlib import redirect_stdout, redirect_stderr
import hashlib
from io import BytesIO, StringIO
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import desktop_devices_guest as guest
import desktop_video as video

SIZE = 640, 480
RGB = (bytes((218, 56, 48)), bytes((32, 173, 79)), bytes((41, 96, 219)))
HEADER = b"\x1a\x45\xdf\xa3 fixture V_VP8"


def frame(phase, case=0):
    colors = list(RGB[phase:] + RGB[:phase])
    if case in (3, 4):
        colors[0] = bytes((242 if case == 3 else 243, 56, 48))
    if case == 7:
        colors.reverse()
    if case in (8, 9):
        colors = [RGB[0] if case == 8 else bytes(3)] * 3
    row = colors[0]*212 + colors[1]*216 + colors[2]*212
    data = bytearray(row*480)
    if case in (5, 6):
        for y in [192] if case == 5 else [192, 216]:
            for x in [160, 320, 480]:
                where = 3*(640*y+x)
                data[where:where+3] = bytes(3)
    head = {12: b"P3\n640 480\n255\n", 13: b"P6\n640 480\n127\n"}.get(case, b"P6\n640 480\n255\n")
    return head + (data[:-1] if case == 10 else data+b"x" if case == 11 else data)


def sample(case):
    with TemporaryDirectory() as work:
        path = Path(work) / "frame.ppm"
        expected = case if case < 3 else 0
        if case == 15:
            target = path.with_suffix(".target")
            target.write_bytes(frame(0))
            path.symlink_to(target)
        elif case != 16:
            path.write_bytes(frame(expected, case))
        size = {14: (800, 600), 17: (640, 479)}.get(case, SIZE)
        observed = video.phase(path, size)
        if observed is not None and observed != expected:
            raise AssertionError("Wrong color classification")
        return int(observed is not None)


def sequence(case):
    order = {
        18: "0120", 19: "0120120", 20: "000111222000111222", 21: "000000",
        22: "01201020", 23: "0210210210", 24: "0?1?2?0?1?2?0",
        25: "120120120", 26: "010120120",
    }[case]
    count = 0
    for char in order:
        count = video.advance(count, None if char == "?" else int(char))
    return int(count == 7)


def transfer(case):
    data = {28: HEADER[1:], 29: HEADER.replace(b"VP8", b"VP9")}.get(case, HEADER)
    if case in (30, 31):
        data = HEADER.ljust(32768 + int(case == 31), b"x")
    raw = base64.encodebytes(data)
    raw = {32: b"\n"+raw, 34: b"@"+raw, 35: b"a"*80+b"\n"}.get(case, raw)
    try:
        result = guest.receive_video(BytesIO(raw + (b"" if case == 33 else b".\n")))
    except ValueError:
        return 0
    assert result == data
    return 1


def options(arch, case):
    program = Path(__file__).with_name("desktop-devices.py")
    if case == 36:
        with patch("subprocess.Popen") as proc:
            launch = runpy.run_path(str(program))["run"]
            try:
                launch(arch, 60, True, video=True)
            except ValueError as error:
                assert "default display" in str(error)
                proc.assert_not_called()
                return 0
        raise AssertionError("Conflicting options accepted by the runner")
    flag = {37: "--ramfb", 38: "--resize"}[case]
    with patch.object(sys, "argv", [str(program), arch, flag, "--video"]), \
            redirect_stderr(StringIO()) as message, patch("subprocess.Popen") as proc:
        try:
            runpy.run_path(str(program), run_name="__main__")
        except SystemExit as error:
            assert error.code == 2 and flag in message.getvalue() and "--video" in message.getvalue()
            proc.assert_not_called()
            return 0
    raise AssertionError("Incompatible video options accepted")


def encode(case):
    data = {40: HEADER.ljust(32769, b"x"), 41: HEADER.replace(b"VP8", b"VP9")}.get(case, HEADER)
    with patch.object(video.subprocess, "run") as run:
        run.return_value.stdout = data
        try:
            actual = video.make_clip()
        except ValueError:
            return 0
    command, = run.call_args.args
    assert command[0] == "ffmpeg" and command[-1] == "pipe:1" and "-an" in command
    assert command[command.index("-i")+1] == "pipe:0" and command[command.index("-vcodec")+1] == "libvpx"
    source = run.call_args.kwargs["input"]
    assert len(source) == 336*192*3*24
    for i in range(3):
        for j in range(3):
            offset = (i*336*192*8+j*112)*3
            assert source[offset:offset+3] == RGB[(i+j) % 3]
    return int(actual == data)


def monitor(case):
    images = [frame(i) for i in range(3)]
    console = Mock(deadline=900)
    samples = []

    def qmp(request):
        assert request["execute"] == "screendump"
        target = Path(request["arguments"]["filename"])
        assert target.parent.parent == folder
        step = 0 if case == 43 else len(samples) % 3
        target.write_bytes(images[step])
        samples.append(step)

    with TemporaryDirectory() as work, patch.object(video, "time") as clock, redirect_stdout(StringIO()):
        folder = Path(work).resolve()
        clock.monotonic.side_effect = lambda: 20 * len(samples)
        try:
            video.watch(console, qmp, folder, SIZE, HEADER)
        except RuntimeError as exc:
            assert "two full VP8 cycles" in str(exc) and len(samples) >= 7
            assert console.send.call_count == 1
            return 0
        assert samples == [0, 1, 2, 0, 1, 2, 0]
        assert console.send.call_args_list[0].args == (base64.encodebytes(HEADER)+b".",)
        assert console.send.call_args.args == (b"finished",)
        ready, window, closed = (c.args[0] for c in console.wait.call_args_list)
        assert ready == b"BLASTO_VIDEO_READY" and closed == b"BLASTO_VIDEO_CLOSED"
        assert hashlib.sha256(HEADER).hexdigest().encode() in window
        for i, step in enumerate(samples, 1):
            assert (folder / f"video-{i}.ppm").read_bytes() == images[step]
    return 1


def measure(arch, case):
    if case < 18:
        return sample(case)
    if case < 27:
        return sequence(case)
    if case < 36:
        return transfer(case)
    if case < 39:
        return options(arch, case)
    if case < 42:
        return encode(case)
    return monitor(case)
