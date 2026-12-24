# Blasto OS

A proposed lightweight Linux distribution for 64-bit Intel and AMD PCs and selected ARM64 computers. The goal is to boot from USB, see what works on your machine, and install a small desktop with familiar Ubuntu tools.

**Development preview.** [Build and boot Core](BUILD.md) on amd64 or arm64 with QEMU. The current preview is a serial console for disposable VMs with local automatic login. No physical device has been qualified. All budgets below are design targets.

[Goals](GOALS.md) · [Plan and progress](PLAN.md) · [Open questions](QUESTIONS.md)

## The first five minutes

Imagine booting a laptop with no Ethernet port. Before asking you to install, the live desktop shows which devices work, which need attention, and what it could not test. If Wi-Fi needs a redistributable firmware package already on the USB, setup offers to install it offline. If there is no known fix, it says so while your original system is still intact.

The same check should work after an update. A saved local report helps answer “what changed since Wi-Fi last worked?” Reports omit serial numbers, network names and addresses by default.

## What to keep and what to shrink

| Common frustration | Proposed choice | How to tell whether it helps |
| --- | --- | --- |
| Background jobs consume memory even when idle | Start with a minimal Ubuntu LTS package set. Add a small LXQt desktop, file manager, settings, terminal and browser. Offer development, office and printing tools separately. | Compare idle memory and running services with stock Ubuntu Desktop on identical hardware. |
| A tiny installer can leave a machine offline | Keep generic Linux modules and common redistributable firmware on the live image. Load drivers on demand. | Test an offline install with an actual Wi-Fi adapter and reconnect after reboot. |
| An update can break a working display | Keep a previous kernel and a visible recovery menu. Record hardware changes across boots. | Boot the previous kernel and recover a usable session in a test VM. This only covers kernel regressions. |
| Different app stores make maintenance confusing | Use APT for the base. Label app sources and show download size, installed size and background services before changes. | Install, update and remove a sample app on each architecture. |
| ARM support varies by board | Publish a tested device list with exact firmware and image versions. | Distinguish basic boot, working desktop and verified daily use. |

## Design options

1. **Ubuntu LTS minimal + LXQt** is the recommended starting point. It keeps Ubuntu repositories, glibc, systemd, udev, NetworkManager and the distribution kernel. The cost is a larger base than a purpose-built appliance. Validate browser packaging early, including any extra runtime.
2. **Debian stable + LXQt** is a good fallback if the Ubuntu package set exceeds the budget. It retains APT but changes the package versions, firmware selection and support expectations. Do not mix distro repositories.
3. **Buildroot** makes sense for a fixed-purpose device. Maintaining a general-purpose desktop, application catalog and security updates would require considerably more work.

## What we write in Blasto

Use [Blasto](https://github.com/blastoinc/blasto) for new OS tools and decision logic. Start with a read-only hardware adviser, then add installation profile selection, update readiness checks and recovery guidance. Keep the Linux kernel, drivers, bootloader, existing desktop components and package manager upstream.

The [language guide](https://github.com/blastoinc/blasto/tree/main/docs/language) describes native compilation through Rust. Build on each target architecture and ship the resulting executables with their runtime dependencies. Keep compiler tools off the installed system. Verify Linux device access and process APIs before relying on them. Where bindings are missing, pass typed observations from standard Linux tools into Blasto and keep privileged actions in existing system services.

## Proposed budgets

| Profile | Idle memory | Installed disk use |
| --- | ---: | ---: |
| Core with console, networking and APT | ≤ 256 MiB | ≤ 3 GiB |
| Desktop including Core, LXQt and a closed browser | ≤ 768 MiB | ≤ 6 GiB |

Count firmware, installed application runtimes and boot files. Report the compressed download separately. Preserve security updates, accessibility, recovery and offline networking if a budget proves too tight.

See the [build and validation plan](PLAN.md) for the first demo, test cases and hardware matrix.

## License and upstream attribution

Blasto OS is a derivative Linux distribution based on Ubuntu 24.04 LTS (Noble).
It is built from the Ubuntu minimal cloud images and from packages in the
Ubuntu archive, and it adds original tools written in Blasto plus build and
provisioning scripts.

- The original Blasto OS material in this repository is Copyright (c) 2026
  Blasto Inc. and is licensed under the MIT License. See [LICENSE](LICENSE).
- Ubuntu and every other upstream component keep their own licenses and
  copyright notices. The MIT License does not relicense them. See
  [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) for a summary and
  [NOTICE](NOTICE) for the list of changes made to the Ubuntu base.
- Images that are distributed must keep upstream license files, meet the
  source code requirements of GPL and LGPL components, and follow firmware
  redistribution terms.
- Ubuntu and Canonical are trademarks of Canonical Ltd. Blasto OS is an
  independent derivative and is not affiliated with, sponsored by or endorsed
  by Canonical Ltd. Modified Ubuntu images may not be redistributed under the
  Ubuntu trademarks without Canonical's approval.
