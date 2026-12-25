"""Drive the restore code with simulated Btrfs commands and real directory swaps.

Only the trusted, temporary test tree can be exchanged here. Guest tests cover
real snapshots, read-only properties, boot files, mounts and package state.
"""
from contextlib import nullcontext
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "recovery"))
import checkpoints


def restore(target, scenario):
    with tempfile.TemporaryDirectory() as tmp:
        store = checkpoints.Store.__new__(checkpoints.Store)
        store.top = Path(tmp)
        store.root = store.top / "@root"
        store.snapshots = store.top / "@snapshots"
        store.uuid = "00000000-0000-0000-0000-000000000001"
        key = "20261225T010000Z-abcdef123456"
        record = store.snapshots / key / "root"
        record.mkdir(parents=True)
        store.root.mkdir()
        original, recovered = "before-" + target, "checkpoint-" + target
        (store.root / "boot").write_text(original)
        (record / "boot").write_text(recovered)
        mount_checks = 0

        def simulate(*args):
            nonlocal mount_checks
            if args[0] == "findmnt":
                mount_checks += 1
                active = scenario == 4 or (scenario == 5 and mount_checks > 1)
                return f"{store.uuid} {store.top}" + (f"\n{store.uuid} /system" if active else "")
            if args[:3] == ("btrfs", "subvolume", "snapshot"):
                if args[3] != record or args[4].parent != store.top:
                    raise ValueError(args)
                shutil.copytree(args[3], args[4])
                if scenario == 8:
                    (args[4] / "boot").write_text("changed")
                return ""
            if args[:3] == ("btrfs", "property", "get"):
                return "ro=true" if scenario == 7 else "ro=false"
            if args == ("btrfs", "filesystem", "sync", store.top):
                if scenario == 9:
                    raise InterruptedError("initial sync")
                return ""
            raise ValueError(args)

        def verify(selected):
            if selected != key or scenario == 6:
                raise checkpoints.Refused("Invalid source")
            return record, {"kernel": target, "files": {"boot": recovered}}

        def contents(path, kernel):
            if kernel != target:
                raise ValueError(kernel)
            return {"boot": (path / "boot").read_text()}

        answer = f"RESTORE {store.uuid} {key}"
        if scenario == 1:
            answer = ""
        elif scenario == 2:
            answer = answer.replace(store.uuid, store.uuid[:-1] + "2")
        elif scenario == 3:
            answer = answer[:-1] + "7"
        guard = store.locked() if scenario == 10 else nullcontext()
        with guard, patch.object(store, "verify", verify), patch.object(checkpoints, "run", simulate), \
                patch.object(checkpoints, "boot_files", contents):
            try:
                displaced = store.restore(key, answer)
            except checkpoints.Refused as exc:
                result = {"Cancelled. No root was changed.": 1,
                          "Recovery requires an offline system disk": 2,
                          "Invalid source": 3, "Recovery clone must be writable": 4,
                          "Recovery clone failed validation": 4}[str(exc)]
            except InterruptedError as exc:
                if str(exc) != "initial sync":
                    raise
                result = 5
            except BlockingIOError:
                result = 6
            else:
                result = 0
                if not displaced.startswith("@failed-") or (store.top / displaced / "boot").read_text() != original:
                    raise ValueError("Previous root missing")
        if (record / "boot").read_text() != recovered:
            raise ValueError("Source changed")
        if (store.root / "boot").read_text() != (recovered if result == 0 else original):
            raise ValueError("Unexpected active root")
        return result
