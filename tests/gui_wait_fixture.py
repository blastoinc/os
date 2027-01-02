"""Run the guest's real GTK wait loop with a clock and a simulated screen."""
import ast
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
import runpy
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

from desktop_restore_fixture import VM

CLIENT = runpy.run_path(str(Path(__file__).resolve().parents[1] / "installer/client.py"))


def guest_wait(scope):
    # The guest script checks disks and starts GTK at module scope. Load only
    # the wait loop. Neither the script path nor the function comes from a spec.
    path = Path(__file__).with_name("install-gui-guest.py")
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    show, = [stmt for stmt in tree.body if isinstance(stmt, ast.FunctionDef) and stmt.name == "show"]
    exec(compile(ast.Module(body=[show], type_ignores=[]), str(path), "exec"), scope)
    return scope["show"]


def exercise(frames, stage="complete", reply=None, cancelling=False, windows=False):
    frames = iter(frames)
    window = Mock()
    button = Mock()
    button.get_label.return_value = "Continue"
    screen = SimpleNamespace(seconds=0, labels=[])
    gtk = SimpleNamespace(events_pending=lambda: False, Button=type(button))

    def advance(delay):
        if delay != 0.1:
            raise ValueError("Unexpected poll delay")
        seconds, percent, *options = next(frames)
        mode = options[0] if options else ""
        screen.seconds = seconds
        screen.labels = {"stopped": ["SETUP STOPPED"], "paused": ["SETUP PAUSED"]}.get(mode, [])
        button.get_mapped.return_value = mode in ("ready", "paused")
        copy = mode.endswith("copy")
        active = copy or mode == "other"
        window.busy = (percent is not None or active) and mode not in ("idle", "idle-copy")
        if copy:
            activity = "Copying Debian and the Blasto tools from the read-only image"
        elif percent is None or mode == "unknown" or not 0 <= percent <= 100:
            activity = f"Other activity {percent}%"
        else:
            region = options[1] if len(options) > 1 else ("system" if windows else "disk")
            activity, _ = CLIENT["progress_details"]({"region": region, "percent": percent})
        window.activity.get_text.return_value = activity
        window.meter.get_mapped.return_value = mode != "unmapped"
        window.meter.get_visible.return_value = not active and mode != "hidden"
        window.meter.get_fraction.return_value = -1 if mode == "wrong" else (percent or 0) / 100
        window.explanation.get_visible.return_value = mode != "no-detail"
        window.spinner.get_visible.return_value = (active and mode != "hidden-copy") or mode == "spinner"
        window.spinner.get_mapped.return_value = mode != "unmapped-copy"

    def terminal(path):
        if path != "/dev/tty":
            raise ValueError("Unexpected file")
        return StringIO((reply or stage) + "\n")

    window.busy = False
    button.get_mapped.return_value = False
    clock = SimpleNamespace(monotonic=lambda: screen.seconds + 10, sleep=advance)
    show = guest_wait(dict(time=clock, Gtk=gtk, window=window, widgets=lambda _: [button],
                           labels=lambda: screen.labels, windows=windows, cancelling=cancelling, ui=CLIENT, open=terminal))
    out = StringIO()
    with redirect_stdout(out):
        try:
            result = show("Continue", stage)
        except TimeoutError as exc:
            if str(exc) != "Installer stopped advancing":
                raise
            return 2
        except RuntimeError as exc:
            if str(exc) not in ("Unexpected installer stop or pause", "Host did not verify the displayed stage"):
                raise
            return 0
        except AssertionError:
            return 4
    lines = out.getvalue().splitlines()
    if result is not button or lines[-1] != "BLASTO_GUI_SHOW " + stage:
        raise ValueError("Missing host exchange")
    return 3 if "BLASTO_GUI_EXTENDED" in lines else 1


CASES = [
    ([(1, None, "ready"), (4, None, "ready")],),  # close
    ([(2846, None, "ready"), (2849, None, "ready")],),  # before-limit
    ([(2847, None, "ready"), (2850, None, "ready")],),  # at-limit
    ([(100, 30), (2900, None, "ready"), (2903, None, "ready")],),  # active
    ([(600, 20), (3300, 60), (5200, None, "ready"), (5203, None, "ready")],),  # several
    ([(10, 1), (2849, None, "ready"), (2852, None, "ready")],),  # one-percent
    ([(300, 100), (2900, None, "ready"), (2903, None, "ready")],),  # finish-meter
    ([(100, 30), (2950, None, "ready")],),  # stalled
    ([(200, 0), (2850, None, "ready")],),  # zero
    ([(100, 30), (2400, 30), (2950, None, "ready")],),  # same
    ([(100, 30), (2400, 30, "unknown"), (2950, None, "ready")],),  # same-count
    ([(100, 70), (2400, 30), (2950, None, "ready")],),  # backwards
    ([(100, 70), (2300, 30), (2400, 70), (2950, None, "ready")],),  # replayed
    ([(400, 50, "unmapped"), (2850, None, "ready")],),  # unmapped
    ([(400, 50, "hidden"), (2850, None, "ready")],),  # hidden
    ([(400, 50, "idle"), (2850, None, "ready")],),  # idle
    ([(400, 50), (2850, None, "ready")], "review"),  # other-stage
    ([(5, None, "ready"), (8, None, "ready")], "complete", "other"),  # wrong-answer
    ([(800, 50), (3500, None, "ready"), (3503, None, "ready")], "complete", "other"),  # late-wrong-answer
    ([(100, 60), (120, None, "stopped")],),  # stopped
    ([(100, 60), (120, None, "paused")],),  # paused
    ([(1000, 60), (3000, None, "stopped")],),  # late-stop
    ([(100, None, "paused"), (103, None, "paused")], "missing"),  # missing
    ([(100, None, "paused"), (103, None, "paused")], "changed"),  # changed
    ([(100, 101)],),  # bad-percent
    ([(100, 50, "wrong")],),  # bad-fraction
    ([(100, 50, "spinner")],),  # busy-spinner
    ([(100, 50, "no-detail")],),  # hidden-detail
    ([(150, 100), (220, None, "copy"), (4800, None, "ready"), (4803, None, "ready")],),  # copy-grace
    ([(300, None, "copy"), (5997, None, "ready"), (6000, None, "ready")],),  # copy-at-limit
    ([(300, None, "copy"), (5996, None, "ready"), (5999, None, "ready")],),  # copy-last-second
    ([(100, None, "copy"), (2200, None, "other"), (4050, None, "copy"), (5800, None, "ready")],),  # copy-once
    ([(140, None, "hidden-copy"), (2850, None, "ready")],),  # copy-invisible
    ([(190, None, "unmapped-copy"), (2850, None, "ready")],),  # copy-unmapped
    ([(120, None, "idle-copy"), (2850, None, "ready")],),  # copy-idle
    ([(2800, None, "other"), (2850, None, "ready")],),  # copy-label
    ([(2750, None, "copy"), (2850, None, "ready")], "confirm",),  # copy-screen
    ([(2850, None, "copy")],),  # copy-too-late
    ([(270, None, "copy"), (3600, None, "stopped")],),  # copy-stop
    ([(170, None, "copy"), (3650, None, "paused")],),  # copy-pause
    ([(60, None, "copy"), (3950, None, "ready"), (3953, None, "ready")], "complete", "login",),  # copy-mismatch
    ([(80, None, "copy"), (3953, 50, "wrong")],),  # copy-invalid
    ([(80, None, "copy"), (2850, None, "ready")], "complete", None, True,),  # copy-cancel
    ([(5, None, "copy"), (200, None, "ready"), (204, None, "ready")],),  # copy-normal
]
HOST_TIMES = [3000, 4099, 4100, 4101]
# Frames contain seconds, percent and optional display mode and region.
# A Windows scan defaults to the system partition after the boot partition.
WINDOWS_CASES = [
    [(100, 100, "", "boot"), (2700, 1), (5400, 90), (5900, None, "ready"), (5903, None, "ready")],  # next-scan
    [(100, 70, "", "boot"), (2700, 70), (4500, None, "ready"), (4503, None, "ready")],  # tied-scan
    [(2800, 1), (3800, None, "ready"), (3803, None, "ready")],  # missed-boot
    [(2800, 7, "", "boot"), (3800, None, "ready"), (3803, None, "ready")],  # boot-only
    [(100, 100, "", "boot"), (2700, 0), (2950, None, "ready")],  # system-zero
    [(100, 100, "", "boot"), (2700, 70), (5200, 70), (5550, None, "ready")],  # system-same
    [(100, 100, "", "boot"), (2700, 70), (5200, 50), (5550, None, "ready")],  # system-regression
    [(100, 100, "", "boot"), (2700, 70), (4800, 50), (5200, 70), (5550, None, "ready")],  # system-replay
    [(100, 1, "", "boot"), (2700, 10), (5200, 100, "", "boot"), (5550, None, "ready")],  # boot-replay
    [(100, 1, "", "boot"), (2700, 30, "", "disk"), (2950, None, "ready")],  # wrong-region
    [(100, 1), (2700, 30, "unknown"), (2950, None, "ready")],  # unknown-region
    [(100, 100, "", "boot"), (2700, 30, "unmapped"), (2950, None, "ready")],  # unmapped-system
    [(100, 100, "", "boot"), (2950, 1)],  # late-system
    [(100, 10, "", "boot"), (200, None, "copy"), (5100, 95), (5900, None, "ready")],  # copy-fixed
    [(100, 100, "", "boot"), (2700, 30, "wrong")],  # bad-system
    [(100, 100, "", "boot"), (2600, 10, "unmapped"), (2700, 10), (4200, None, "ready"), (4203, None, "ready")],  # remapped-system
]


def host_wait(elapsed):
    rd, wr = os.pipe()
    with os.fdopen(rd, "rb") as reader, os.fdopen(wr, "wb", buffering=0) as writer, \
            patch.object(time, "monotonic", return_value=100) as clock:
        console = VM["Serial"](SimpleNamespace(stdout=reader), BytesIO(), 4100)
        writer.write(b"BLASTO_GUI_METER\n")
        clock.return_value += 2700
        console.wait(b"BLASTO_GUI_METER")
        if console.deadline != 4200:
            raise ValueError("Progress changed the boot deadline")
        writer.write(b"BLASTO_GUI_SHOW complete\n")
        clock.return_value = 100 + elapsed
        try:
            console.wait(b"BLASTO_GUI_SHOW complete")
        except TimeoutError:
            return 2
        return 1


def measure(arch, case):
    windows_start = len(CASES) + len(HOST_TIMES)
    if arch not in ("amd64", "arm64") or not 0 <= case < windows_start + len(WINDOWS_CASES):
        raise ValueError("Unknown installer wait case")
    if case < len(CASES):
        return exercise(*CASES[case])
    if case < windows_start:
        return host_wait(HOST_TIMES[case - len(CASES)])
    return exercise(WINDOWS_CASES[case - windows_start], windows=True)
