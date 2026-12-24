# Blasto OS goals

Make a familiar Linux desktop usable on modest computers. A person trying the system should be able to find out whether their laptop works before changing its disk.

## What success means

| Goal | Evidence needed |
| --- | --- |
| Keep Ubuntu workflows familiar | An ordinary user can sign in, manage files, connect to Wi-Fi, browse the web and use Ubuntu LTS repositories through APT. |
| Stay small | Core uses at most 256 MiB idle and 3 GiB installed. Desktop uses at most 768 MiB idle and 6 GiB installed. Publish the [measurement method](PLAN.md) and results for each image. |
| Run on Intel, AMD and ARM | Build separate amd64 and arm64 images. Demonstrate disk boot, package persistence and offline diagnostics on both. Report physical hardware separately. |
| Use Blasto for OS features | Compile the same Blasto source into native programs for both targets. Test the same inputs and outputs without a compiler on the installed OS. Start with hardware advice and installation choices. |
| Explain failures clearly | Identify the observation, explain what is uncertain and give one safe next step. Never infer internet access from a loaded driver. |
| Protect data and privacy | Support offline use, local accounts and diagnostics without telemetry. Require a clear choice before modifying disks. Never include personal identifiers in shared test logs. |
| Recover from a bad update | Demonstrate booting a previous kernel and repairing an interrupted update on a disposable disk. Keep security updates and package signature checks enabled. |

These are targets. See the [progress checklist](PLAN.md#progress) for what has actually passed.

## Priorities when goals conflict

1. Protect the user's files, maintain security updates and preserve a recovery path.
2. Keep hardware working, especially storage, networking and input devices.
3. Reduce idle work and package size. Prefer removable apps over removing firmware or accessibility support.

## Scope of the first release

Reuse Linux, Ubuntu packages and a lightweight desktop. Write new system decisions in [Blasto](https://github.com/blastoinc/blasto). Keep integration with existing OS tools small and auditable. A new kernel, a new package format, 32-bit support and universal ARM board support are outside the first release.

Track unresolved choices in [QUESTIONS.md](QUESTIONS.md).
