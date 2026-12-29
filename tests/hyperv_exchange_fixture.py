"""Check the manual workflow, transfer states and an offline OpenSSL round trip."""
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import tempfile

from arm_dispatch_fixture import enabled, require
import hyperv_exchange as ex


def settings():
    import yaml
    path = Path(__file__).resolve().parents[1] / ".github/workflows/hyperv.yml"
    with path.open() as stream:
        return yaml.load(stream, Loader=yaml.BaseLoader)


def workflow():
    doc = settings()
    require(doc["permissions"] == {"contents": "read", "actions": "read"} and
            set(doc["on"]) == {"workflow_dispatch"}, "Manual read-only workflow")
    trial = doc["on"]["workflow_dispatch"]["inputs"]["trial"]
    require(trial["type"] == "choice" and trial["options"] == ["sample", "core-live"] and
            trial["default"] == "sample" and trial["required"] == "true", "Synthetic sample by default")
    require(set(doc["jobs"]) == {"recipient", "sender"}, "Unexpected job")
    for name, job in doc["jobs"].items():
        windows = name == "recipient"
        runner = "windows-2022" if windows else "ubuntu-24.04"
        require(job["runs-on"] == runner and not {"permissions", "needs", "secrets"} & job.keys(),
                "Independent hosted jobs")
        require(job["env"] == {"BLASTO_TRIAL": "$" + "{{ inputs.trial }}"}, "Environment")
        ok = {"github.event_name": "workflow_dispatch", "github.ref": "refs/heads/main",
              "github.repository": ex.REPO, "inputs.trial": "sample"}
        require(enabled(job, ok) and not any(enabled(job, {**ok, k: "other"}) for k in ok), "Selection")
        other = dict(ok, **{"inputs.trial": "core-live"})
        require(enabled(job, other) and not any(enabled(job, {**other, k: "other"}) for k in ok),
                "Explicit Core selection")
        steps = job["steps"]
        upload = steps[2 if windows else 5]
        download = steps[4 if windows else 2]
        tree = ("/tests/hyperv_exchange.py\n/tests/hyperv_console.py\n/tests/windows/hyperv-live.ps1\n"
                if windows else "/*\n!/docs/screenshots/*\n/docs/screenshots/README.md\n")
        require(len(steps) == (8 if windows else 6) and
                steps[0]["uses"] == "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1" and
                steps[0]["with"] == {"persist-credentials": "false", "sparse-checkout-cone-mode": "false",
                                     "sparse-checkout": tree}, "Checkout")
        require(upload["uses"] == "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9" and
                download["uses"] == "actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333",
                "Pinned transfer actions")
        suffix = "-$" + "{{ github.run_id }}-$" + "{{ github.run_attempt }}"
        folder = "$" + "{{ runner.temp }}/hv-exchange/"
        give, take = ("recipient", "sealed") if windows else ("sealed", "recipient")
        share = ["recipient.pem"] if windows else ["packet.cms", "checks.json"]
        require(upload["with"] == {"name": "hv-" + give + suffix, "compression-level": "0",
                                   "path": "".join(folder + give + "/" + file + "\n" for file in share),
                                   "retention-days": "1", "if-no-files-found": "error"}, "Exact file allowlist")
        require(download["with"] == {"name": "hv-" + take + suffix, "path": folder + take,
                                     "digest-mismatch": "error"}, "Check digest in this run")
        trial_step = steps[6 if windows else 3]
        require(not enabled(trial_step, ok) and enabled(trial_step, other) and
                not enabled(trial_step, {**other, "inputs.trial": "unknown"}) and
                not {"env", "working-directory", "uses"} & trial_step.keys(), "Opt-in test step")
        if windows:
            require(trial_step["shell"] == "pwsh" and trial_step["run"] == "tests/windows/hyperv-live.ps1",
                    "Run the fixed live test")
        else:
            commands = trial_step["run"].splitlines()
            require(trial_step["shell"] == "bash" and commands[0] == "set -euo pipefail" and
                    "test ! -e out" in commands and commands[-1] == "scripts/build-iso amd64 core" and
                    not any("--windows" in line or "BLASTO_PRODUCT" in line for line in commands),
                    "Only the standard Linux ISO")
        commands = [s for s in steps if "run" in s and s is not trial_step]
        for step in steps:
            require("continue-on-error" not in step, "Never ignore failure")
        script = ("python" if windows else "python3") + " -IB tests/hyperv_exchange.py "
        require([s["run"] for s in commands] ==
                [script + part for part in ex.STEPS["Windows" if windows else "Linux"]], "Run order")
        for step in commands:
            credentials = {"GH_TOKEN": "$" + "{{ github.token }}"} if step["run"] == script + "wait" else {}
            require(step.get("env", {}) == credentials, "Token only for polling")
            require(step.get("if") == ("always()" if step["run"] == script + "forget" else None),
                    "Cleanup after failures")


def environment(case):
    data = {"GITHUB_REPOSITORY": "blastoinc/os", "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF_TYPE": "branch", "GITHUB_REF": "refs/heads/main",
            "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_ARCH": "X64",
            "BLASTO_TRIAL": "sample", "RUNNER_OS": "Windows", "GITHUB_RUN_ID": "101",
            "GITHUB_RUN_ATTEMPT": "3", "GITHUB_SHA": "4" * 40}
    fields = (None, ("RUNNER_OS", "Linux"), ("GITHUB_REPOSITORY", "fork/os"),
              ("GITHUB_EVENT_NAME", "push"), ("GITHUB_EVENT_NAME", "pull_request"),
              ("GITHUB_REF_TYPE", "tag"), ("GITHUB_REF", "refs/heads/trial"), ("GITHUB_ACTIONS", "false"),
              ("RUNNER_ENVIRONMENT", "self-hosted"), ("RUNNER_ARCH", "ARM64"), ("BLASTO_TRIAL", "unknown"),
              ("GITHUB_RUN_ID", "0"), ("GITHUB_RUN_ID", "1/2"), ("GITHUB_RUN_ATTEMPT", "-1"),
              ("GITHUB_RUN_ATTEMPT", "1" * 20), ("GITHUB_SHA", "g" * 40), ("GITHUB_SHA", "0" * 39),
              ("RUNNER_OS", "Linux"), None, None)
    if fields[case]:
        k, v = fields[case]
        data[k] = v
    return ex.context(data, "Linux" if case == 1 else "Windows",
                      {1: "seal", 18: "seal", 19: "other"}.get(case, "key"))


def listing(case):
    name = "hv-recipient-101-3"
    item = {"name": name, "expired": False, "size_in_bytes": 4096}
    variations = ([item], [], [dict(item, name=name + "2")], [item, item], [dict(item, expired=True)],
                  [dict(item, size_in_bytes=0)], [dict(item, size_in_bytes=2097152)],
                  [dict(item, size_in_bytes=2097151)])
    return ex.artifact({"artifacts": variations[case]}, name)


@lru_cache(maxsize=1)
def transfer():
    # Keep one synthetic packet in this test process. Never contact Actions.
    ctx = environment(0)
    with tempfile.TemporaryDirectory() as stage:
        recipient = Path(stage).resolve()
        sender = recipient / "linux"
        sender.mkdir()
        ex.make_key(recipient, ctx)
        shutil.copytree(recipient / "recipient", sender / "recipient")
        ex.seal(sender, ctx)
        shutil.copytree(sender / "sealed", recipient / "sealed")
        require(set(p.name for p in (recipient / "sealed").iterdir()) == {"packet.cms", "checks.json"},
                "Sealed output")
        return {name: (recipient / name).read_bytes() for name in (
            "recipient/recipient.pem", "private.pem", "sealed/packet.cms", "sealed/checks.json")}


def sample(case):
    ctx = environment(0)
    with tempfile.TemporaryDirectory() as stage:
        root = Path(stage).resolve()
        (root / "recipient").mkdir()
        (root / "sealed").mkdir()
        for path, data in transfer().items():
            (root / path).write_bytes(data)
        note = root / "sealed/checks.json"
        body = json.loads(note.read_bytes())
        payload = root / "sealed/packet.cms"
        cert = root / "recipient/recipient.pem"
        if case == 1:
            ctx["run"] = "102"
        elif case == 2:
            ctx["attempt"] = "2"
        elif case == 3:
            ctx["commit"] = "c" * 40
        elif case in (4, 5, 6):
            name = ("recipient", "sha256", "extra")[case - 4]
            note.write_text(json.dumps(dict(body, **{name: "a" * 64})))
        elif case == 7:
            note.write_bytes(b"{}" + b" " * 1023)
        elif case == 8:
            note.write_bytes(b"{")
        elif case == 9:
            payload.write_bytes(payload.read_bytes()[:len(ex.SAMPLE)])
        elif case == 10:
            payload.write_bytes(payload.read_bytes()[:-1])
        elif case == 11:
            cert.write_bytes(cert.read_bytes() * 2)
        elif case == 12:
            (root / "sealed/extra").touch()
        elif case == 13:
            cert.unlink()
        elif case == 14:
            cert.write_bytes(cert.read_bytes().replace(b"\n", b"\r\n"))
        elif case == 15:
            os.link(payload, root / "other")
        elif case == 16:
            copy = root / "other"
            payload.rename(copy)
            payload.symlink_to(copy)
        elif case == 17:
            (root / "received.bin").touch()
        elif case == 18:
            ex.forget(root)
        elif case == 19:
            old = root / "prior"
            old.write_bytes(b"prior")
            (root / "received.bin").symlink_to(old)
        try:
            ex.receive(root, ctx)
        finally:
            ex.forget(root)
            ex.forget(root)
            if (root / "private.pem").exists():
                raise RuntimeError("Leftover key")
        require(not (root / "received.bin").exists(), "Leftover plaintext")


def measure(scenario):
    # Ensure functional checks cannot turn a missing dependency into a rejection.
    if scenario >= 29:
        transfer()
    try:
        if scenario == 0:
            workflow()
        elif scenario < 21:
            environment(scenario - 1)
        elif scenario < 29:
            return int(listing(scenario - 21))
        else:
            sample(scenario - 29)
    except ValueError:
        return 0
    return 1
