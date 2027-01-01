"""Measure the single-use owner check with a local shell and simulated UART."""
import io
import subprocess

import hyperv_reservation as reader

PROMPT = b"blasto@lab:~$ "


class Port(io.BytesIO):
    def __init__(self, data, batch):
        super().__init__(data)
        self.sent = bytearray()
        self.batch = batch

    def enter(self, step):
        pass

    def read(self, size):
        return super().read(min(self.batch, size))

    def write(self, data):
        self.sent.extend(data[:1])
        return 1


def syntax(nonce, case):
    # Only the inert counter runs in Bash. The real installed-system command
    # stays in Python. Neither path has an access request or a test secret.
    raw = reader.recheck(nonce)
    assert raw.startswith(reader.PREFLIGHT) and reader.setup.OWNER in raw
    assert all(s not in raw for s in (b"\n", b"HV_OWNER_", b"sudo ", b"HV_AUTH", b"eval "))
    assert len(raw) < 1500
    test = b'calls=$((calls+1)); test "$calls" -le ' + (b"1" if case == 21 else b"2")
    code = raw.replace(reader.setup.OWNER, test)
    assert code.count(test) == 1 and reader.setup.OWNER not in code
    before = b"calls=0\n"
    if case == 22:
        before += b"blasto_recheck() { return 1; }\n"
    script = before + code + b" || exit 3\ntest \"$calls\" = 1 || exit 4\n"
    script += b"printf 'prepared\\n'\n"
    if case == 23:
        script += b"(unset -f blasto_recheck) 2>/dev/null && exit 5\n"
    script += b"blasto_recheck\ntest \"$calls\" = 2\n"
    result = subprocess.run(["/bin/bash", "--noprofile", "--norc"], input=script,
                            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                            capture_output=True, timeout=5)
    assert not result.stderr
    if case == 22:
        assert result.returncode == 3 and not result.stdout
        return 0
    assert result.returncode == 0
    if case == 21:
        assert result.stdout == b"prepared\n\nHV_FAILURE\n"
        return 0
    assert result.stdout == b"prepared\n\nHV_OWNER_" + nonce + b"\n"
    return 2


def call(layout, nonce, case):
    good = b"\r\nHV_OWNER_" + nonce + b"\r\n"
    reply = {2: good, 3: PROMPT + good, 4: b"extra\n" + good,
             5: good.replace(nonce, b"b" * 32), 6: b"HV_FAILURE\n" + good,
             7: good + PROMPT + b"x", 8: b"", 9: good + b"> "}.get(case, good + PROMPT)
    port = Port(reply, 1 if case == 1 else 4096)
    guest = reader.DiskConsole(port, nonce)
    guest.private = io.StringIO(), layout
    guest.prepared = guest.private, nonce
    guest.phase = "DISKQUIET-prompt"
    if case == 10:
        guest.prepared = None
    if case == 11:
        guest.private = guest.private[0], ("shared" if layout == "aligned" else "aligned")
    if case == 12:
        guest.private = io.StringIO(), layout
    if case == 13:
        guest.phase = "PREPARED-prompt"
    if case == 14:
        guest.buffer = b"\n"
    if case == 15:
        guest.progress = guest.private
    if case == 16:
        guest.nonce = b"b" * 32
    if case == 17:
        guest.private = None
    if case == 18:
        guest.nonce = bytearray(nonce)
    try:
        guest.check(b"OWNER", b"true" if case == 19 else reader.setup.OWNER)
    except ValueError:
        success = False
    else:
        success = True
    assert guest.prepared is None
    assert port.sent == (b"blasto_recheck\n" if case < 10 else b"")
    if guest.private is not None:
        assert nonce.decode() not in guest.private[0].getvalue()
    # Even a fresh prompt cannot reuse a consumed or rejected preparation.
    guest.phase = "DISKQUIET-prompt"
    written = bytes(port.sent)
    try:
        guest.check(b"OWNER", reader.setup.OWNER)
    except ValueError:
        assert port.sent == written
    else:
        raise AssertionError("Repeated owner check")
    return int(success)


def measure(scenario):
    second, case = divmod(scenario, 24)
    layout = ("aligned", "shared")[second]
    nonce = (b"a" if second else b"0") * 32
    if case >= 20:
        return syntax(nonce, case)
    return call(layout, nonce, case)
