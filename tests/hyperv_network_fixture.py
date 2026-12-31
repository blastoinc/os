"""Use temporary files and simulated devices, serial commands and host transitions."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import base64
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hyperv_console import Console
from hyperv_console_fixture import Serial, TOKEN
import hyperv_local_fixture as host
from hyperv_local_live_fixture import ENV
import hyperv_local_live as live
import hyperv_network as network


VALUE = "c" * 32
CERT = base64.b64encode(b"x" * 360)


def question(n):
    name = "check-" + VALUE + ".test"
    label = (name.split(".")[0].upper() if n == 2 else name.split(".")[0]).encode()
    head = b"\x98\x32\x01\0\0\1\0\0\0\0\0\0"
    body = b"\x26" + label + b"\4test\0\0\1\0\1"
    option = b"\0\0)\4\xd0\0\0\0\0\0\0"
    packet = head + body
    if n in (1, 13, 14, 15, 16):
        opt = {13: option[:-1], 14: option + b"x" * 1232, 16: option + b"x"}.get(n, option)
        packet = head[:-1] + bytes([2 if n == 15 else 1]) + body + opt
    elif n == 3:
        packet = packet[:11]
    elif n == 4:
        packet = packet.replace(b"test", b"live")
    elif n == 5:
        packet = packet[:-3] + b"\x1c\0\1"
    elif n == 6:
        packet = packet[:-1] + b"\x03"
    elif n == 9:
        packet = head + b"\xc0\x0c\0\1\0\1"
    elif n == 12:
        packet += b"!"
    elif n in (7, 8, 10, 11, 17):
        offset, value = {7: (5, 2), 8: (2, 128), 10: (7, 1), 11: (9, 1), 17: (2, 8)}[n]
        packet = packet[:offset] + bytes([value]) + packet[offset + 1:]
    result = network.answer(packet, name)
    if result is None:
        return 0
    assert result == (head[:2] + b"\x85\x80\0\1\0\1\0\0\0\0" + body +
                      b"\xc0\x0c\0\1\0\1\0\0\0\2\0\4\xc0\0\2\1")
    return 1


def addresses(n):
    client = n not in (18, 21)
    entry = {"local": "192.0.2.2" if client else "192.0.2.1", "prefixlen": 29}
    if n in (19, 21, 22, 23, 25):
        entry["dynamic"] = True
    if n == 22:
        entry["prefixlen"] = 24
    if n == 23:
        entry["local"] = "192.0.2.3"
    rows = [entry] * {24: 0, 25: 2}.get(n, 1)
    return int(network.assigned(rows, client))


def prepare_replies(cert):
    source = network.program("hv_netvsc", VALUE.encode(), cert)
    names = [name for name, _ in network.link.blocks(source, network.PARTS)] + [b"UNPACK", b"DIGEST"]
    return [b"\r\nHV_" + label + b"_" + TOKEN + b"\r\nblasto@lab:~$ " for label in names]


def copy_case(n, server):
    cert = None if server else CERT
    steps = prepare_replies(cert)
    if n in (1, 2, 3, 4):
        steps.pop({1: 0, 2: -3, 3: -2, 4: -1}[n])
    if n == 5:
        steps[-1] = steps[-2]
    if n == 6:
        steps[-1] = steps[-1].replace(TOKEN, VALUE.encode())
    if n == 7:
        steps[-1] = b"\r\nblasto@lab:~$ " + steps[-1].split(b"blasto@")[0]
    if n == 8:
        steps[1] = steps[1].replace(b"SVCB", b"PAIRB")
    if n in (9, 10):
        steps[2] = b"\r\n" + (b"Kernel panic" if n == 9 else b"HV_FAILURE") + b"\r\n"
    if n == 11:
        steps[-1] = steps[-1].split(b"blasto@")[0]
    if n in (12, 13):
        sink = BytesIO()
        port = network.ServicePort(sink, "installed" if server else "install", None)
        port.enter("SVCA")
        with patch.object(network.time, "sleep") as wait:
            if n == 13:
                sink.write = lambda _: 0
            assert port.write(b"abcd") == 1 and sink.getvalue() == b"a"
            assert [c.args for c in wait.call_args_list] == [(0.010,), (0.020,)]
        return 1
    if n in (14, 15):
        return shell_case(n, cert)
    incoming = Serial(28)
    incoming.inbox = BytesIO(b"".join(steps))
    try:
        network.launch(Console(incoming, TOKEN), "hv_netvsc", VALUE.encode(), cert)
    finally:
        if n:
            assert b"sudo -n timeout" not in incoming.sent and b"timeout 175 " not in incoming.sent
    assert incoming.sent.count(b'<<<"$pair_code"') == 2
    assert (b"sudo -n timeout 570" if server else b"timeout 175") in incoming.sent
    return 1


def shell_case(n, cert):
    # Substitute recorders for both commands. Do not execute the service.
    calls = []
    source = network.program("hv_netvsc", VALUE.encode(), cert)

    class Recorder:
        def check(self, label, text):
            calls.append(b"if " + text + b"; then :; else exit 1; fi")

        def send(self, line):
            calls.append(line)

    network.launch(Recorder(), "hv_netvsc", VALUE.encode(), cert)
    if n == 15:
        other = network.program("hv_netvsc", b"1" * 32, cert)
        alt = [b"if " + data + b"; then :; else exit 1; fi"
               for _, data in network.link.blocks(other, network.PARTS)]
        calls[:-3] = alt
    fake = [b'sudo() { test "$1" = -n || exit 2; shift; "$@"; }',
            b'timeout() { printf "%s\\n" "$*"; cat; }']
    result = subprocess.run(["bash", "--noprofile", "--norc", "-s"], input=b"\n".join(fake + calls) + b"\n",
                            env={"PATH": "/usr/bin:/bin"}, capture_output=True, timeout=5)
    if result.returncode:
        assert not result.stdout
        return 0
    role = b"570" if cert is None else b"175"
    assert result.stdout == role + b" python3 -I -\n" + source
    return 1


def dialogue(n):
    server, client = Serial(28), Serial(28)
    final = "HV_ISOLATED_" + TOKEN.decode()
    a = ["HV_CERT_" + VALUE + " " + CERT.decode(), "HV_SERVED_" + VALUE, final]
    b = ["HV_" + x + "_" + VALUE for x in ("LEASE", "RESOLVED", "UNTRUSTED", "HTTPS")] + [final]
    if n == 27:
        a.pop(0)
    if 28 <= n <= 31:
        b.pop(n - 28)
    if n == 32:
        a.pop(1)
    if n == 33:
        b[0], b[1] = b[1], b[0]
    if n == 34:
        b.pop()
    if n == 35:
        b[1] = b[1].replace(VALUE, "d" * 32)
    if n in (36, 37):
        b.insert(2, "HV_FAILURE" if n == 36 else "Kernel panic")
    if n == 38:
        a.pop()
    for port, steps in ((server, a), (client, b)):
        if final in steps:
            steps.insert(steps.index(final), "blasto@blasto:~$ ")
            if n != (73 if port is server else 74):
                steps.append("blasto@blasto:~$ ")
        if port is server and n in (64, 65, 66, 67, 68, 69, 70):
            if n in (64, 66, 67):
                steps[0] += "\r\r" if n == 67 else "\r"
            if n in (64, 65, 68):
                steps[1] += "\r\r" if n == 68 else "\r"
            if n == 69:
                steps[0] += " suffix\r"
            if n == 70:
                steps[1] = "HV_SERVED_" + "b" * 32 + "\r"
        if port is client and n == 71:
            steps[0] += "\r"
        sep = "\n" if n == 72 else "\r\n"
        prefix = b"".join(prepare_replies(None if port is server else CERT))
        port.inbox = BytesIO(prefix + (sep + sep.join(steps) + sep).encode())
    left, right = Console(server, TOKEN), Console(client, TOKEN)
    with patch.object(network.secrets, "token_hex", return_value=VALUE):
        nonce, cert = network.begin(left, "hv_netvsc")
        network.finish(left, left if n == 39 else right, "hv_netvsc", nonce, cert)
    assert b"sudo -n timeout 570" in server.sent and b"timeout 175" in client.sent
    for port in (server, client):
        subprocess.run(["bash", "-n"], input=port.sent, timeout=5, check=True)
        assert port.sent.index(b"readonly pair_code") < port.sent.index(b"sha256sum") < port.sent.index(b"timeout ")
    privileged = network.program("hv_netvsc", VALUE.encode(), None)
    limited = network.program("hv_netvsc", VALUE.encode(), CERT)
    for source in (privileged, limited):
        compile(source, "guest", "exec")
        assert b"--insecure" not in source and b"/etc/systemd" not in source
    assert b"serve(*" in privileged and b"request(*" in limited
    assert limited.count(b"--cacert") == 1 and client.sent.count(b"sudo") == 1
    assert b"networkctl" not in limited and b"update-ca-certificates" not in limited
    assert b"sudo" not in limited and b"resolvectl" in limited and b"! sudo -n true" in client.sent
    assert b"private_rule(" in privileged and b"networkctl" in privileged
    assert b"EmitRouter=no" in privileged and b"PoolSize=1" in privileged


def boundaries(n):
    wire = Serial(28)
    payload = {42: b"a" * 396, 43: b"a" * 1556, 44: b"'" + CERT[1:], 45: CERT[:-1],
               46: b"a" * 398 + b"=="}.get(n, CERT)
    try:
        network.launch(Console(wire, TOKEN), "virtio_net" if n == 40 else "hv_netvsc",
                       b"x" if n == 41 else TOKEN, payload)
    finally:
        if n < 47:
            assert not wire.sent


def rule_case(n):
    with TemporaryDirectory() as td:
        base = Path(td)
        directory = base / "network"
        target = directory / "01-blasto-private.network"
        card = "enp0s8"
        if n == 52:
            directory.mkdir()
            directory.chmod(0o750)
            (directory / "other.network").write_bytes(b"unchanged")
        if n == 53:
            directory.mkdir()
            target.write_bytes(b"used")
        if n == 54:
            directory.symlink_to(base, target_is_directory=True)
        if n == 55:
            directory.write_bytes(b"file")
        if n == 56:
            card += "\nName=*"
        previous = os.umask(0o077)
        try:
            try:
                network.private_rule(directory, card)
            except (FileExistsError, ValueError):
                if n == 53:
                    assert target.read_bytes() == b"used"
                elif n == 54:
                    assert not (base / target.name).exists()
                elif n == 55:
                    assert directory.read_bytes() == b"file"
                elif n == 56:
                    assert not directory.exists()
                else:
                    raise
                return 0
        finally:
            restricted = os.umask(previous)
            assert restricted == 0o077
        assert target.stat().st_mode & 0o777 == 0o644
        assert directory.stat().st_mode & 0o777 == (0o750 if n == 52 else 0o755)
        if n == 52:
            assert (directory / "other.network").read_bytes() == b"unchanged"
        return int(target.read_text() == (
            "[Match]\nName=enp0s8\n[Network]\nAddress=192.0.2.1/29\n"
            "DHCPServer=yes\n[DHCPServer]\nPoolOffset=2\nPoolSize=1\nEmitRouter=no\n"
            "EmitDNS=yes\nDNS=192.0.2.1\nEmitNTP=no\n"))


def order(n):
    first, second = ("blasto-core-" + digit * 32 for digit in "12")
    if n == 61:
        second = first
    steps = []
    data = "install\nserver\nclient\n" if n != 62 else "install\nclient\n"
    reply = StringIO()
    events = StringIO(data)
    user = b"f" * 48

    def open_port(name):
        steps.append(name)
        return BytesIO()

    def installed(session, phase, password, checkpoint):
        assert (phase, password, checkpoint) == ("install", user, None)
        assert steps == [first] and not reply.getvalue()
        steps.append("setup")

    def owner(session, password):
        assert password == user and reply.getvalue() == "verified install\n"
        if n == 49:
            raise ValueError("No verified owner")
        steps.append("owner")

    def services(session, driver):
        assert driver == "hv_netvsc" and steps[-1] == "owner"
        steps.append("services")
        return VALUE, CERT

    def client(session):
        assert reply.getvalue().splitlines() == ["verified install", "verified server"]
        steps.append("live")

    with patch.object(network, "connect", open_port), \
            patch.object(network.secrets, "token_hex", side_effect=lambda size: "f" * (size * 2)), \
            patch.object(network.setup, "trial", installed), patch.object(network, "login", owner), \
            patch.object(network, "begin", services), patch.object(network, "check_client", client), \
            patch.object(network, "finish") as done:
        try:
            network.drive(first, second, events, reply)
        finally:
            if n in (49, 61, 62):
                assert "services" not in steps
                done.assert_not_called()
            assert user.decode() not in reply.getvalue()
        assert steps == [first, "setup", first, "owner", "services", second, "live"]
        assert done.call_count == 1 and done.call_args.args[2:] == ("hv_netvsc", VALUE, CERT)
        assert done.call_args.args[0] is not done.call_args.args[1]
        assert reply.getvalue() == "verified install\nverified server\nverified client\n"


def check_services(n):
    if n == 57:
        host.workflow()
        assert live.selection(dict(ENV, BLASTO_WINDOWS_CHECK="core-services"))["trial"] == "core-services"
    if n == 58:
        host.lifecycle(66)
    if n in (59, 60):
        rows = [b"Verified the server disk at SCSI 0:0 and the installer DVD at SCSI 0:1.",
                b"Installed Core offline on a new service disk.",
                b"Started the temporary server on a private Hyper-V switch.",
                b"Checked DHCP, system DNS, certificate refusal and HTTPS on the live client.",
                b"Verified shutdown of both Core guests and the service disk.",
                b"Removed the private service guests and their temporary switch.",
                b"Verified the unchanged Core ISO."]
        if n == 60:
            rows.pop(5)
        output = StringIO()
        with redirect_stdout(output):
            live.replies([*rows, b"private console"], "core-services")
        assert output.getvalue().encode().splitlines() == rows
    if n == 63:
        calls = []

        class Client:
            def ready(self):
                calls.append("ready")

            def check(self, label, command):
                calls.append(label.decode())
                if label == b"LIMITED":
                    assert b"! sudo -n true" in command and b"blasto-live/action" in command

        network.check_client(Client())
        assert calls == ["ready", "PLATFORM", "OPTICAL", "DISKLESS", "KIND", "INSTALLER", "REPORT", "CORE",
                         "AUDIT", "LIVE", "LIMITED"]


def replies(scenario):
    try:
        if scenario >= 11:
            return copy_case((scenario - 11) % 16, scenario < 27)
        dialogue(64 + scenario)
    except ValueError:
        return 0
    return 1


STEPS = ("create", "dvd", "volume", "attach", "layout", "worker", "start",
         "install", "detach", "switch", "server", "client", "shutdown", "cleanup")


def service_progress(n):
    """Exercise the host wrapper with deliberately unrelated output from the worker."""
    signal = b"BLASTO_SERVICE "
    marker = signal + b"start"
    private = b"unrelated guest data"
    directory = Path("blasto-local-test_456")
    status = 1
    rows = []
    if n < 14:
        step = STEPS[n]
        trace = signal + step.encode() + b"\r\n"
    elif n < 26:
        trace = (marker + b"\n" + private + b"\n",
                 marker + b"\r\n" + signal + b"cleanup\n",
                 marker + b"\n", b"", signal + b"other\n", signal + b"START\n",
                 marker + b" extra\n", b"x" + marker + b"\n", marker + b"\r", marker,
                 signal + b"x" * 65537 + b"\n", marker + b"\r\r\n")[n - 14]
        step = {14: "start", 15: "cleanup", 16: "start"}.get(n)
    else:
        step = "shutdown" if n == 31 else None
        trace = signal + b"shutdown\n"
        status = int(n == 31)
        rows = list(live.SERVICE_RESULTS)
        assert len(rows) == 7 and rows[0] == b"Verified the server disk at SCSI 0:0 and the installer DVD at SCSI 0:1."
        if n == 27:
            rows.pop(0)
        elif n == 28:
            rows.insert(0, rows[0])
        elif n == 29:
            rows[0], rows[1] = rows[1], rows[0]
        elif n == 30:
            rows[0] = rows[0].replace(b"0:1", b"0:0")
    result = subprocess.CompletedProcess([], status, b"\n".join([private, *rows]), trace)
    out = StringIO()
    with patch.object(live.subprocess, "run", return_value=result) as run, redirect_stdout(out):
        try:
            live.power(directory, "core-services")
            success = True
        except ValueError:
            success = False
    run.assert_called_once()
    lines = out.getvalue().splitlines()
    if status:
        hint = lines.pop(0)
        assert not success
        assert hint == ("Last service step " + step if step else "No service step received")
    assert all(line.encode() in live.SERVICE_RESULTS for line in lines)
    assert all(private.decode() not in line for line in lines)
    if n < 26:
        return int(hint != "No service step received")
    return int(success)


def measure(scenario):
    try:
        if scenario < 18:
            return question(scenario)
        if scenario < 26:
            return addresses(scenario)
        if scenario < 40 or scenario == 50:
            dialogue(scenario)
        elif scenario < 47:
            boundaries(scenario)
        elif scenario == 47:
            with redirect_stdout(StringIO()):
                live.replies(live.LINK_RESULTS, "core-services")
        elif scenario in (48, 49, 61, 62):
            order(scenario)
        elif 51 <= scenario <= 56:
            return rule_case(scenario)
        else:
            check_services(scenario)
    except ValueError:
        return 0
    return 1
