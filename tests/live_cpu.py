"""Fixed QEMU TCG CPU profiles for two-vCPU live optical boots."""
import sys

# Match the model actually seen in each /proc/cpuinfo stanza. Never collect serials.
MODELS = {
    "amd64": {
        "Nehalem-v1": ("GenuineIntel", "6", "26"),
        "EPYC-v1": ("AuthenticAMD", "23", "1"),
    },
    "arm64": {
        "cortex-a53": ("0x41", "0xd03"),
        "neoverse-n1": ("0x41", "0xd0c"),
    },
}

FIELDS = {"amd64": ("vendor_id", "cpu family", "model"), "arm64": ("CPU implementer", "CPU part")}

PROBE = b"""set -e
test "$(ls /sys/class/net)" = lo
test ! -e /dev/vda
awk -F: '
    # The serial shell can leave a partial prompt before the first line.
    BEGIN {print ""}
    {gsub(/^[ \\t]+|[ \\t]+$/, "", $1); gsub(/^[ \\t]+|[ \\t]+$/, "", $2)}
    $1 ~ /^(processor|vendor_id|cpu family|model|CPU implementer|CPU part)$/ {
        printf "BLASTO_CPU %s=%s\\n", $1, $2
    }
' /proc/cpuinfo
"""


def select(arch, model):
    if model not in MODELS.get(arch, {}):
        raise ValueError("Unsupported CPU model for this guest")
    return model


def verify(arch, model, serial):
    select(arch, model)
    required = MODELS[arch][model]
    observed = [line.rstrip(b"\r") for line in serial.split(b"\n") if line.startswith(b"BLASTO_CPU")]
    expected = []
    for index in (0, 1):
        expected.append(f"BLASTO_CPU processor={index}".encode())
        for field, value in zip(FIELDS[arch], required, strict=True):
            expected.append(f"BLASTO_CPU {field}={value}".encode())
    if observed != expected:
        raise ValueError("Expected two guest processors matching the selected model")


if __name__ == "__main__":
    try:
        print(select(*sys.argv[1:]))
    except (ValueError, TypeError) as exc:
        sys.exit(str(exc))
