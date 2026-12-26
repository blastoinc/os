# Blasto OS goals

Build a familiar Debian 13 (Trixie) desktop that runs on modest computers. A person trying the system should be able to find out whether their laptop works before changing its disk.

## What success means

| Goal | Evidence needed |
| --- | --- |
| Keep Linux workflows familiar | An ordinary user can sign in, manage files, connect to Wi-Fi, browse the web and install applications from signed Debian repositories through APT. |
| Stay small | Core uses at most 256 MiB idle and 3 GiB installed. Desktop uses at most 768 MiB idle and 6 GiB installed. Publish the [measurement method](PLAN.md) and results for each image. |
| Run on Intel, AMD and ARM | Build separate amd64 and arm64 images. Demonstrate disk boot, package persistence and offline diagnostics on both. Report [emulated CPU models](RESULTS.md#four-emulated-cpu-models) and physical hardware separately. |
| Use Blasto for OS features | Compile the same Blasto source into native programs for both targets. Test the same inputs and outputs without a compiler on the installed OS. Start with hardware advice and installation choices. |
| Explain failures clearly | Identify the observation, explain what is uncertain and give one safe next step. Never infer internet access from a loaded driver. |
| Protect data and privacy | Support offline use, local accounts and diagnostics without telemetry. Require a clear choice before modifying disks. Never include personal identifiers in shared test logs. |
| Recover from a bad update | Demonstrate a previous kernel boot and a [Btrfs rollback](RECOVERY.md) after a failed update. Verify that home files survive. Keep security updates and package signature checks enabled. |

These are targets. See the [progress checklist](PLAN.md#progress) for what has actually passed.

## Priorities when goals conflict

1. Protect the user's files, maintain security updates and preserve a recovery path.
2. Keep hardware working, especially storage, networking and input devices.
3. Reduce idle work and package size. Prefer removable apps over removing firmware or accessibility support.

## Scope of the first release

Use the Debian kernel, Debian packages, APT and LXQt. Follow Trixie security and point updates. Write new system decisions in [Blasto](https://github.com/blastoinc/blasto). Keep integration with existing OS tools small and auditable. A new kernel, a new package format, 32-bit support and universal ARM board support are outside the first release.

Track unresolved choices in [QUESTIONS.md](QUESTIONS.md).

## Required hardware and VM hosts

A QEMU pass is an early check. Require direct tests of the following combinations before claiming support on Mac and Windows.

| Host or hardware | Blasto OS guest or image | Required environment | Debian verification |
| --- | --- | --- | --- |
| Intel or AMD PC | amd64 | 64-bit UEFI | Pending |
| ARM64 computer | arm64 | UEFI, qualified per model | Pending |
| Apple silicon Mac | arm64 | Parallels Desktop and VMware Fusion | Pending |
| Intel Mac | amd64 | Compatible Parallels Desktop and VMware Fusion versions | Pending |
| Windows x86-64 PC | amd64 | VMware Workstation and Hyper-V Generation 2 | Pending |
| Linux build host | amd64 and arm64 | QEMU with OVMF and AAVMF | [Core and LXQt booted](RESULTS.md) |

For [Windows dual boot](WINDOWS.md), preserve Windows files, EFI, Microsoft Reserved and recovery partitions. Require an independently bootable Windows path after a Blasto setup failure. Qualify each Windows and firmware combination separately.

Track Windows on ARM separately. Offer UEFI boot media that can be attached to a new VM. On each product record the exact product version, guest architecture, controller, firmware settings and whether setup, first boot, reboot, keyboard, pointer, graphics, networking, shutdown and recovery work. Keep architecture-specific guest tools optional. Do not assume x86-64 guests run natively on Apple silicon.

## Installation and development

- Offer CLI and graphical installation with the same Blasto preflight checks, named target, summary, cancel path and explicit final choice. A VM preview must leave host devices alone.
- Let users try the system from read-only media before installing. Keep accounts local and offer encrypted storage.
- Offer Docker Engine, Compose and Buildx as optional developer packages. Verify a local container runs without a registry connection. Do not grant the preview user access to the privileged Docker socket.
- Distinguish running Blasto OS as a guest from [hosting other VMs](VM-HOST.md). Evaluate QEMU, KVM, libvirt and a graphical manager separately, including the case where hardware virtualization is unavailable.
