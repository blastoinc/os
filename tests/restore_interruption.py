"""Stop a disposable VM only at an observed stage, then check both root trees."""
import re

from power_update import KEY, cut_power

STAGES = ("before", "exchange", "synced")


def device(folder, mode):
    file = folder / "offline.qcow2"
    if mode not in ("restore", "inspect") or not file.is_file() or file.is_symlink() or "," in str(file):
        raise ValueError("Use the new temporary recovery overlay")
    if file.samefile(folder / "test.qcow2"):
        raise ValueError("The recovery VM and offline system must be separate")
    access = "on" if mode == "inspect" else "off"
    return ["-drive", f"if=none,id=offline,format=qcow2,readonly={access},file={file}",
            "-device", "virtio-blk-pci,drive=offline,addr=0x5,serial=BLASTO-OFFLINE,bootindex=3"]


def validate(key, stage):
    if not re.fullmatch(KEY, key) or stage not in STAGES:
        raise ValueError("Unexpected restore exercise")


def evidence(console, key, stage, *, inspect=False):
    validate(key, stage)
    # sudo may allocate a nested terminal. Both terminals can add CR to LF.
    line = console.wait(rb"(?:^|[\r\n])BLASTO_RESTORE_(PAUSED|CHECKED) ([a-z]+) (" +
                        KEY + rb") (original|restored)\r{0,2}\n")
    action, actual, snapshot, state = line.groups()
    if (snapshot != key or actual != stage.encode() or
            action != (b"CHECKED" if inspect else b"PAUSED")):
        raise ValueError("Wrong checkpoint or interruption stage")
    expected = b"original" if stage == "before" else b"restored"
    # After the name exchange but before its filesystem sync, either whole
    # tree may be visible after power loss. Never allow a mix of the two.
    if state != expected and not (inspect and stage == "exchange"):
        raise ValueError("Unexpected root selected at the recovery boundary")
    return state.decode()


def interrupt(console, key, stage, execute, proc):
    state = evidence(console, key, stage)
    cut_power(execute, proc)
    return state
