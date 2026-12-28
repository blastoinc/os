# Open project questions

## Decisions

- Use Debian 13 (Trixie) on amd64 and arm64. Track updates for that codename and test a major upgrade separately.
- Use the [MIT License](LICENSE) for original Blasto OS work, copyright 2026 Blasto Inc. Review [upstream licenses](LICENSING.md) before image distribution.
- Require [Btrfs snapshots](RECOVERY.md) for system rollback with separate user and container data.
- Use Blasto Core (`blastoinc/core`) for all [20 planned AI features](docs/ai/README.md#required-blasto-core-integration). Keep the complete non-AI milestone first.

## Open choices

These working assumptions allow development to continue. Record the answer and evidence here when a choice is settled.

| Question | Working choice | When to revisit |
| --- | --- | --- |
| Which Windows layouts need dual boot first? | Start with one UEFI/GPT disk, one unencrypted NTFS Windows volume and a backup. Use Windows Disk Management for any shrink. | After testing both boot choices and failure recovery on disposable Windows VMs, review BitLocker and additional layouts. |
| How should an installed system keep Secure Boot working through updates? | Limit Debian’s signed shim and GRUB to the [temporary QEMU trial](BUILD.md#install-and-restore-with-enrolled-firmware). Keep standard and Windows media unchanged. | Decide who maintains the boot files, how to authenticate the configuration, initramfs and root filesystem, and how to recover after a revoked or interrupted update before public distribution. |
| Which physical machines should qualify first? | Start with a 64-bit Intel laptop, AMD desktop and ARM64 UEFI machine. Track Raspberry Pi 5 separately. | Before claiming hardware support, record exact models and firmware. |
| Which browsers should be available? | Desktop includes Firefox ESR. [Common Apps](INSTALL.md#choose-common-apps) offers Chromium and GNOME Web individually. Core offers w3m. | Check installed size and startup when Debian changes a package or its dependencies. |
| How should people choose everyday apps? | Ask about the first activity, leave optional apps unchecked and ask separately about each desktop shortcut. Allow skipping and reopening the guide. | Retest with new catalog entries and launcher names. |
| How much of the system should Blasto own? | Put product decisions in Blasto. Keep the Linux kernel, drivers and existing package services. | Revisit when native APIs for device access and process control have been tested. |
| How should Blasto-specific packages reach existing installs? | Use Debian APT and stage the [signed guest tool channel](release/README.md) locally. Sign `InRelease` and `Release.gpg` with the [Linux GPG key](docs/CODE_SIGNING.md). No client is enrolled. | Approve the publisher certificate, HTTPS endpoint, package scope, rollback tests and rotation plan before enabling clients. |
| Who maintains security updates and receives reports? | Keep previews for testing only. | Publish a contact and support dates before a public release. |
| Should Core change the transparent huge page setting? | Keep the Debian default. The [one-boot trial](INSTALL.md#try-one-memory-setting-for-a-single-boot) is optional on an isolated Core VM. | Repeat the [memory and package recovery tests](RESULTS.md#core-under-load-during-an-interrupted-upgrade) on physical hardware and check sustained application performance. The [accelerated guest](RESULTS.md#core-on-an-accelerated-x86-64-guest) used less memory at idle but took longer to allocate and touch the buffer with `never`. |
| Should Core ship with remote login? | Omit the SSH server from disposable local VMs. | Revisit for a server profile with explicit account setup. |
| What should trigger a low-space warning? | Display a warning under 512 MiB free on root or 128 MiB on boot. Never approve an update based only on these numbers. | The checkpoint gate additionally reserves 512 MiB beyond the update estimate and checks 64 MiB of allocated metadata. Compare both thresholds against real transactions. |
| Should a VM be usable without a password? | Require a local owner password by default. Limit automatic login to the live session and an explicit, unprivileged disposable preview. | Evaluate configurable usernames, keyboard layouts and account recovery before shipping persistent hardware images. |
| Which Windows hosts are required? | Prioritize Windows x86-64 with Workstation and Hyper-V Gen 2. Track Windows on ARM as unverified. | Confirm the user's Windows CPU and product versions for physical qualification. |
| What does Docker support include? | Start with the Engine, Compose and Buildx in an optional profile. Keep the default user outside the privileged docker group. | Evaluate rootless Docker, a published OCI base image and project templates after local container tests. |
| Which Docker Hub namespace owns releases? | Build local tags and two-platform archives first. Keep registry publication manual. | Confirm the organization and repository before offering public pulls. |
| Which installer should handle disks? | Start with virtual disks. Share planning rules across the CLI and GUI and refuse to overwrite existing images. | Evaluate an established backend for partitioning, encryption and recovery on physical hardware. |
| What should encrypted storage protect? | Start by testing a separate LUKS2 home volume for local administrators. Keep the system, logs, containers and EFI outside that protection and label the scope explicitly. | Test boot prompts, cancellation, incorrect input and recovery on both CPUs. Review full system encryption and an independent recovery key policy before a hardware release. |
| How many checkpoints should survive? | Keep every checkpoint during initial trials. Preserve at least one known-good root when a retention policy is added. Refuse updates when free space cannot be established. | Measure Btrfs metadata and data use after kernel and desktop upgrades. |
| How should product setup work? | Install the base offline. Require Blasto Core for any product. Download [Stack Installer](https://github.com/blastoinc/stack-installer) and selected products on demand. Never ship them inside OS images. | Confirm the approved publisher keys, per-CPU Linux releases and immutable HTTPS addresses before enabling production downloads. |
| May developers test without signed Blasto packages? | Yes, temporarily. Use [development checksums](APPS.md#unsigned-development-only), HTTPS and a conspicuous warning with explicit consent. Preserve an offline base and separate service approval. | Identify signed replacements on each CPU before public distribution. |
| Does selecting one app authorize service deployment? | No. Choose each desktop app independently. Show the full service list. Require separate consent after sign-in and a successful Stack Installer run before installing clients. | Check cancellation, partial provisioning and safe retry against a non-billable service environment. |
| How do we qualify trial signup? | Keep signup optional. The service determines eligibility, trial length and expiry even after OS rollback. | Obtain a test invitation and non-billable service account. Confirm live plan selection and bundle coverage for Command Center and Node. The [public check](RESULTS.md#public-signup-pages) returned fallback data. Test acceptance, refusal, cancellation, expiry and reopening a restored system. |
| Which firmware can we ship? | Review Debian main and non-free-firmware packages per device and license. | Confirm terms and exact adapter requirements before distributing images. |
