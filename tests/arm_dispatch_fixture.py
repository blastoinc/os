"""Read the manual CI workflow and measure job and step selection without running commands."""
import ast
from functools import lru_cache
from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"
EVENTS = ("workflow_dispatch", "push", "pull_request")
REFS = (("branch", "refs/heads/main"), ("branch", "refs/heads/review/check"),
        ("tag", "refs/tags/preview"), ("", "refs/pull/42/merge"))
CPUS = ("amd64", "arm64")
MODES = ("simulate", "upgrade", "apps", "tcg", "kvm", "pressure-kvm", "desktop-kvm", "nested-kvm", "kvm-hosts", "pages-kvm")
IMAGES = ("ubuntu-22.04-arm", "ubuntu-24.04-arm", "ubuntu-26.04-arm")


def require(ok, message):
    if not ok:
        raise ValueError(message)


@lru_cache(maxsize=32)
def condition(source):
    # CI uses only string comparisons, !(), && and ||. Never execute workflow text.
    source = source.replace("&&", " and ").replace("||", " or ").replace("!(", "not (")
    return ast.parse("(" + source + ")", mode="eval").body


def enabled(step, context):
    def read(node):
        if isinstance(node, ast.Attribute):
            return context[ast.unparse(node)].casefold()
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value.casefold()
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not read(node.operand)
        if isinstance(node, ast.BoolOp):
            values = [read(item) for item in node.values]
            require(all(type(v) is bool for v in values), "Unsupported CI boolean")
            return (all if isinstance(node.op, ast.And) else any)(values)
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = read(node.left), read(node.comparators[0])
            if isinstance(node.ops[0], ast.Eq):
                return left == right
            if isinstance(node.ops[0], ast.NotEq):
                return left != right
        raise ValueError("Unsupported condition in the manual workflow")

    if "if" not in step:
        return True
    result = read(condition(step["if"]))
    require(type(result) is bool, "Expected a CI decision")
    return result


@lru_cache(maxsize=1)
def workflow():
    # The host running scripts/check needs PyYAML. No guest or native tool imports it.
    import yaml
    with WORKFLOW.open() as source:
        return yaml.load(source, Loader=yaml.BaseLoader)


def device_job(doc, hosts, native_checkout, preflight, context):
    """Require the same preflight on three fixed runners, without installing anything."""
    require(doc["permissions"] == {"contents": "read"} and "permissions" not in hosts,
            "Expected read-only repository access")
    require(hosts["strategy"] == {"fail-fast": "false", "matrix": {"image": list(IMAGES)}} and
            hosts["runs-on"] == "${{ matrix.image }}" and "needs" not in hosts,
            "Expected independent checks of the three ARM64 Linux images")
    checkout, test = hosts["steps"]
    require(enabled(checkout, context) and enabled(test, context) and
            checkout["uses"] == native_checkout["uses"] and checkout["with"] == {
                "persist-credentials": "false", "sparse-checkout": "/tests/live_kvm.py",
                "sparse-checkout-cone-mode": "false"}, "Unexpected preflight checkout")
    require(test["env"] == preflight["env"] == {"BLASTO_KVM_RUNNER": "${{ runner.environment }}"} and
            test["run"].splitlines() == ["uname -mr", preflight["run"].strip()] and
            preflight["run"].strip() == "python3 -IS tests/live_kvm.py --hosted arm64 preflight",
            "The manual device test must use the guest job's preflight")


def route(doc, event, ref, cpu, mode):
    trigger = doc["on"]
    require(set(trigger) == {"workflow_dispatch"}, "Expected a manual workflow")
    if EVENTS[event] not in trigger:
        return 0
    inputs = trigger["workflow_dispatch"]["inputs"]
    require(tuple(inputs["guest_cpu"]["options"]) == CPUS and
            tuple(inputs["package_check"]["options"]) == MODES and
            inputs["package_check"]["default"] == "simulate", "Unexpected workflow choices")
    kind, name = REFS[ref]
    context = {"github.event_name": EVENTS[event], "github.ref_type": kind, "github.ref": name,
               "inputs.guest_cpu": CPUS[cpu], "inputs.package_check": MODES[mode]}
    check = doc["jobs"]["check"]
    native = doc["jobs"]["native-arm64"]
    hosts = doc["jobs"]["arm64-kvm-hosts"]
    windows = doc["jobs"]["windows-setup"]
    require(native["needs"] == "check" and
            native["runs-on"] == "ubuntu-24.04-arm", "Unexpected native runner")
    guard, *steps, guest = check["steps"]
    require(guard["run"].strip().endswith("exit 1") and "tests/connected-core " in guest["run"],
            "Missing guest guard")
    reference, = (s for s in steps if s.get("id") == "reference")
    require("tests/arm_host.py digest" in reference["run"], "Missing ARM64 build digest")
    selected = enabled(native, context)
    require(enabled(reference, context) == selected, "Digest and native job disagree")
    host_guest = enabled(guest, context)

    checkout, compiler, verify, *guest_steps = native["steps"]
    require("actions/checkout@" in checkout["uses"] and "cargo " in compiler["run"] and
            'tests/arm_host.py verify "$REFERENCE"' in verify["run"], "Unexpected native job setup")
    require("qemu-utils" in compiler["run"].split() and
            "python3 tests/exports.py" in verify["run"].splitlines(), "Missing native disk conversion test")
    require(all(enabled(s, context) for s in (checkout, compiler, verify)), "Skipped native setup")
    # Check every guest condition even when an outer job would hide it.
    actions = ("arm64 preflight", "qemu-system-arm", "scripts/iso arm64", "arm64 desktop",
               "arm64 nested", "arm64 pressure", "arm64 pages", "arm64 install")
    require(len(guest_steps) == len(actions) and
            all(cmd in step["run"] for cmd, step in zip(actions, guest_steps)),
            "Review the ARM64 guest steps")
    flags = tuple(enabled(s, context) for s in guest_steps)
    if ref != 0:
        require(not host_guest and not any(flags), "A guest step is enabled outside main")
    probe = enabled(hosts, context)
    if MODES[mode] == "kvm-hosts":
        require(not selected and not host_guest and not enabled(windows, context),
                "The device check must not request a build or a guest")
        require(enabled(check, context) == enabled(guard, context) == (not probe),
                "Expected either a refusal or device checks alone")
        if not probe:
            return 1
        device_job(doc, hosts, checkout, guest_steps[0], context)
        return 9
    require(not probe and enabled(check, context) and enabled(windows, context),
            "The device check changed the ordinary test jobs")
    if enabled(guard, context):
        require(not selected, "Refused test still requests a native job")
        return 1
    if not selected:
        return 3 if host_guest else 0
    require(not host_guest, "Guest work selected in both jobs")
    if not any(flags):
        return 2
    preflight, dependencies, boot, desktop, nested, pressure, pages, core = flags
    require(dependencies and boot, "Missing ARM64 guest build or boot")
    if not preflight:
        require(not any((desktop, nested, pressure, core, pages)), "KVM selected without preflight")
        return 4
    choices = (core, pressure, desktop, nested, pages)
    require(sum(choices) == 1, "Expected one KVM test")
    return 10 if pages else 5 + choices.index(True)


def windows_arm(event, ref, cpu, mode):
    doc = workflow()
    require(set(doc["on"]) == {"workflow_dispatch"}, "Expected a manual workflow")
    if EVENTS[event] not in doc["on"]:
        return 0
    kind, name = REFS[ref]
    context = {"github.event_name": EVENTS[event], "github.ref_type": kind, "github.ref": name,
               "inputs.guest_cpu": CPUS[cpu], "inputs.package_check": MODES[mode]}
    job = doc["jobs"]["windows-arm-setup"]
    server = doc["jobs"]["windows-setup"]
    require(job["runs-on"] == "windows-11-arm" and server["runs-on"] == "windows-2022" and
            "needs" not in job and doc["permissions"] == {"contents": "read"} and "permissions" not in job,
            "Unexpected Windows runners or permissions")
    checkout, test = job["steps"]
    require(checkout["uses"] == server["steps"][0]["uses"] and checkout["with"] == {
        "persist-credentials": "false", "sparse-checkout-cone-mode": "false",
        "sparse-checkout": "/windows/\n/tests/windows/\n/installer/windows_disk.py\n"
                           "/recovery/checkpoints.py\n/branding/blasto-mark-solid-512.png\n"},
        "Unexpected ARM64 setup test files")
    require(test["shell"] == "powershell" and test["run"] == "tests/windows/test.ps1 -ExpectedCpu arm64" and
            enabled(checkout, context) and enabled(test, context), "Unexpected Windows test command")
    selected = enabled(job, context)
    if selected:
        require(enabled(server, context), "Keep the x86-64 comparison job")
    return int(selected)


def measure_pages(event, ref, cpu):
    doc = workflow()
    job = doc["jobs"]["check"]["steps"][-1]
    require(job["env"] == {
        "GUEST_CPU": "${{ inputs.guest_cpu }}", "PACKAGE_CHECK": "${{ inputs.package_check || 'simulate' }}",
        "BLASTO_KVM_RUNNER": "${{ runner.environment }}"},
        "Pass the CPU, selected test and runner environment")
    require(job["run"].strip().endswith('tests/connected-core "$GUEST_CPU" "$PACKAGE_CHECK"'),
            "Use the standard guest test")
    pages = doc["jobs"]["native-arm64"]["steps"][-2]
    digest = "(cd out/arm64 && sha256sum --strict -c blasto-core-arm64.iso.sha256)"
    require(pages["env"] == {"BLASTO_KVM_RUNNER": "${{ runner.environment }}"} and
            pages["run"].splitlines() == [
                digest, "python3 -IS tests/live_kvm.py --hosted arm64 pages", digest],
            "Run the page size trial between the ARM64 image checks")
    return route(doc, event, ref, cpu, MODES.index("pages-kvm"))


def measure_hosts(event, ref, cpu):
    return route(workflow(), event, ref, cpu, MODES.index("kvm-hosts"))


def measure(event, ref, cpu, mode):
    return route(workflow(), event, ref, cpu, mode)
