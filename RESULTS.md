# Verification record

## Core console

Ubuntu 24.04.5 minimal cloud image, build 20261211, Linux 6.8.0-155-generic. QEMU 10.0.13 with TCG, 2 vCPUs, 1 GiB RAM and UEFI on both targets. No KVM. All measurements here concern test VMs.

| Check | amd64 (q35 and OVMF) | arm64 (virt and AAVMF) |
| --- | --- | --- |
| Boot from a QCOW2 disk through GRUB | Passed | Passed |
| Dynamic IPv4 address and local gateway name lookup | Passed | Passed |
| APT installs GNU hello from the attached signed Noble mirror | Passed | Passed |
| Reboot with no NIC and no setup drive, run hello and Blasto diagnostics as a non-root user | Passed | Passed |
| Five cold starts and 120 seconds idle per sample | [Recorded](evidence/amd64/measurements.json) | In progress |
| One-time previous kernel boot followed by updated default | Passed | In progress |

The measured Core disk includes blasto-hw 0.1.0-2. Later builds add tools. See the [installed package list](evidence/amd64/packages.tsv) and [local disk digests](evidence/amd64/SHA256SUMS). These digests identify the specific run. Provisioning generates fresh machine state.

| Guest | Idle memory in MiB, median (range) | Disk used in MiB, median | Swap used | CPU busy, median |
| --- | ---: | ---: | ---: | ---: |
| amd64 | 229.8 (221.1–234.3) | 442.6 | 0 | 0.40% |

Memory is MemTotal minus MemAvailable. Disk use counts root, boot and EFI filesystems. CPU is the guest's last ten seconds of idle sampling. The host was running other builds concurrently, so the raw boot times are diagnostic only. No stock Ubuntu comparison or physical benchmark has been completed.

## Recovery

On the amd64 test disk, APT installed 6.8.0-163-generic alongside the original 6.8.0-155-generic. GRUB selected 155 for one boot and returned to 163 on the next. Both versions were verified from the running guest with `uname -r` and passed the offline console checks. This demonstrates a one-time kernel selection. A full update rollback remains untested.

## What still needs a real device

No test on a physical laptop, an ARM board, Parallels, VMware, or Hyper-V is implied by these results. Wireless scanning and missing firmware use synthetic inputs. External DNS, battery life, suspend, Secure Boot, encryption and user data migration remain open.
