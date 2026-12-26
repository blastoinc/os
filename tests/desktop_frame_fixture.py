"""Small QMP screen examples, independent of guest credentials and host displays."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

import desktop_frame

HEADER = b"P6\n8 8\n255\n"
BLACK = HEADER + bytes(192)
PAINTED = HEADER + bytes(range(192))
PREVIOUS = HEADER + bytes(reversed(range(192)))


def measure(case):
    bad = {
        1: BLACK, 2: HEADER + b"\x90\x00\xff" * 64, 4: PAINTED[:-1], 5: PAINTED + b"x",
        6: PAINTED.replace(b"P6", b"P5"), 7: PAINTED.replace(b"255", b"256"),
        8: PAINTED.replace(b"8 8", b"0 8"), 9: PAINTED.replace(b"8 8", b"8 0"),
        10: PAINTED.replace(b"8 8", b"1x8"), 11: HEADER,
        14: HEADER + bytes(i % 31 for i in range(192)),
    }
    good = {13: HEADER + bytes(range(32)) * 6,
            20: b"P6\n160 160\n255\n" + bytes(160 * 160 * 3 - 64) + bytes(range(64))}.get(case, PAINTED)
    attempts = []
    with TemporaryDirectory() as name, patch("desktop_frame.time.sleep") as delay:
        root = Path(name).resolve()
        target = root / "installed.ppm"
        # Leave a previous result in place to exercise repeat runs.
        target.write_bytes(PREVIOUS)

        def monitor(request):
            assert request["execute"] == "screendump"
            path = Path(request["arguments"]["filename"])
            assert path.parent.parent == root and path.name == target.name and not path.exists()
            attempts.append(path)
            n = len(attempts)
            if case == 18 or (case == 19 and n == 2):
                raise RuntimeError("Monitor failed")
            if case == 17 or (case == 3 and n == 1):
                return
            if case == 12 and n == 1:
                path.symlink_to(target)
            elif case == 21 and n == 1:
                path.mkdir()
            elif case == 16 or (case == 15 and n < 16) or (case in (19, 22) and n == 1):
                path.write_bytes(BLACK)
            elif case == 22 and n == 2:
                path.write_bytes(PAINTED[:-1])
            else:
                path.write_bytes(bad.get(case, good) if n == 1 else good)

        try:
            desktop_frame.capture(monitor, target)
        except RuntimeError as error:
            if case in (18, 19):
                assert str(error) == "Monitor failed" and len(attempts) == case - 17
            else:
                assert str(error).startswith("No complete desktop image") and len(attempts) == 16
            assert target.read_bytes() == PREVIOUS
            return 0
        finally:
            assert delay.call_args_list == [call(1)] * (len(attempts) - 1)
            assert list(root.iterdir()) == [target]
        assert target.read_bytes() == good
        if case in (15, 22):
            assert len(attempts) == (16 if case == 15 else 3)
        return 1 if len(attempts) == 1 else 2
