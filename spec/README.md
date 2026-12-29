# BlastoSpec rules for Blasto OS

Each file covers one decision. The [repository rules](../AGENTS.md) and [PR template](../.github/pull_request_template.md) require a BlastoSpec review on every change.

Run `scripts/check` on the [Linux build host](../BUILD.md). It builds fresh executables and uses the native [Blasto 0.8.0 checker](https://github.com/blastoinc/blasto/blob/v0.8.0/spec/README.md). It works offline after installing the toolchain.

| File | Decision | Observable output |
| --- | --- | --- |
| [Local accounts](account-local.blastospec) | Select local administrator or locked preview | Native decision and observed account state in a fixture |
| [Common app guide](apps-common-guide.blastospec) | Start with an activity and ask about desktop shortcuts separately | Availability, review, consent and installed files |
| [Debian app installation](apps-common-debian.blastospec) | Authorize fixed package choices with the APT checkpoint enabled | Refusal, refresh, installation or verified result |
| [Desktop shortcuts](apps-common-shortcuts.blastospec) | Copy trusted launchers to a private desktop without overwriting files | Created, already identical or refused |
| [Common applications](apps-common-catalog.blastospec) | Select a native Debian offer by activity and edition | Exact package, launcher or terminal-only flag, or refusal |
| [Desktop products](apps-selection.blastospec) | Check one package or link request | Native selection decision |
| [Product bundle](apps-bundle.blastospec) | Verify local packages against the publisher | Authenticated files and metadata |
| [Desktop product combinations](apps-product-matrix.blastospec) | Simulate both installation stages before staging a feed | Local package inventory, missing dependencies and client conflicts |
| [Published Linux products](apps-release.blastospec) | Check a signed versioned Debian release | Selected CPU, publisher, release files, package and transport |
| [Product feed](apps-feed.blastospec) | Check publisher, Debian inputs and CPU | Digest-named files and catalog contents |
| [Product transfers](apps-transfer.blastospec) | Validate selected downloads and the Core handoff | Transferred objects, checked bytes or refusal |
| [Unsigned development](apps-development.blastospec) | Require checksums and warn before test installs | Host staging, native policy, review and service handoff |
| [Stack decisions](apps-stack-action.blastospec) | Separate preview, service consent and completion | Native Blasto action |
| [Product metadata](apps-metadata.blastospec) | Keep payloads out of the image and isolate the test VM | Generated files and rejection paths |
| [Download setup](apps-setup-download.blastospec) | Require Core for every app and delay the clients | Review, APT simulation and installed menu |
| [Product outage](product-outage.blastospec) | Keep failed download tests isolated on a fresh Desktop disk | CLI and GTK retry, offline setup and restore |
| [Service setup](apps-services.blastospec) | Ask the owner before starting the full stack | Service completion, cancellation and selective retries |
| [Saved installation](apps-saved-result.blastospec) | Check Stack Installer as the local owner | Browser handoff, interrupted setup, reuse and missing results |
| [Product media](apps-media.blastospec) | Keep products off all installation media | ISO staging, initramfs and package audits |
| [Product setup](apps-setup.blastospec) | Check mixed choices, dependencies and trial links | Installer plan or refusal and menu files |
| [Private application tests](apps-qualification.blastospec) | Select real packages in offline setup and verify them after restore | Package, menu and window checks |
| [Trial shortcuts](apps-browser.blastospec) | Follow only a selected service link in a disconnected test | Real desktop entries, native URLs and browser test conditions |
| [Rust library notices](release-rust-notices.blastospec) | Preserve the library notices in native packages | Exact matches, altered files, missing licenses and links |
| [Container inventory](release-cli-inventory.blastospec) | Check the selected Docker and OCI files, sources and notices | Temporary package data, native tools and OCI layers |
| [Container archive](container-archive.blastospec) | Check the CPU target and integrity of an archive | Result of the OCI reader using test layers |
| [Docker in setup](docker-setup.blastospec) | Check the developer choice, media and owner | Skipped, offered, accepted or refused |
| [Docker VM](docker-preview.blastospec) | Report optional Engine access and plugin state | First bracketed code from the native tool |
| [Dual-boot policy](windows-action.blastospec) | Limit the installer to the reviewed Windows reservation | Decision from the native Blasto policy on each CPU |
| [Windows reservation data](windows-reserved-bytes.blastospec) | Detect stale data inside the new test partitions | Detached sparse VHDX files |
| [Windows NTFS boundary](windows-ntfs.blastospec) | Check both records against the Windows extent before any write | Sparse disks, interrupted resize and confirmation changes |
| [Windows protective MBR](windows-mbr.blastospec) | Recognize the protective sector layout used by Windows and refuse hybrids | Sparse 256 GiB and 3 TiB GPT disks |
| [Windows interruption](windows-interruption.blastospec) | Interrupt the test copy and check both backing disks and the original startup entry | Simulated QMP responses, sparse QEMU images and an isolated test runner |
| [Windows boot choices](windows-boot-choice.blastospec) | Confirm the reviewed entries and the staged chooser before updating BootOrder | Firmware variables in temporary directories and recorded writes |
| [Windows handoff](windows-live.blastospec) | Verify the code, disk layout, UEFI options and fixed root size | C# and Python checks on synthetic files and simulated firmware |
| [Windows kit](windows-kit.blastospec) | Bind an AnyCPU wizard to a dedicated ISO and package both in one ZIP | Compiled resources, adjacent media, mode checks and archive readback |
| [Windows ARM64 job](windows-arm-dispatch.blastospec) | Select the Windows 11 ARM64 setup test | Manual workflow, checkout and CPU |
| [Windows setup](windows-setup.blastospec) | Reserve two new Blasto partitions in unallocated space | AnyCPU planner outcomes by kit architecture with an in-memory provider under Mono |
| [Atheros USB firmware](hardware-ath9k.blastospec) | Check two firmware names against Debian main | Candidate, prepared folder or offline check |
| [Wireless firmware links](hardware-aliases.blastospec) | Check exact WCN6855 and Broadcom aliases | Signed fixtures for both packages and the native policy |
| [Broadcom board files](hardware-brcm-board.blastospec) | Check board names with spaces and two same-directory links | Signed test archives and the native firmware policy |
| [Broadcom and Cypress firmware](hardware-cypress.blastospec) | Match both names to the same authenticated package | Prepared folder, offline verification or refusal |
| [Wi-Fi firmware](hardware-firmware.blastospec) | Select one package for a named firmware file | Signed catalog lookup, optional download and offline checks |
| [Hardware](hardware-wifi.blastospec) | Distinguish radio blocks on an interface or a standalone WLAN switch | First bracketed advice code from the adviser |
| [Blasto updates](updates-channel.blastospec) | Bind a package pair to time-limited APT metadata | Complete verified indexes or refusal |
| [Debian inputs](upstream-inputs.blastospec) | Select reviewed images and package versions for a seed | Accepted (0) or refused (1) by the host readers for each CPU |
| [Debian mirror](debian-mirror.blastospec) | Assemble verified Debian inputs for a private VM test | Exact metadata, package delivery or refusal |
| [Common app installation in a VM](apps-common-vm.blastospec) | Run the real picker in a connected owner VM and restore the checkpoint | Workflow, exact menu choices and one new checkpoint |
| [Online upgrade](online-upgrade.blastospec) | Limit the opt-in Core upgrade test to one Debian utility | Guest plan, checkpoint and manual dispatch validated |
| [Virtual Wi-Fi](virtual-wifi.blastospec) | Check the simulated radio pair and active peer inside one offline VM | Test environment accepted or refused |
| [Installed Ethernet adapters](installed-ethernet.blastospec) | Verify five restricted networks across a Btrfs restore | Device identity, link, drivers, leases and changed subnets |
| [Installed VM network](installed-network.blastospec) | Limit opt-in network tests to a fresh installed VM | Isolated or outbound settings, disconnected VM or refusal |
| [Ethernet adapter tests](vm-ethernet.blastospec) | Verify isolated leases and observed drivers | Diskless QEMU arguments and guest report validator |
| [Early SCSI media](live-scsi.blastospec) | Load LSI drivers for optical startup and check media discovery | Verified Linux live overlay or refusal |
| [Storage controller tests](vm-controllers.blastospec) | Select verified media and seven disposable virtual disks | QEMU arguments or refusal |
| [Guest inventory](vm-manifest.blastospec) | Check an offline guest disk, seed, CPU and package state | Verified package list and local hashes or refusal |
| [VM hosting](vm-host.blastospec) | Check CPU families, QEMU and KVM access | Advice on testing acceleration or switching to emulation |
| [VM network](vm-connection.blastospec) | Choose network access or refuse a launch | Arguments from the real launcher with a stand-in QEMU executable |
| [Installer display](install-layout.blastospec) | Reserve room for window borders and action buttons | Full, compact or hidden artwork based on usable screen size |
| [Desktop KVM configuration](desktop-kvm-config.blastospec) | Check offline launch and admission requirements | Isolated Desktop test or refusal |
| [Desktop installation with KVM](desktop-kvm.blastospec) | Check GUI setup, disk boots and offline restore | Active KVM, stage order and failure handling |
| [VM package audit](guest-audit.blastospec) | Check the package database after guest changes and recovery | Successful empty audit or refusal |
| [Nested VM package setup](nested-packages.blastospec) | Try the package script with simulated APT plans and failures | Commands reached and final status |
| [Nested Desktop boots](nested-kvm.blastospec) | Check two isolated KVM starts inside Desktop after connected package setup | Separate guest checks, stage order and refusal |
| [Live KVM timeouts](live-kvm-timeout.blastospec) | Identify the start that timed out | Last observed marker or shutdown stage |
| [Native Core installation](install-kvm.blastospec) | Run five offline setup, disk and recovery stages | Isolation, active KVM or refusal |
| [Installer disk controllers](install-storage.blastospec) | Attach a tagged virtual disk to a selected QEMU bus | Launcher arguments, optical drive placement and network isolation |
| [Desktop EFI repair](install-desktop-efi.blastospec) | Test boot file repair on one offline Desktop VM with a matching ISO | Trial stages, drive selection and refusals |
| [Desktop kernel menu](install-desktop-kernel-menu.blastospec) | Check two normal entries and one movement before selecting the older kernel | Simulated framebuffer and key events |
| [Desktop kernel fallback](install-desktop-kernel.blastospec) | Select the previous kernel once and restore both menu entries on Desktop | Refused, Desktop or separate Core path |
| [Desktop USB](install-desktop-usb.blastospec) | Restore from the same virtual USB image used for setup | Media changes, disk starts, boot sources and guest checks |
| [Desktop recovery](install-desktop-recovery.blastospec) | Install and restore from a single Desktop ISO | Media choice, checksums, controller and optical or USB boot checks |
| [First use](install-first-use.blastospec) | Cancel, recheck the preview, install offline, sign in twice and restore the original checkpoint | Refusal, terminal or shared check, or graphical check |
| [USB installation](install-usb.blastospec) | Distinguish a verified USB boot device from the target disk | QEMU arguments, ISO digests and candidate count |
| [Desktop startup](desktop-session.blastospec) | Stop automatic login from repeating after an X failure | Launcher result, private terminal input, unchanged owner logout and session log |
| [VM power defaults](desktop-vm-power.blastospec) | Keep first sign-in clear on VMs without batteries or lids | Session settings search path or unchanged LXQt detection |
| [Desktop VM check](install-guest-window.blastospec) | Present the same report in a window and the terminal | Native advice with simulated devices and a separate GTK test |
| [Windows VM check](install-guest-windows.blastospec) | Direct the user to compare the Windows reservation | Dedicated media marker, synthetic disks and native advice |
| [Unbound VMware PVSCSI](install-pvscsi.blastospec) | Explain a missing disk when a controller has no driver attached | Observe PCI binding only on a standard live VM without a target |
| [Live device drivers](install-physical-drivers.blastospec) | Check selected network and graphics bindings on physical machines | Synthetic sysfs trees and native live-only advice |
| [VM graphics](install-guest-display.blastospec) | Identify a bound VirtIO GPU below a DRM card | Driver names and unchanged native storage advice |
| [VM check](install-guest-check.blastospec) | Explain guest hardware observations without disk access | Sysfs fixture and native read-only advice |
| [Installer scan](install-scan.blastospec) | Check only the selected disk or partition range and report progress | Positioned reads, exact bounds, read failures and nonzero data |
| [Virtual disk guard](install-guard.blastospec) | Reject a changed, busy or occupied disk | Scanner, kernel metadata fixtures and the native installation decision |
| [Home storage packages](install-home-packages.blastospec) | Verify three Debian archives for encrypted storage | Read back files and hashes from a temporary bundle |
| [Encrypted home setup](install-encrypted-home.blastospec) | Split the VM disk and require independent consent and credentials | Execute native policy, inspect verified packages and observe formatter inputs |
| [Encrypted home recovery](recovery-encrypted-home.blastospec) | Preserve and verify the mandatory separate home volume | Exercise checkpoint, recovery and active mount validation |
| [Virtual disk installation](install-action.blastospec) | Confirm and inspect a single eligible disk | Decision from the shared native installer program |
| [Installer](install-target.blastospec) | Preview one proposed system disk | Message from the same Blasto planner with synthetic observations |
| [EFI supplement](install-enrolled-media.blastospec) | Validate the separate trial archive and configuration | Matches or refuses |
| [Enrolled Desktop session](install-enrolled-session.blastospec) | Check the welcome window at sign-in and after rollback | Matches or refuses |
| [Enrolled installation](install-secure-boot.blastospec) | Inspect trial commands, guest probe and serial evidence | Matches or refuses |
| [Debian EFI pair](install-debian-efi.blastospec) | Validate disk boot files for an offline QEMU trial | Accept or refuse before partitioning |
| [First checkpoint and startup](install-activation.blastospec) | Prepare and verify the system before writing EFI files | Contents and publication order |
| [EFI recovery](efi-recovery.blastospec) | Identify a missing loader on an offline VM and check consent | Native decision, boot file checks and publication without replacement |
| [Debian kernel menu](kernel-menu.blastospec) | Check kernel updates, removals and fallback entries | Published GRUB menu or refusal and snapshot digests |
| [Power interruption during APT](recovery-update-interruption.blastospec) | Confirm a durable package write and interrupt a test VM | Separate verification of displaced and restored versions |
| [Power interruption during restore](recovery-restore-interruption.blastospec) | Check both root trees and home after a stop | QEMU controls, checkpoint identity and data markers |
| [APT transaction](recovery-transaction.blastospec) | Estimate combined package and update space before dpkg runs | MiB from the native transaction tool, zero means refuse |
| [Btrfs recovery](recovery-checkpoint.blastospec) | Decide if the updater can attempt a checkpoint | Decision from the native snapshot tool |
| [Installed comparison](resources-comparison.blastospec) | Validate the eight sets of five cold boots | Comparison refused, within budget or above budget |
| [Memory pressure totals](resources-memory-stalls.blastospec) | Preserve separately rounded kernel counters across a workload | Checked start values, deltas and CSV readback |
| [Core pressure tests with KVM](resources-pressure-kvm.blastospec) | Require active hardware acceleration for the complete offline trial | Verified launch, audit and separate results or refusal |
| [Core recovery under load](resources-core-pressure.blastospec) | Compare paired cold starts and recovery after a package failure | Native memory budget, kernel counters and complete trial records |
| [Host measurements](resources-host-samples.blastospec) | Collect and summarize five cold starts on one machine | Systemd label, offline conditions, sample completion and native budget checks |
| [Numbered QEMU records](resources-qemu-samples.blastospec) | Check five offline starts before saving reproducible measurements | Serial fields, actual native budget results and a fresh report destination |
| [Installed resources](resources-installed.blastospec) | Read cold boot and idle samples for Btrfs guests | Check complete sample sets against each profile budget |
| [Emulated CPU models](live-cpu-model.blastospec) | Select an offline optical VM and check both guest processors | Model choice, observed CPU records or refusal |
| [Exported disk shutdown](vm-export-shutdown.blastospec) | Check the full serial output before accepting the copy's reply | Simulated Core and Desktop boots and a final serial read |
| [Desktop power-off](vm-desktop-poweroff.blastospec) | Watch for a VirtIO GPU warning while the installer test guest shuts down | Continue observing or stop the test |
| [Owner desktop captures](vm-desktop-frame.blastospec) | Wait for a complete QEMU screen after sign-in | First attempt, retry or failure |
| [Offline video](live-video.blastospec) | Verify VP8 color changes on the QEMU display | Generated clip, serial transfer, exact order and two loops |
| [Desktop resolution](live-resize.blastospec) | Check display changes inside a live guest | Single X11 display, mode changes, restoration and captured frame |
| [Desktop devices](live-devices.blastospec) | Check the Desktop display, USB input and stereo HDA output | Isolated QEMU command, input events and recorded test tones |
| [Live resources](resources-live.blastospec) | Report a temporary session | Storage label and status from the budget tool |
| [Local disk export](release-export.blastospec) | Convert a powered-off private disk with the build host's Blasto tool | Compared sectors and checksum, or the reason for refusal |
| [Exported disk boots](vm-export-boot.blastospec) | Plan local disk conversions and boot each base through a private overlay | Format selection, persisted files or refusal |
| [Windows disk inspection](windows-vhdx.blastospec) | Verify a detached VHDX before a Hyper-V trial | C# export checks under Mono |
| [VHDX job selection](vhdx-dispatch.blastospec) | Send a synthetic Linux export to the Windows provider for a manual x86-64 simulation | Actual job and step conditions |
| [Signed download list](release-index.blastospec) | Match selected files, CPU, version and complete signed metadata | Rejected, all downloads checked or a verified subset |
| [Linux release signing](release-signing.blastospec) | Sign ISO, VM image and APT metadata with the pinned GPG key | Signed and verified files or refusal |
| [Windows release signing](windows-signing.blastospec) | Require Azure Artifact Signing variables before a Windows release | Present settings or refusal |
| [Installed boot drivers](kernel-installed-drivers.blastospec) | Compare Debian boot modules and their dependencies with the installed kernel | Missing, built-in, omitted, included or rejected |
| [Kernel driver inventory](kernel-drivers.blastospec) | Read the selected kernel and early driver files from a local ISO | Invalid, absent, built-in, module or early |
| [Common Apps files](release-owner-files.blastospec) | Check the exact installed files against the build | Mismatch or complete owner files |
| [Fresh network settings](release-network-defaults.blastospec) | Verify network settings and identity on unmounted live media | Clean state or refusal |
| [Private VM test folder](preview-kit.blastospec) | Check a standard ISO and keep commercial bundles out | Media inspection, CPU selector and transfer folder writer |
| [Preview transfers](release-preview-transfer.blastospec) | Check archive bytes, extracted files and host CPU selection | Standard ZIP writer with small samples and simulated host checks |
| [Transfer hosts](preview-hosts.blastospec) | Opt in to transfer tests on two Mac hosts and Windows | Job selection and the link to the Linux sample producer |
| [Private VM ZIP](release-portable.blastospec) | Wrap and read back a standard preview | File set, checksums, copy integrity and refusal |
| [Offline comparison](preview-page.blastospec) | Check original ZIP and ISO digests for private transfers | Native download selector, archive reader, page generator and output checks |
| [Dual-boot installer](release-dual-installer.blastospec) | Compare the dedicated Windows kit ISO with a matching local installer | Target marker, Windows files, native tool and graphical launcher |
| [Staged installer](release-installer-files.blastospec) | Recreate the standard installer from a matching trusted checkout | Compare archive paths, modes and contents with the local stage |
| [UEFI rebuild](release-uefi-rebuild.blastospec) | Reproduce the standard live GRUB application for the image CPU | Compare the whole file before publishing a report |
| [Early boot files](release-boot-inputs.blastospec) | Match live Linux, BusyBox and early drivers with Debian packages | Per-file SHA-256, archive paths and module order |
| [Debian common licenses](release-common-licenses.blastospec) | Match common license texts and aliases to Debian base-files | Count verified names or refuse mismatched media |
| [License references](release-license-references.blastospec) | Locate common-licenses mentions in saved notices | Resolve a verified file or alias and flag other spellings for review |
| [Debian package notices](release-notices.blastospec) | Compare saved notices to checked Debian packages | Count verified direct and shared references in the test inventory |
| [Debian binary review](release-binaries.blastospec) | Match binary records, direct and linked sources and boot package hashes | Refusal, exact records, unresolved versions or a source-only report |
| [Debian source review](release-sources.blastospec) | Match exact sources and linked dependencies | Local inventories, signed index fields, source paths and checksums |
| [Direct command launches](native-execution.blastospec) | Match the program path for each operation | Incomplete or all required commands observed |
| [Read-only commands](tools-read-only.blastospec) | Run the installation preview and recovery reports | Malformed, cancelled, unknown profile, unknown disk or complete recovery report |
| [Native ARM64 run](native-arm.blastospec) | Check native compiler output, executable headers and manual software boot choices | Refusal or readiness for native ARM64 tests |
| [Guest package sources](release-guest-sources.blastospec) | Rebuild guest packages and native tools from committed inputs | Exact program, package and source archive comparisons |
| [Debian source archive](release-source-archive.blastospec) | Verify and preserve the selected source files | Local temporary cache, synthetic Debian files and exact archive checks |
| [Distribution inventory](release-inventory.blastospec) | Tie binaries to exact sources, linked components and notices | Collected metadata, explicit gaps or refusal |
| [BlastoSpec coverage](blastospec-coverage.blastospec) | Block unlisted behavior, unresolved spec pointers and invalid enforcement settings | Checker report and exit status on temporary repositories |
| [Release files](release-download.blastospec) | Choose the planned VM or Docker file | Full artifact name or a refusal from the Blasto selector |
| [Resources](resources-budget.blastospec) | Evaluate a Core or Desktop sample | Final status line from the budget tool |

The version 2 format uses unsigned integers. In each row below, read values from left to right starting at zero. Memory and disk values use KiB for resource samples and MiB for installation capacity.

| Field | Values in order |
| --- | --- |
| Boot mode | offline, isolated, provision, unknown |
| Disk entry | absent, regular file, dangling symlink |
| Connection | offline, restricted, disk occupied, unknown mode |
| Device | present, absent, unknown |
| OCI scenario | matching image, other architecture, root user, truncated layer, modified layer, no layers |
| Archive judgment | accepted, wrong target or user, bad size, digest mismatch, empty root |
| Radio | open, blocked, unknown, disabled |
| Scan | passed, failed, untested |
| Firmware | verified-usb, missing, unknown |
| Advice | absent, switch, unavailable, untested, failed, scanned, conflict, firmware, offline, disabled |
| Profile | core, desktop, cancel, unsupported. Budget reports accept only the first two. |
| Disk state | unverified, readonly, busy, partitioned, unknown |
| Plan | cancel, choose profile, read-only, in use, partitioned, cannot verify, insufficient capacity, capacity only |
| Layout | supported Btrfs system disk, unknown |
| Packages | consistent, busy, incomplete |
| Checkpoint | unsupported layout, check packages, unknown estimate, low data, low metadata, attempt checkpoint |
| Live status | temporary, invalid sample |
| Product | Parallels, installer, UTM, QEMU, Fusion, Workstation, Hyper-V, VirtualBox, Docker, unknown |
| CPU | amd64, arm64, unknown |
| Edition | Core, Desktop, CLI, unknown |
| Artifact | ISO, QCOW2, VMDK, VHDX, VDI, Docker tar, CLI only, unplanned platform, unknown CPU, unknown product, unknown edition |
| Budget status | within target, memory above target, disk above target, memory and disk above target, invalid sample |

For Docker VM observations, account codes mean ordinary, privileged and unknown. Socket codes mean restricted, writable, missing and unknown. Service codes mean active, inactive and unknown. Compose and Buildx use 0 for unavailable and 1 for present. The output order is restricted, elevated access, unknown, inactive, missing socket, both plugins unavailable, Compose unavailable and Buildx unavailable. The [VM checks](../BUILD.md#docker-engine-guest) run real Docker separately.

## How the check works

[The runner](../tests/specs.py) requests an answer-free plan for each operation, verifies the interface and uses those arguments to run the program. It runs native programs on amd64 and under QEMU user mode for arm64. The VM adapter records each architecture's QEMU arguments in a private test directory. Real boots are a separate check. OCI checks run on the build host with separate descriptors for each target. The checker compares the resulting reports in `out/spec/` with the examples. The check fails on an unknown operation, a missing file, an unrecognized output or an incomplete report.

To inspect a decision or verify a single report after running the suite, use these commands.

```sh
blasto spec check spec/hardware-wifi.blastospec --plan
blasto spec check spec/hardware-wifi.blastospec --results out/spec/hardware-wifi-arm64.json --target arm64
```

## Changing a rule

Use a separate file and adapter for each new operation. Preserve case IDs when the scenario is the same. A changed interface that breaks existing callers needs a new operation ID. For an existing rule, compare the candidate against the reviewed baseline before merging.

```sh
base=$(mktemp)
git show origin/main:spec/resources-budget.blastospec > "$base"
blasto spec check spec/resources-budget.blastospec --against "$base"
```

### Installer display

[os.install.layout.v1](install-layout.blastospec) checks the [GTK sizing decision](../installer/layout.py) in logical pixels. The work area already excludes desktop panels. Result 0 rejects unavailable dimensions. Results 1, 2 and 3 omit the artwork, show the compact sidebar or show the standard sidebar. The [display tests](../tests/installer-ui.py) exercise the actual widgets, keyboard traversal and disk confirmation separately.

### Installation gate

For `os.install.action.v1`, platform is a verified live VM or a physical machine. Profile is Core, Desktop or unknown. Disk state is candidate, verified zeroed, occupied or unknown. Reply is pending, matched or cancelled. The results count from zero in this order.

| Result | Meaning |
| --- | --- |
| 0–4 | Cancel, unsupported machine, unknown profile, too small, too large |
| 5–7 | Contains data, unverified, needs exact confirmation |
| 8–9 | Read every block, initialize Btrfs |

`os.install.scan.v1` measures [the installer reader](../installer/target.py) on temporary files. The [tests](../tests/installer_fixture.py) check byte offsets and lengths, partial reads, I/O errors, data just inside and outside the selected region, the final chunk and progress. The result is 0 for an unverified range or rejected progress message, 1 for all zero bytes, 2 for data and 3 for a valid client message. The CLI and graphical installer use the same region names and percentages. A failed check never authorizes a write. Both the ordinary installer and Windows handoff use this reader.

`os.install.guard.v1` exercises the privileged guard. Cases 0–7 use zeroed, nonzero, short and replaced inputs and check the confirmation gate. Cases 8–12 are model and serial checks. Cases 13–14 simulate the wrong device type and an exclusive open failure. Revision 2 adds cases 15–22 for kernel disk generation and size, mapping contention, simulated removal before each write and use of the held descriptor through both formats and flushes. Revision 3 adds cases 23–43 for explicitly tagged QEMU disks. The native storage decision checks the guest type, CPU, first disk name, exact model, vendor, serial and transport reported by a mock sysfs tree. Revision 4 restricts tagged SATA to amd64, rejects PVSCSI on both CPUs and adds cases 44–55. These cover ARM64 SATA and offline recovery while partition metadata is settling. Revision 5 keeps the refusal of an unrelated third partition and adds cases 56–61. Only a closed, unmounted, correctly labelled LUKS home partition on the same disk can proceed to the separate volume identity checks. Results 0 and 1 mean accepted and refused. The test reads only temporary regular files and never partitions a disk.

`os.vm.install-storage.v1` revision 3 checks the QEMU arguments, network isolation, firmware limits and test disk size. It covers Core, both Desktop setup paths and the switch to Core media when recovering a Desktop disk. The runner rejects competing tests and unsupported launch combinations. Result 0 means refusal and 1–4 identify VirtIO block, NVMe, AHCI SATA and VirtIO SCSI in order. The runner inspects QEMU arguments before launch. Verify [firmware discovery](../tests/firmware-storage.py) and installation separately before recording a boot result.

The privileged live service collects the disk observations itself. See the [installer test guide](../INSTALL.md) for the separate full-system tests.

Exit code 3 means a decision needs review. Explain the difference in the PR, update the revision, run the new examples and obtain Codex review. Keep open questions in [QUESTIONS.md](../QUESTIONS.md). Never substitute a successful syntax check for measured results. Run system tests separately for actual boots, installations and snapshots.

### Desktop artwork

`os.desktop.branding.v1` verifies the official files using the host staging script for each guest build. Cases 0 through 5 cover original artwork, a missing wordmark, changed icon, missing checksum, symbolic link and occupied destination. Results 0 and 1 indicate accepted and refused. This check needs no display. Run `python3 tests/branding.py` with Inkscape to check the rendered desktop as well.

### Blasto package updates

[os.updates.channel.v1](updates-channel.blastospec) exercises the [archive builder](../release/channel.py) on the two actual Debian guest packages. The [cases](../tests/channel_fixture.py) measure binary selection, missing or truncated payloads, matching versions, exact metadata, expiry, index checksums, bypass attempts with other filenames and installed size limits. Output 1 means complete indexes for both CPU targets and a matching release. Output 0 means rejected input. Run the [independent signing and APT tests](../release/README.md#reproduce-offline-tests) to verify the publisher, download and checkpoint paths.

### Docker rollback test

[os.docker.recovery.v1](docker-recovery.blastospec) checks the [package selector](../tests/docker_recovery.py) for the [installed Docker exercise](../tests/installed-docker). Case 18 verifies the read-only attachment, single-threaded CPU emulation and disconnected network in the QEMU arguments. The [cases](../tests/docker_recovery_fixture.py) cover CPU, allowlist, filename, digest, duplicate records and read-only attachment. Output 0 means the exact container package set was selected for the test. Output 1 means refusal. These tests require trusted inputs from the signed Debian package resolver. Only a full VM run exercises the daemon, image, Compose service, volume and restored root.

### Offline recovery

`os.recovery.restore.v1` runs the actual restore routine against two fixture sets. Linux exchanges real temporary directories. The test substitutes Btrfs observations and clone creation. Cases 0 through 10 exercise the normal path, cancellation, wrong disk, wrong ID, an active mount before or during recovery, invalid source, read-only or changed clone, failed sync and lock contention. Results 0 through 6 mean switched, unconfirmed, mounted, invalid source, invalid clone, interrupted and busy. Every refusal must leave the current root in place. Run the [real Btrfs guest tests](../RECOVERY.md) separately.

### VM hardware observations

[os.install.guest-window.v1](install-guest-window.blastospec) compares the [window data](../installer/guest_report.py) with the seven-line terminal report. The [fixture](../tests/guest_window_fixture.py) checks the advice from each native build and rejection of malformed or conflicting recommendations. Result 0 is refusal. Results 1–9 select headings for preview, Windows comparison, missing reservation, existing partitions, no disk, disk model, multiple disks, firmware or other VM settings. Revision 2 adds headings 10 and 11 for a live session on hardware and for testing dual boot in a Windows VM. The [GTK test](../BUILD.md#exercise-the-vm-check-window) exercises actual controls.

[os.install.guest-windows.v1](install-guest-windows.blastospec) checks the [same collector](../installer/guest_report.py) with an explicit media marker and the [native guest check](../src/guest-check.blasto). The [fixture](../tests/guest_windows_fixture.py) uses synthetic device trees. Result 0 is a rejected marker or route. Results 1 and 2 respectively request a Windows preview or warn about missing partitions. Results 3–13 identify CPU, firmware, physical machine, platform, media, absent disk, multiple disks, read-only disk, removable disk, unreadable properties or logical sector size. Results 14–16 preserve the standard occupied, preview and minimum-size decisions. Run [the Windows VM exercise](../WINDOWS.md) separately to check write counters and handoff.

[os.install.guest-check.v1](install-guest-check.blastospec) revision 5 uses the [live collector](../installer/guest_report.py), the native [Blasto advice](../src/guest-check.blasto) and [synthetic device trees](../tests/guest_report_fixture.py). Cases 0–9 cover the VM type, architecture and firmware. Cases 10–27 cover the media, disk count, sector size, partitions and capacity boundaries. Cases 28–39 check unavailable readings, unexpected values, driver names, privacy and size limits. Revision 3 keeps the platform disk model checks from revision 2 and adds cases 40–55 for the verified USB source, ambiguous storage, replaced devices and the physical machine restriction. Revision 4 covers the primary EFI framebuffer, missing and unidentified displays and DRM precedence in cases 56–63. Revision 5 checks that Core and Desktop still refuse physical disk installation and give a live Wi-Fi diagnostic command.

[os.install.pvscsi.v1](install-pvscsi.blastospec) uses [synthetic device trees](../tests/guest_pvscsi_fixture.py), the [live collector](../installer/guest_report.py) and [native advice](../src/guest-check.blasto). Result 1 means no disk and 2 adds the PVSCSI hint. Results 3–12 mean incomplete properties, preview, existing partitions, read-only, multiple disks, unconfirmed model, physical machine, firmware, media and unrecognized VM. VM Check never approves a disk or identifies the device attached to an unbound controller.

[os.install.physical-drivers.v1](install-physical-drivers.blastospec) checks both driver lines from the [collector](../installer/guest_report.py) and compares CLI and window labels. The [fixture](../tests/guest_physical_fixture.py) also verifies native advice for standard, Windows, VM and unknown machines. Result 0 means no adapters. Results 1–4 mean i915, xe, amdgpu or nouveau. Results 5–12 mean iwlwifi, ath10k_pci, ath11k_pci, mt7921e, igb, igc, brcmfmac or r8152. Results 13 and 14 mean an unknown display or network driver. Results 15–19 cover sorted lists, an unknown alongside a known driver, two unknowns, AMD graphics with Broadcom Wi-Fi and the existing framebuffer with Realtek Ethernet. The [native ARM64 test](../tests/arm_host.py) also runs the driver, display, model and window examples. Each of those operations must invoke the compiled `guest-check` directly and match the expected advice. Hardware labels in these tests come from synthetic device trees. They cannot qualify a physical device.

[os.install.guest-display.v1](install-guest-display.blastospec) measures the graphics line of the [live report](../installer/guest_report.py). The [synthetic trees](../tests/guest_display_fixture.py) cover single, missing and competing devices, relative links and unrelated drivers. Results 0–3 mean unknown, VirtIO GPU, VMware graphics or both known drivers in sorted order. Every case still requires the native guest policy to report the absent disk. An identified driver cannot establish display functionality.

[os.install.guest-model.v1](install-guest-model.blastospec) checks how the live session handles Parallels, VMware, Hyper-V and VirtualBox model and vendor attributes. Both operations use the same advice codes. Unavailable, redirected, malformed or unrecognized identity fields on these platforms yield 16 when no earlier problem takes precedence. The collector supplies a state to Blasto and keeps the device strings out of the report.

Outputs 1–15 mean run the separate preview, check CPU, require UEFI, physical machine, unknown VM, check live media, no disk, multiple disks, occupied, read-only, removable, unknown properties, wrong sector size, too small and too large. Output 16 means the virtual model is unconfirmed. Zero is reserved. A preview suggestion cannot authorize writing a disk.

### Controller tests

[os.vm.ethernet.v1](vm-ethernet.blastospec) revision 1 measures the [Ethernet probe](../tests/ethernet_probe.py). Cases 0–6 require a local ISO, firmware, five restricted networks and no disk. Cases 7–20 check the completeness of a five-adapter report and the driver for each model. Outputs 0, 1 and 2 mean refusal, isolated launch and verified report. Run the separate [live tests](../DOWNLOADS.md#virtual-ethernet-tests) to check actual DHCP.

[os.live.scsi.v1](live-scsi.blastospec) checks early media support. Cases 0–8 run [module assembly](../live/modules.py) with simulated Debian metadata and compressed fixtures. Cases 9–22 check direct Linux startup with an isolated read-only SCSI disc. Cases 23–35 check the device and live overlay markers. Output 1 accepts a check and 0 refuses it. The [media test](../INSTALL.md#check-early-scsi-media-discovery) requires a real Core ISO.

[os.vm.controllers.v1](vm-controllers.blastospec) checks the [controller test command](../tests/controller_probe.py) for each CPU. The [cases](../tests/controller_fixture.py) measure disk size and path checks, labels, ISO digest verification, attached controller models, read-only firmware, disposable writes and disconnected networking. Revision 3 requires separate results for the 53C895A and SAS1068 as well as the original five controllers. Missing or repeated evidence always fails. Output 0 means success, 1 means refusal and 2 records unavailable PVSCSI on the ARM64 kernel. Linux driver and filesystem checks require a separate [live boot](../DOWNLOADS.md#storage-controller-tests).

### Guest inventory

[os.vm.manifest.v1](vm-manifest.blastospec) revision 2 runs the [exporter](../scripts/manifest) against [small disposable guest filesystems](../tests/manifest_fixture.py) for each CPU. Cases 0–3 check all four profiles. Cases 4–16, 27–29 and 31–38 change the dpkg database. An installed package selected for future removal or purge remains in the inventory. An error flag or partial transaction blocks the export. Cases 17–26 and 30 exercise disk type, seed, paths, locking and scratch space. Output 1 requires the complete package list and correct disk, seed and list hashes. Output 0 requires refusal with the old reports intact. Each case checks temporary file cleanup.

### Optional VM hosting

[os.vm.host.v1](vm-host.blastospec) measures [native advice](../src/virtualization.blasto) on both CPUs. The host and guest use the CPU codes above. Emulator values are missing, present and unknown. Device values are accessible, restricted, missing and unknown. Environment values are native, virtual machine and unknown. Outputs 0 through 6 mean unknown, candidate for a KVM test, different CPU families, missing native KVM device, missing nested KVM device, restricted access and missing emulator. The [package tests](../tests/check-tools.py) exercise the unprivileged collector separately. See [VM hosting](../VM-HOST.md) for the limits of a local observation.

### Owner desktop captures

[os.vm.desktop-poweroff.v1](vm-desktop-poweroff.blastospec) revision 1 checks the [shutdown observer](../tests/desktop_poweroff.py) in the [installation test](../tests/install-vm.py). After the systemd or kernel power-off message, a kernel warning identifying the VirtIO GPU on the same line must fail the Desktop test. The [examples](../tests/desktop_poweroff_fixture.py) cover fragmented reads, buffered output, other drivers, the scope of the final wait and existing error handling. Outcomes 0 and 1 mean stop or continue. Continuing leaves every other guest check in effect.

[os.vm.desktop-frame.v1](vm-desktop-frame.blastospec) revision 1 checks [installer and installed Desktop captures](../tests/desktop_frame.py). A mapped X11 window can precede the first visible frame. The [examples](../tests/desktop_frame_fixture.py) exercise complete, missing, delayed and malformed images, a stale previous result and monitor errors. Outcomes 0–2 mean failure, a complete first capture or a complete capture after retry. These checks reject blank images. Verify the expected application separately in the guest and inspect the screenshot before publishing it.

### Wi-Fi radio state

[os.hardware.wifi.v1](hardware-wifi.blastospec) revision 3 keeps all previous input and output codes. Device 3 means Linux exposes a standalone WLAN switch without a wireless interface. With an untested scan and unknown firmware, an observed hardware or software block uses the existing switch or disabled advice. No known block leaves the interface absent. A scan result or a firmware claim based on that switch alone is a conflict. The [collector checks](../tests/check-tools.py) exercise synthetic Linux device trees, including hardware priority, other radio types, missing flags and multiple switches.

### Wi-Fi firmware

[os.hardware.firmware.v1](hardware-firmware.blastospec) revision 3 tests the [policy](../src/firmware-action.blasto) and [file checker](../scripts/blasto-firmware). The [tests](../tests/firmware_fixture.py) use real Debian package tools, a synthetic package, disposable signing keys and an isolated file source. Results 0–5 mean refusal, a catalog or input match, permission to download, local inspection only, a prepared folder and successful offline verification. The test harness refuses unexpected network requests. Physical radio tests remain separate.

[os.hardware.aliases.v1](hardware-aliases.blastospec) checks [39 recorded links](../evidence/drivers/firmware-aliases.csv) using the [firmware fixture](../tests/firmware_aliases_fixture.py). Cases 0–38 use the recorded requests. The rest exercise ordinary files, changed links, owner and archive checks and the `ath11k-pair` decision in [Blasto](../src/firmware-action.blasto). Result 0 means refusal, 4 means save and 5 means verified. The package must match the pair even after the initial lookup.

[os.hardware.brcm-board.v1](hardware-brcm-board.blastospec) uses the [board table](../evidence/drivers/broadcom-boards.csv) with [signed fixtures](../tests/brcm_board_fixture.py). The collector accepts only the listed requests with spaces. The `board-request` decision requires a single `firmware-brcm80211` owner before any package download. Seven files must be regular. The two known links use `brcm-pair` after checking the sibling file, link text and both index entries. Results 0 through 5 mean refusal, description, download, local check, saved folder and successful verification. The [Debian package checks](../docs/WIFI-FIRMWARE.md#broadcom-board-names-with-spaces) are separate from device qualification.

[os.hardware.cypress.v1](hardware-cypress.blastospec) exercises all 19 [recorded pairs](../evidence/drivers/wireless-targets.csv) through the [signed package fixture](../tests/cypress_fixture.py). The reader checks the exact link text and one nonempty regular target in the same archive. Only `firmware-brcm80211` can use the new `brcm-pair` result. The previous rules for direct regular files and the two Atheros requests still apply.

[os.hardware.ath9k.v1](hardware-ath9k.blastospec) uses the next 25 scenarios in the same fixture. The two supported ath9k HTC requests select a candidate from the CPU-specific main index. The tests require a matching source, package and file and keep verification offline.

### Disk exports

[os.release.export.v1](release-export.blastospec) revision 2 checks the [local exporter](../scripts/export-vm) with temporary images for each guest CPU. Cases 0 through 8 cover a standalone disk, active launcher, existing disk, existing checksum, linked source, backing file, unavailable ARM64 format, changed sector and redirected directory. Cases 9 and 10 require the build host’s own executable. Case 11 checks the Desktop filename and conversion. Result 0 requires a matching conversion and valid checksum. Results 1 through 7 mean busy, already published, invalid source, dependent source, unavailable format, differing sectors and redirected output. Result 8 means the native tool is missing or lacks execute permission. The host runs QEMU image tools, with a waiting emulator stand-in for the launcher test. These tests do not boot a VM.

[os.vm.export-shutdown.v1](vm-export-shutdown.blastospec) passes [simulated replies](../tests/export_identity_fixture.py) through the [copy test](../tests/export_identity.py) and its serial reader. Result 1 means the test can accept the reply. Result 0 rejects a failed QEMU exit or a VirtIO GPU warning during Desktop shutdown, even when the warning spans two reads.

[os.vm.export-identity.v1](vm-export-identity.blastospec) revision 2 checks the [copy test](../tests/export_identity.py) and its [fixture](../tests/export_identity_fixture.py). Cases 0–13 check two boots per copy and compare the two results. Cases 14–36 run the guest command against temporary files. Cases 37–41 inspect format selection, normal operation and source and media checks. Revision 2 adds cases 42–49 for selecting all supported formats and rejecting invalid plans or changed media. Cases 50–63 simulate four x86 disk exports, including reused identities across formats, rejection of duplicate or mislabeled formats and failure to keep a stable identity. The tests cover ARM64's QCOW2-only plan separately. Output 1 means the trial accepted the observations, 0 means it stopped. Use [two fresh copies in QEMU](../DOWNLOADS.md#check-two-copies-of-a-vm-disk) for an actual first-boot check.

[os.vm.export-boot.v1](vm-export-boot.blastospec) revision 2 checks [format selection and overlays](../tests/export_boot.py). The [fixtures](../tests/export_boot_fixture.py) ask the native host selector about both guest CPUs and exercise the QEMU disk tools on small volumes. Cases 25–27 check the selector paths for x86-64, ARM64 and an unsupported host. All four formats are tested on the host. Only QCOW2 is planned as a disk export for ARM64. Output 0 means refusal or interrupted execution, 1 means a complete format list or the correct selector path and 2 means two successful opens per overlay. A full [installation and two boots](../DOWNLOADS.md#build-and-check-local-disk-formats) are separate.

[os.vm.windows-vhdx.v1](windows-vhdx.blastospec) checks [export requests and provider results](../scripts/ExportDisk.cs) under Mono. The [probe](../tests/windows/ExportProbe.cs) uses a memory stream and synthetic metadata on both passes. One accepts and zero refuses. The size boundaries cover the supplied value only. They do not certify a disk of that size. The Windows x86-64 VM format is the only target here.

[os.build.vhdx-dispatch.v1](vhdx-dispatch.blastospec) reads the manual workflow through the [fixture](../tests/vhdx_fixture.py). It uses the event, ref, CPU and mode numbers of the [ARM64 job check](arm-dispatch.blastospec) with 8 for `kvm-hosts`. One selects the test and zero skips it. For `amd64` with `simulate` on a branch, the Linux job creates a new patterned disk. It checks every guest byte before sending the compressed VHDX and digest as job outputs. The [Windows job](../tests/windows/export.ps1) exercises the [PowerShell command](../DOWNLOADS.md#check-a-vhdx-on-windows) on that file and checks the digest again. No installed disk, Windows kit or boot is involved.

### Download list

[os.release.index.v1](release-index.blastospec) revision 1 uses the [native selector](../src/download.blasto) on both CPUs and the [candidate and content checks](../release/downloads.py). The [fixtures](../tests/download_fixture.py) cover installer and VM formats, both container formats, input files, versions, subset checks, changed data and the exact checksum text. Results 0, 1 and 2 mean refusal, a complete match and a selected subset. A separate [signature test](../tests/check-download-index.py) runs the actual verification command with temporary OpenPGP certificates. A content match alone is insufficient.

[os.release.signing.v1](release-signing.blastospec) revision 3 exercises the [Linux signing tool](../release/signing.py). The [cases](../tests/signing_fixture.py) cover ISO and VM signatures, missing credentials, a fingerprint mismatch, a changed checksum list, APT `InRelease` and `Release.gpg`, unsigned files, a different signer and reviewed container checksums. Cases 13–27 check both signing orders, repeated runs, interruptions, shared publisher files and output conflicts. They also compare the previous files after rejection. Output 1 means the files were signed and verified against the pinned fingerprint. Output 0 means refusal. Run the [independent signing test](../tests/check-linux-signing.py) with a throwaway key.

[os.release.windows-signing.v1](windows-signing.blastospec) revision 1 exercises the [Windows credential check](../packaging/signing/check.sh). The [cases](../tests/windows_signing_fixture.py) cover a complete set of Azure variables, each missing variable, a whitespace value and an unset optional `AZURE_SIGNER_NAME`. Output 1 means every required Windows signing variable is present. Output 0 means refusal. Run the [independent Windows signing test](../tests/check-windows-signing.py) with fixture values. Authenticode signing and `Get-AuthenticodeSignature` checks run on the Windows CI and release hosts described in [code signing](../docs/CODE_SIGNING.md). The Linux checker cannot call that Windows API.

### Distribution inventory

[os.release.preview.v1](preview-kit.blastospec) revision 6 checks the [transfer tool](../release/preview.py). Cases 0–9 check the ISO file list and UEFI boot extent. Cases 10–13 check CPU headers, 14–19 cover installer entries and 20–24 cover initial guest state. Cases 25–31 use the native download selector and a temporary filesystem to exercise copying and failure cleanup with the disk inspector replaced. Results 0, 1 and 2 mean refusal, one successful check and a verified fixture folder. Real [ISO and package verification](../RESULTS.md#private-vm-test-folders) runs separately. Cases 32–37 require the VM check command, reader, native policy and correct desktop entry in the live image. Cases 38–44 reject the isolated test certificate, embedded product metadata, stray EFI programs, Windows executables and accidental Windows mode. They exercise the new blank-disk marker and keep the marker-free standard ISO path. Cases 45–46 stage the real installer and compare its native Common Apps catalog with the build for that CPU. Cases 47–60 check missing, duplicated and misplaced entries. The guide belongs to the installed owner account. Revision 6 adds cases 61–63 to exercise the combined guest and network checks, including refusal of old leases and logs.

[os.release.network-defaults.v1](release-network-defaults.blastospec) revision 1 covers the [network defaults](../release/network_defaults.py). The [test](../tests/preview_network_fixture.py) builds small ext4 files from the actual Core and Desktop defaults and checks the network file, permissions, host name, machine identity, D-Bus link, leases and saved connections. It also checks malformed directory listings and read errors. The image hash must stay unchanged.

[os.vm.installed-drivers.v1](kernel-installed-drivers.blastospec) checks the [installed boot archive](../tests/installed_drivers.py). The [fixture](../tests/installed_drivers_fixture.py) supplies two archives, two sets of indexes and small synthetic module files. Cases 0–12 check presence, module identity and bytes. Cases 13–27 check the dependency graph and indexes. Cases 28–47 cover file types, names, layout, compression and size limits. Output 0 rejects inconsistent data, 1 means absent, 2 built in, 3 omitted from startup and 4 included with matching dependencies. Real media use [the optional inventory check](../DOWNLOADS.md#check-the-drivers-copied-to-disk).

[os.vm.kernel-drivers.v1](kernel-drivers.blastospec) checks the [file inventory](../tests/kernel_inventory.py) with [synthetic kernel records and modules](../tests/kernel_inventory_fixture.py). Output 0 rejects inconsistent records or bytes. Output 1 means the name is absent from both kernel indexes, 2 means built in, 3 means a module on the root filesystem and 4 means a matching module in the early load list as well. No file result proves that a device works. Firmware, host support and actual device behavior require separate checks.

[os.release.owner-files.v1](release-owner-files.blastospec) packs the staged owner files using the same GNU cpio format as the ISO. It compares the file bytes, executable mode, ownership, link count and native catalog with the original local build. It also reads the ELF header to check the native catalog's CPU even if both copies are wrong. The comparison never executes programs from the archive.

[os.release.preview-page.v1](preview-page.blastospec) revision 1 checks the [offline comparison page](../DOWNLOADS.md#compare-private-files-offline). The [fixture](../tests/preview_page_fixture.py) gets installation names from the native selector and prepares temporary archives with the normal inventory writer. It exercises the command on complete builds, damaged records and unsafe paths. Results count the kits in a verified page. Zero means the command refused and preserved the destination. These cases inspect the embedded records, script integrity and network restrictions. For the JavaScript comparison logic, run `node tests/preview-page.test.cjs` with Node.js 22 or later on a test host. That uses Web Crypto and memory buffers. Opening a file in a specific browser or trying a VM requires separate tests.

[os.release.preview-transfer.v1](release-preview-transfer.blastospec) uses the [standard writer](../release/portable.py) and [fixed sample data](../tests/preview_transfer.py). The [local fixture](../tests/preview_transfer_fixture.py) measures acceptance (1) or refusal (0) with Python extraction and simulated host identity. It also checks both Windows child environments and rejects malformed digest output. Only the [manual host jobs](../DOWNLOADS.md#test-mac-and-windows-zip-handling) can verify the native tools.

[os.build.preview-hosts.v1](preview-hosts.blastospec) counts the selected transfer hosts in the [CI workflow](../.github/workflows/ci.yml). A manual branch run with amd64, simulate and explicit verification selects three hosts. All other combinations select zero. The [runner](../tests/preview_transfer_fixture.py) uses the ARM dispatch event, ref, CPU and mode tables. Selection 0 means skip, 1 means verify and 2 means omitted.

[os.release.portable.v1](release-portable.blastospec) revision 2 checks the [portable ZIP](../release/portable.py) with the native ISO selector, actual compression, file digests and temporary inputs. The [fixture](../tests/portable_fixture.py) replaces disk inspection with a test inventory, then exercises the real manifest writer, ZIP reader and destination checks. Cases include altered files, missing notices, duplicate names, wrong metadata, archive damage and conflicting build options. Output 0 means refusal, 1 a verified ZIP, 2 a normal folder, 3 a repeatable ZIP and 4 invalid options rejected before a build starts.

[os.release.inventory.v1](release-inventory.blastospec) revision 2 uses the [inventory reader](../release/inventory.py) on temporary dpkg databases, Debian boot packages and unmounted ext4 test files. The [cases](../tests/inventory_fixture.py) cover installed, held, pending removal and broken packages, explicit binary rebuild sources, Built-Using fields, verified boot inputs and notice collection. Output 0 means refusal, 1 means the requested records were collected and 2 means at least one notice needs investigation. All outcomes require a separate [licensing review](../LICENSING.md).

[os.release.rust-notices.v1](release-rust-notices.blastospec) revision 1 checks the [notice copier](../scripts/rust_notices.py) against each native package. Result 1 means the standard library document and 12 license texts match the pins and were copied. Result 0 means refusal. The [tests](../tests/rust_notices_fixture.py) omit and change each file, try extra files, check inputs with links and protect existing output directories.

[os.release.cli-inventory.v1](release-cli-inventory.blastospec) revision 2 adds checks for missing, changed, extra and linked runtime notices in cases 27–30. It checks the [container reader](../release/cli_inventory.py) for each CPU. Cases 0–18 use actual native tool packages, temporary Debian status records, package notices and license aliases. Cases 19–26 match the two [generated image formats](../tests/cli_inventory_fixture.py) and require the exact local checksums. Outputs 0–3 mean refusal, collected records, missing notices for review and matching manifests. The disk reader shares the same package query and report tables. Its disk and boot checks still apply independently.

### Live media

`os.live.boot.v1` revision 2 inspects the launch arguments of the actual VM wrapper with an emulator stand-in. Core and Desktop each require two virtual CPUs on one TCG thread on both architectures. Cases 0 through 8 cover Core, Desktop, missing, empty and linked media, an unplanned profile, an occupied build directory and existing ISO or checksum files. Results 0 through 4 mean read-only optical media alone, invalid media, unsupported profile, previous build and existing artifact. Run the [two real ISO boots](../BUILD.md#live-iso) for each architecture.

### Removable live media

[os.install.desktop-efi.v1](install-desktop-efi.blastospec) revision 1 checks the [EFI drill](../RECOVERY.md) separately. The [fixture](../tests/desktop_efi_fixture.py) exercises the argument parser and intercepts the final QEMU launch before any virtual machine starts. Results are refusal (0), a Desktop sequence or command (1), and the original Core sequence (2). Only a separate end-to-end VM run demonstrates a working repair.

[os.install.desktop-usb.v1](install-desktop-usb.blastospec) uses the [USB fixture](../tests/desktop_usb_fixture.py) and the same runner. Cases 0–14 cover USB setup, missing or changed media and conflicting options. Cases 15–30 check media attachment and restore restrictions. Cases 31–34 check the USB and optical probes. Output 0 means refusal, 1 the single Desktop test and 2 the existing Core recovery path. Check the real ISO on a disposable VM separately.

[os.install.desktop-recovery.v1](install-desktop-recovery.blastospec) uses the [test runner](../tests/install-vm.py) with a [disposable fixture](../tests/desktop_restore_fixture.py). Cases 0–32 exercise options, fresh disks, media hashes and stage selection. Cases 33–41 inspect the launch arguments and 42–45 check the [guest media probe](../tests/desktop_restore.py) and controller reports. Case 46 rejects combining this test with the separate Core KVM mode. Revision 2 accepts a single Desktop USB image in case 8. Output 0 means refusal, 1 the single Desktop path and 2 the ordinary Core path. The fixture does not perform an installation. Exercise the ISO in QEMU separately.

[os.install.desktop-kernel.v1](install-desktop-kernel.blastospec) uses the [kernel fixture](../tests/desktop_kernel_fixture.py) to check the six-stage runner, QEMU disk and media commands. Values are 0 for refusal, 1 for a Desktop path and 2 for the original Core route. [os.install.desktop-kernel-menu.v1](install-desktop-kernel-menu.blastospec) uses the same fixture to check menu recognition and movement. It returns 1 for a matching menu or successful selection and 0 for refusal. No virtual machine starts in the fixture. Check both [real kernel tests](../RECOVERY.md#installed-kernel-fallback) separately.

[os.install.desktop-recovery.v1](install-desktop-recovery.blastospec) uses the [test runner](../tests/install-vm.py) with a [disposable fixture](../tests/desktop_restore_fixture.py). Cases 0–32 exercise options, fresh disks, media hashes and stage selection. Cases 33–41 inspect the launch arguments and 42–45 check the [guest media probe](../tests/desktop_restore.py) and controller reports. Case 46 rejects combining this test with the separate Core KVM mode. Output 0 means refusal, 1 the single Desktop path and 2 the ordinary Core path. The fixture does not perform an installation. Exercise the ISO in QEMU separately.

[os.install.first-use.v1](install-first-use.blastospec) revision 1 checks the [test launcher](../tests/install-vm.py), media rechecks, Linux block counters, the report and installer preview, and guest command selection. Result 0 means refusal, 1 a console or shared path and 2 a Desktop path. The [fixture](../tests/first_use_fixture.py) uses temporary files, simulated counters and serial responses. Record a [real QEMU run](../INSTALL.md#check-cancellation-and-two-sign-ins) separately.

[os.install.usb.v1](install-usb.blastospec) revision 2 runs a [fixture](../tests/install_usb_fixture.py) using temporary files. Cases 0–8 check the real QEMU arguments for setup. Cases 9–14 check the ISO pair and checksums. Cases 34–35 require regular checksum files. Cases 15–21 check option combinations. Output 0 means refusal, 1 a USB test and 2 the default optical path. Cases 22–33 check the privileged [candidate filter](../installer/target.py). They return 0 for a refused source or the number of disks still visible. Only one target may proceed to the model, identity and whole-disk checks. See the [full VM test](../INSTALL.md#test-installation-from-virtual-usb).

[os.live.cpu-model.v1](live-cpu-model.blastospec) revision 1 exercises the [QEMU launcher](../scripts/vm), [boot test](../tests/boot.py) and [guest CPU checks](../tests/live_cpu.py). The [fixture](../tests/live_cpu_fixture.py) intercepts the emulator in cases 0–11. Cases 12–23 run the guest's field selection on synthetic records and test the host reader. Cases 24–35 check ordinary boot behavior and incompatible options. Outputs mean refusal (0), Nehalem or Cortex-A53 (1), EPYC or Neoverse N1 (2), the original `max` setting (3), two matching processors (4) or an unchanged guest script (5). Real [optical boots](../BUILD.md#test-an-emulated-cpu-model) are a separate check.

[os.live.kvm-timeout.v1](live-kvm-timeout.blastospec) revision 1 tests the [live boot diagnostic](../tests/boot.py). The [fixture](../tests/kvm_fixture.py) drives the real read loop with fixed bytes, a simulated monitor and a timeout on each start. Code 0 preserves the software test message. Codes 1–2 cover silence and unknown input, 3–11 identify serial milestones from firmware to session readiness, and 12–15 distinguish waiting for the monitor or VM exit with and without a guest check failure. Each timeout must terminate the test process. No timeout can confirm acceleration.

[os.live.kvm.v1](live-kvm.blastospec) revision 5 checks the native host preflight, isolated optical argument list, QEMU monitor replies and incompatible launch modes. The [runner](../tests/kvm_fixture.py) uses synthetic device metadata, an argument recorder and a local socket pair. Cases 46–63 verify the hosted workflow, including the exact privilege drop before running the fixed non-root command with the KVM device group. The tests never request actual group access. The added fixed Desktop command has its own checks below. Results 0, 1 and 2 mean refused, accepted for KVM and unchanged software emulation. The manual KVM route rechecks the ISO between optical and installation tests. Run [two native boots](../VM-HOST.md#verify-a-native-kvm-boot) before reporting live acceleration.

[os.install.desktop-kvm-config.v1](desktop-kvm-config.blastospec) revision 1 measures the [Desktop KVM test configuration](../tests/desktop_kvm_fixture.py). Cases 0–16 check the actual QEMU argument builder with process launch intercepted. Cases 17–39 check that conflicting requests stop before opening the monitor socket. Results 0, 1 and 2 mean refusal, an isolated accelerated launch and an ordinary software-emulated launch.

[os.install.desktop-kvm.v1](desktop-kvm.blastospec) revision 1 checks the [graphical KVM installation trial](../tests/install_kvm.py). Cases 0–12 cover stage order, failures, changed media and cleanup. Cases 13–25 feed the real monitor paths simulated QMP replies for setup, disk sign-in, repeat sign-in, restoration and the restored desktop. Cases 26–30 check fixed hosted commands and cases 31–37 run the manual dispatch script with a temporary builder. Cases 38–47 check the read-only device report in the installed guest. Restricted, missing and unknown states are valid observations. None of the four states establishes a nested boot. Result 1 indicates success and 0 indicates refusal or failure. The [hardware test](../VM-HOST.md#install-and-recover-desktop-with-kvm) still requires a matching Linux host.

[os.vm.package-audit.v1](guest-audit.blastospec) revision 1 checks the status of `dpkg --audit` before accepting an empty report. The [fixture](../tests/guest_audit_fixture.py) runs the serial commands from the ordinary and Windows installation tests, plus the audit statements from the APT, Docker, kernel, mirror, network and recovery scripts. Each of these eight paths receives the same four simulated responses on each target. A successful empty report gives 1. Findings, failure without output and failure with output each give 0. These checks never run a host package command.

[os.vm.nested-packages.v1](nested-packages.blastospec) revision 1 runs the [package shell script](../tests/nested-packages) with [controlled APT responses](../tests/nested_kvm_fixture.py) in a temporary directory. Cases 0–8 check the exact commands reached after a new installation plan, an upgrade, a removal, a missing emulator and failures of the simulation, installation, dependency check or audit. The first result is 1 only after the full sequence succeeds. A stopped sequence returns 0. No real package commands or privilege changes are used.

[os.vm.nested-kvm.v1](nested-kvm.blastospec) revision 1 checks the [nested trial](../VM-HOST.md#boot-desktop-inside-an-installed-desktop-with-kvm). The [fixture](../tests/nested_kvm_fixture.py) uses both CPU configurations. Cases 0–18 separate package setup from the offline disk restart. Cases 19–26 inspect the QEMU command and optical boot order. Cases 27–39 exercise the installation sequence, isolation between boots, ISO changes and cleanup. Cases 40–48 check the shell payload, responses from the inner boots and interruption. Cases 49–62 test manual dispatch and permission checks. Case 63 rejects a zero elapsed time. Output 1 means the measured step succeeded and 0 means the runner refused or stopped. Only a separate two-level boot can demonstrate nested acceleration.

[os.install.kvm.v1](install-kvm.blastospec) revision 1 checks the [offline installation runner](../tests/install_kvm.py) and its [fixture](../tests/install_kvm_fixture.py). Cases 0–15 exercise the real QEMU argument builder without starting QEMU. Cases 16–35 refuse other test modes, 36–47 verify stage order, failure handling, cleanup and checksums, and 48–51 exchange QMP commands over a local socket with a simulated guest. Cases 52–55 cover installation failure, changed media and both fixed hosted commands. Case 56 rejects a combined KVM and reduced-memory request before the device check. Results 0, 1 and 2 mean refusal, acceptance and the ordinary software-emulated path. To claim an accelerated installation, separately run [the five real guest stages](../VM-HOST.md#install-and-recover-core-with-kvm) on a matching Linux host with KVM access.

[os.live.signed-media.v1](live-signed-media.blastospec) checks the Debian shim and optical GRUB package selection, stage paths, byte comparisons and cache modes. [os.live.secure-boot.v1](live-secure-boot.blastospec) checks the isolated QEMU command, guest probe and serial evidence. The [host fixture](../tests/secure_live_fixture.py) returns 1 for a match and 0 for a refusal, mismatch or omitted probe. These examples use synthetic inputs. Only the [live trial](../BUILD.md#test-debian-boot-files-with-secure-boot) starts guests under enrolled firmware.

[os.live.usb-copy.v1](live-usb-copy.blastospec) checks the files and launch configuration in the [writable USB copy exercise](../tests/usb_copy.py). [os.live.usb-proof.v1](live-usb-proof.blastospec) checks the guest and monitor evidence. The [fixture](../tests/usb_copy_fixture.py) uses short serial records, QMP replies, small local copies, recorded launch arguments and simulated firmware files. The cases require an unchanged ISO and padded file, positive read counts, no write or discard attempts, a rejected preview and the complete live checks. The fixture returns 1 for accepted evidence or a matching launch configuration and 0 for refusal. Run the [two live boots](../BUILD.md#try-a-writable-usb-copy) separately. Neither result certifies hardware.

[os.live.enrolled-usb.v1](live-enrolled-usb.blastospec) checks the [writable Secure Boot trial](../BUILD.md#try-secure-boot-from-writable-usb-storage). The [fixture](../tests/secure_usb_fixture.py) checks serial evidence in cases 0–35, the isolated QEMU devices in 36–47 and the guest check and launcher options in 48–54. Cases 55–63 use two simulated starts on the same small disk and verify the ISO, padding, firmware and repeated refusal. Real QEMU trials use a 4 GiB temporary drive.

[os.live.enrolled-marker.v1](live-enrolled-marker.blastospec) checks the temporary GRUB search marker, the unchanged optical layout and the choice of medium. Its [six cases](../tests/secure_usb_fixture.py) simulate ISO creation and readback. The [USB trial](../BUILD.md#try-secure-boot-from-writable-usb-storage) checks the real image with Debian’s signed GRUB.

[os.live.removable.v1](live-removable.blastospec) checks the [QEMU launcher](../scripts/vm) with synthetic ISO paths and a temporary argument recorder. Cases 0–10 check USB and optical attachment, missing media, directories, symlinks and unsupported modes. Cases 11–22 check serial evidence. Revision 3 retains the carriage return handling from revision 2. Cases 23–35 check the optional USB controller selection and reject extra options or device paths. Cases 36–63 exercise the [controller observation](../tests/usb_path.py), out-of-order reports, changed drivers, mismatched PCI properties, link speeds and incompatible boot modes. The [host runner](../tests/removable_fixture.py) reports 0 for refusal or an absent probe, 1 for USB or a present probe and 2 for optical. Use [the guest exercise](../BUILD.md#boot-the-iso-from-emulated-usb-storage) for full boot coverage.

### Desktop input and sound

[os.live.video.v1](live-video.blastospec) checks the [VP8 display test](../tests/desktop_video.py) and bounded [guest transfer](../tests/desktop_devices_guest.py). The [fixture](../tests/desktop_video_fixture.py) simulates the encoder, serial channel and monitor with local input bytes. It does not start a browser. Run the [offline playback test](../BUILD.md#check-offline-video-playback-in-firefox) on each actual Desktop ISO.

[os.live.resize.v1](live-resize.blastospec) covers the optional display test. The [fixture](../tests/desktop_resize_fixture.py) never changes the host display. Cases 0–11 parse X11 output, 12–20 simulate changes and restoration, and 21–26 compare the requested size with the GTK root and QEMU framebuffer. Cases 27–37 require the desktop wallpaper on both sides, compare it with the initial frame when restoring the mode and check retries during redraw. Output 1 confirms the observation and 0 indicates a refusal. Case 19 checks cleanup after an input failure. Run the [guest test](../BUILD.md#test-desktop-input-and-sound) with `--resize` to verify actual display and USB behavior.

[os.live.devices.v1](live-devices.blastospec) covers the [QEMU wrapper](../scripts/vm) and the [input and stereo recording checks](../tests/desktop_devices.py). The [fixture](../tests/desktop_devices_fixture.py) records launcher arguments in a temporary tree for cases 0–7. Cases 8–19 exercise pointer bounds and button and key transitions. Cases 20–33 check stereo PCM waveforms, including silence, phase changes, missing channels and incomplete signals. Cases 34–40 exercise the actual [guest input check](../tests/desktop_devices_guest.py) as each letter arrives. Revision 2 adds cases 41–44 for fixed display selection and cases 45–63 for the primary EFI framebuffer, its permissions and the Xorg session. Use [the firmware display test](../BUILD.md#test-the-firmware-display) for a real boot. Output 0 means refusal, 1 means the device check passed and 2 means an ordinary Desktop boot with its usual input devices. Run the [full guest test](../tests/desktop-devices.py) separately to demonstrate actual interaction in QEMU.

### Fresh live filesystem

[os.live.clean.v1](live-clean.blastospec) exercises the [copy and reset code](../live/clean.py) and [machine identity check](../live/audit.py) using temporary trees and raw test bytes. The [cases](../tests/clean_fixture.py) cover retained files and modes, empty homes, network defaults, omitted state, invalid accounts, occupied outputs, read boundaries, stale build identities and tool versions. Revision 2 also checks the Desktop cache and the installed GTK dependencies. Revision 3 adds cases 45–49 for the installed LXQt URL helper, Firefox ESR, desktop entry tools, XDG utilities and a mismatched helper CPU. Revision 4 checks the authorization command and desktop directory helper. Revision 5 adds cases 54–57 for the Adwaita theme and the native GTK SVG loader. Revision 6 adds cases 58–63 for the native Xorg framebuffer driver and the exact EFI display access rule. The [live test](../tests/guest-check) renders the six activity icons and checks that they differ. Result 0 means the requested operation completed. Result 1 means refusal. Test the [real media](../BUILD.md#live-iso) separately to check boot and overlay behavior.

### Live source disk

[os.live.source.v1](live-source.blastospec) reads temporary QCOW2 images, checksums and package inventories for both CPUs. Result 0 requires the exact matching kernel ABI. Result 1 rejects a missing, changed, ambiguous or dependent source. These checks cover development inputs before media creation. Actual UEFI boots and overlay persistence are tested separately.

### Debian input signatures

The final three [upstream input cases](upstream-inputs.blastospec) run the refresh program with real `sqv` checks and miniature [synthetic package indexes](../tests/fixtures/inputs/). The fixture uses a disposable signing key. Only its public certificate and signed test files are included. A clean release under that test key must produce an exact candidate. A changed label or use of the Debian production keyring must leave no candidate. The normal command always uses Debian's keyring.

### Optional app setup

[os.apps.selection.v1](apps-selection.blastospec) measures the native Blasto decision for each product. Products 0 through 6 are Vibe, Pulse, Bots, Node, Command Center, Core and unknown. Choices 0 through 3 mean skip, create a link, install a matching package and unknown. Revision 2 adds choice 4 to install an app with its own trial signup link. Edition 0 is Core, 1 Desktop, 2 unknown. Bundle values are absent, amd64, arm64 and unknown. Output 0 through 8 means skip, exact service URL, exact package name, unknown product, Desktop required, unknown CPU, unknown action, unavailable package and wrong package CPU. Output 9 is the exact package name and plan URL. Output 10 means the product has no confirmed individual trial page. Revision 3 maps a direct Core request to output 11, the `stack-installer` Debian package.

Revision 2 includes two signed lists that match deliberately incomplete archives with readable control fields. The runner verifies the signatures and digests separately before checking refusal.

[os.apps.bundle.v1](apps-bundle.blastospec) runs the staging code with two data-only Debian packages built from [test fixtures](../tests/stack_fixture.py) for each target. Both the signed package list and individual detached signatures use test certificates. Only public test certificates and test signatures are in Git. Result 0 requires the exact file set after verification. Result 1 must leave no staged output or preserve the prior one. Never use test keys or these data-only packages in product media.

### Products during installation

[os.apps.development.v1](apps-development.blastospec) exercises [unsigned development](../tests/development_fixture.py) on both target CPUs. Results 0–5 mean rejection, staged digests, marked development catalog, compatible signed catalog, warning at build time and numeric root ownership. Results 6–13 mean warning in preview, approved download, offline skip, links only, saved handoff, service warning, signed review and refusal to launch services.

[os.apps.stack-action.v1](apps-stack-action.blastospec) runs the [native policy](../src/stack-action.blasto). Steps are setup, services, clients, an unsupported trial operation and unsigned development. Verification states are missing, verified and wrong CPU. Login modes are preview, review and owner. Consent values are none, explicit full stack, completed, unknown and explicit development approval. Results 0–9 mean offline, Core required, review, owner required, download Stack Installer, keep pending, run installer, download clients, too many choices and unknown action. Result 10 allows unsigned development downloads only. On the client step, consent 2 requires a saved Stack Installer result. A browser handoff without that result maps to consent 0.

[os.apps.metadata.v1](apps-metadata.blastospec) tests the [media builder and isolated QEMU options](../tests/metadata_fixture.py). Outputs 0–5 mean refusal, no metadata, verified pins, test pins with public test certificate, isolated adapter and refused VM command respectively.

[os.vm.product-outage.v1](product-outage.blastospec) runs the [VM argument parser](../tests/outage_fixture.py) with stand-ins for QEMU and the service. Output 0 refuses the combination, 1 selects terminal setup and 2 selects GTK. Both accepted paths require a new isolated Desktop disk, an owner, installation, first boot, offline recovery and restored boot. The [guest test](../APPS.md#test-an-unavailable-installer) separately checks the real requests, disk write and discard counters, retries and installed files.

[os.apps.setup-download.v1](apps-setup-download.blastospec) exercises the [live planner](../tests/delivery_fixture.py) with the native decision tools, temporary files, signed test packages and an empty APT database. Outputs 0–9 are refusal, skip, link, review, resolved Stack package set, catalog warning, no catalog, staged launcher, safe preflight error and later write error.

[os.apps.services.v1](apps-services.blastospec) tests the [owner handoff](../tests/service_fixture.py). It replaces external service execution and package changes with recorded calls. Outputs 0–10 mean refusal, cancellation, service failure, initial success, resume, user command, installed, absent, selective download, no client needed and restricted APT plan. Results 11 and 12 use real APT and dpkg in a temporary unprivileged database for one or two local archives. Revision 2 checks installed package metadata with a temporary dpkg database in cases 42–51. A product build conflict must stop before provisioning or resuming downloads. Revision 3 checks that the selected apps wait for a saved result. A successful run with a fixture cannot qualify a commercial service.

[os.apps.saved-result.v1](apps-saved-result.blastospec) exercises the same handoff in cases 52–71 with a separate set of 20 scenarios. It reuses the service results, including refusal (0). Results 13 and 14 leave a new selection or a retry pending without a saved installation. Results 15 and 16 check the silent owner command and its failures. Results 17 and 18 cover a restored result and an explicit second attempt after signup. Results 19–22 cover separate consent to reuse an existing installation, recovery of a missing OS record, a result that disappears and an unavailable check before provisioning.


[os.apps.release.v1](apps-release.blastospec) exercises the [release reader](../release/product_release.py) on both CPU targets. The [fixture](../tests/product_release_fixture.py) creates temporary signing keys, signs local Debian packages and replaces external downloads. It checks the two signatures, package identity, architecture, size and error handling. Run the [published release check](../APPS.md#verify-a-published-debian-package) for a real package.

[os.apps.product-matrix.v1](apps-product-matrix.blastospec) measures the optional [Desktop check](../vm/product_matrix.py) with the [offline fixture](../tests/product_matrix_fixture.py). A rejection returns zero. A successful matrix counts the Stack Installer simulation and every nonempty client group. The isolated disk reader case returns one for the exact expected status data. Synthetic packages and a disposable filesystem exercise the real APT solver and guest reader without starting a service. See [Check every client combination](../APPS.md#check-every-client-combination).

[os.apps.feed.v1](apps-feed.blastospec) runs the [host builder and catalog reader](../tests/feed_fixture.py) with signed test archives. Scenarios 0–11 cover trust and packaging, 12–22 cover HTTPS address parsing and 23–41 check malformed catalogs. A verified delivery returns 1. Refusals return 0.

[os.apps.transfer.v1](apps-transfer.blastospec) measures requests, response handling, bytes checked before parsing and the selected subset. Revision 2 covers transfers in cases 0–17, the handoff in 18–22 and a missing, redirected, inert or writable CLI in 23–26. Results are 0 for refusal, 2 for the Stack and library set, 3 for two selected clients and 4 for a subset containing Core. Run [the loopback HTTPS check](../tests/check-product-feed.py) separately to verify curl, TLS and both architectures’ real test archives.

[os.apps.media.v1](apps-media.blastospec) revision 3 tests exclusion on both editions. The [runner](../tests/app_media_fixture.py) exercises staged products, legacy options, unexpected contents, Docker, encrypted home, wrong CPUs, changed paths and package records. Output 0 means an allowed product-free result and 1 means refusal. Previous private media inclusion is retired.

[os.apps.setup.v1](apps-setup.blastospec) exercises the privileged dispatcher, the two native policies, APT simulation and menu generation on both guest targets. The [runner](../tests/setup_fixture.py) uses temporary status files and data-only packages. Cases 0–8 cover skip, links, signup, individual and combined installs, unavailable products, Core, client terms and space. Cases 9–15 cover dependencies and damaged optional media. Cases 16–20 cover listing and restoring checkpoints, irrelevant choices and client trial terms. Cases 21–24 cover unknown input and console setup. Revision 2 adds cases 25–33 for early configuration of app and runtime pre-dependencies and malformed APT sequences. The runner unpacks and configures generated packages without maintainer scripts into a temporary, unprivileged dpkg database. It checks file contents and final package status. Revision 3 adds cases 34–42 for linked installs, individual and general signup links, mixed selections, unsupported plans, unavailable packages and disk space.

| Result | Meaning |
| --- | --- |
| 0–3 | Skip, refuse, create product links, create a general trial link |
| 4–6 | Accept one package, accept multiple packages and links, resolve the two offline libraries |
| 7–8 | List checkpoints, restore a checkpoint |
| 9 | Both pre-dependency and dependent successfully configured |
| 10 | Selected packages configured with the exact requested signup links |

The [installer tests](../APPS.md#tests) also exercise the real CLI and GTK controls. VM tests are still required for writes, package state and recovery.

## Local sign-in

[os.account.local.v1](account-local.blastospec) measures the shared [Blasto decision](../src/account-action.blasto) with counts and a text classification. The native tool receives no passwords. The [runner](../tests/owner_fixture.py) tests off-disk account configuration with substitute commands in temporary directories. Output 0 means refused, 1 a locked preview and 2 a password-protected local administrator. Cases 0–15 cover normal use, length, Unicode, controls, missing values and preview opt-in. Cases 16–22 cover unexpected fields, account state, console settings and failed password or group changes. The [installed VM drill](../INSTALL.md#reproduce-the-checks) uses real Debian account tools.

### Offline Docker package preparation

[os.docker.packages.v1](docker-packages.blastospec) exercises the [package exporter](../vm/docker_bundle.py). Cases 0–23 build small ext4 images and use synthetic release text, package entries and a simulated signature verdict. The runner reads the real files back through debugfs and measures the selected data. Results are refusal (0), stable (1), a newer security version (2) and a newer stable update (3). It checks both CPU names and leaves host packages alone.

[The integration test](../tests/check-docker-packages.py) separately checks the actual signed indexes, a changed InRelease, Debian control fields, full package archive readability and byte-for-byte agreement with the exported set. Follow the [build instructions](../CONTAINERS.md#offline-docker-packages).

## Debian kernel menu

[os.kernel.menu.v1](kernel-menu.blastospec) runs the [native policy](../src/kernel-action.blasto) and [menu writer](../recovery/bootmenu.py) against temporary Debian boot trees. The [fixture](../tests/kernel_fixture.py) substitutes an initramfs file list and uses the test user's ownership for its own files. Outputs mean refusal with an unchanged menu (0), only the older entry (1), both in newest-first order (2), only the newer entry (3), or a rejected or changed checkpoint manifest (4). Cases 0–9 exercise installation, updates and incomplete boot pairs. Cases 10–17 cover removal, CPU, version and hook validation. Cases 18–22 check atomic replacement, snapshot integrity and interrupted removals. Use the [installed-system exercise](../RECOVERY.md#installed-kernel-fallback) for real kernel packages, boot order and Btrfs recovery.

### Docker in setup

[os.docker.setup.v1](docker-setup.blastospec) tests the [native decision](../src/engine-choice.blasto) and [live package selection](../installer/engine_setup.py). The [runner](../tests/engine_setup_fixture.py) checks native policy results, builds temporary Debian package fixtures and runs the offline APT simulation on a test database. Cases include a separate trial link, Vibe plus Docker, a missing dependency and damaged inputs. Revision 2 adds cases 37–40 to refuse competing VM exercises before any disk is created. Revision 3 adds case 41 for independent commercial app startup tests. Output codes are skipped (0), offered for review (1), accepted (2) and refused (3). Run the [guest test](../CONTAINERS.md#choose-docker-in-setup) separately for installation and daemon access.

## Installed VM network tests

[os.install.tool-upgrade.v1](tool-upgrade.blastospec) checks the [offline upgrade test](../tests/tool_upgrade.py) and [guest checks](../tests/upgrade_guest.py). Cases 0–14 restrict test inputs and phases. Cases 15–35 check the proposed package version, CPU, release and checkpoint. Cases 36–49 exercise the read-only attachment and isolated emulator options. Cases 50–53 compare the installed file records. Output 1 accepts the check and 0 refuses it. The [five-boot exercise](../release/README.md#upgrade-a-previous-core-installation) also requires the prior ISO and a newer tools build.

[os.vm.online-upgrade.v1](online-upgrade.blastospec) uses the [guest test](../tests/online_upgrade.py) and the [manual runner](../tests/connected-core). Cases 0–4 require an explicit Core internet test with recovery. Cases 5–18 check the simulated APT actions, package, release versions and guest CPU. Cases 19–22 require a single verified checkpoint. Cases 23–29 run the manual wrapper with stand-ins for the build and VM. Output 1 accepts a check and 0 refuses it. Run the [full guest exercise](../INSTALL.md#upgrade-one-debian-package-and-roll-back) to verify a real package upgrade.

[os.vm.installed-ethernet.v1](installed-ethernet.blastospec) measures the [five-adapter test](../tests/installed_ethernet.py). The [fixture](../tests/installed_ethernet_fixture.py) checks QEMU arguments, synthetic lease observations and the guest script sent by the runner. The results are 0 for rejection or incomplete data, 1 for a launch with no interfaces, 2 for the first network set and 3 for the replacements. Run the [installed VM trial](../INSTALL.md#check-five-ethernet-adapters-after-restore) separately on each CPU and edition.

[os.vm.installed-network.v1](installed-network.blastospec) runs the [network selector](../tests/guest_network.py) and inspects the actual [QEMU arguments](../tests/install-vm.py) with a stand-in process. Cases 0–10 cover normal, restricted and internet modes across the installation and recovery cycle. Cases 11–16 reject unsupported options and phases. Cases 17–19 check that the launcher keeps the live ISO, disk replacement and kernel fixture paths disconnected. Results 0 through 3 mean no network adapter, restricted DHCP, user networking with outbound access and refusal. Revision 2 adds cases 20–28 for the private Debian mirror. Output 4 allows the fixed mirror reader on the restricted installation test network. Setup and recovery stay offline. Revision 3 covers the [manual hosted check](../tests/connected-core) in cases 29–37. Test commands stand in for the real build and guest. This verifies the branch, event, architecture, fresh paths and error handling without connecting a VM. Revision 4 adds cases 38–47 for simulated Wi-Fi, including all four phases with no QEMU network interface. [Real guest tests](../INSTALL.md#test-the-installed-network) must verify connectivity independently.

[os.vm.virtual-wifi.v1](virtual-wifi.blastospec) verifies the [guest test](../tests/virtual_wifi.py) with [synthetic observations](../tests/virtual_wifi_fixture.py). Cases 0–7 require a clean, offline QEMU owner install. Cases 8–12 require two distinct simulated radios. Cases 13–22 check the active NetworkManager access point, network name, radio address, mode and WPA2 capabilities. Revision 2 adds cases 23–35 for NetworkManager, rfkill and adviser agreement, 36–48 for simulated switch ownership and recovery from failed toggles, and 49–50 for the installed and restored console checks. Case 51 checks that a failure just before switching power off cannot trigger a power-on command. Output 1 accepts the observation and 0 refuses it. These checks never load a driver or probe local networks. The [VM exercise](../INSTALL.md#test-simulated-wi-fi) tests actual connections between simulated radios.


### Isolated Debian archive

[os.vm.debian-mirror.v1](debian-mirror.blastospec) tests [archive preparation](../tests/guest_mirror.py) and the [reader](../tests/mirror_http.py). The [fixture](../tests/mirror_fixture.py) substitutes the signature verifier on generated documents. Cases 0–17 cover admission of the three suites and one package. Cases 18–27 cover the exact file list and responses. Outputs 0–4 mean rejected preparation, ready, rejected request, delivered package and delivered metadata. Test the real signatures with the [installed guest procedure](../INSTALL.md#test-a-local-debian-mirror).

### First checkpoint and startup

[os.install.enrolled-media.v1](install-enrolled-media.blastospec) revision 1 uses a [small archive fixture](../tests/secure_stage_fixture.py) with synthetic program bytes. It exercises the extra archive, live GRUB command changes and disk loader selection. [os.install.secure-boot.v1](install-secure-boot.blastospec) revision 2 uses [captured launch commands and example transcripts](../tests/secure_install_fixture.py) to check boot order, isolation, the guest probe and evidence from all five starts. [os.install.enrolled-session.v1](install-enrolled-session.blastospec) revision 1 uses the [Common Apps sign-in checks](../tests/common_guest.py) to verify that rollback keeps the welcome window closed and that the user can open it manually. Each returns 1 for a match and 0 for refusal or mismatch. Run the [installation trial](../BUILD.md#install-and-restore-with-enrolled-firmware) to observe actual firmware and disk behavior.

[os.install.debian-efi.v1](install-debian-efi.blastospec) revision 1 checks the [disk programs](../installer/debian_efi.py) for the isolated installation test. The [fixture](../tests/debian_efi_fixture.py) substitutes its own firmware values and known program bytes in a temporary folder. It checks both CPU choices, missing or changed files, firmware setup mode, kernel lockdown, isolation, Windows and single-file repair refusals. A pass does not establish trust in a firmware implementation or any download.

[os.install.activation.v1](install-activation.blastospec) measures the [installer](../installer/install.py) and [shared file publisher](../installer/efi_file.py). The [runner](../tests/activation_fixture.py) uses ordinary temporary files, the native Blasto snapshot policy and simulated mount, device and Btrfs calls. Cases 0–11 cover the space boundary, boot preparation, snapshot identity, package consistency, verification and system flush. Cases 12–19 cover device changes, the EFI mount, empty or truncated files, an existing loader and failed flushes. Revision 2 adds cases 20–23 for the dedicated Windows chooser and automatic partition expansion guards on both the running and saved roots. Revision 3 adds cases 24–40 for the Debian EFI trial. Output 0 means no new EFI file, 1 a complete install, 2 a preserved existing file and 3 an error after publication. Output 4 means only the configuration is present. Output 5 means the configuration and GRUB are present. In both cases the firmware entry point remains absent. A failed setup requires inspection even when the loader is visible. The [interruption test](../tests/interrupted-install.py) uses disposable Core VMs.

### Windows dual boot

[os.windows.vm-host.v1](windows-vm-host.blastospec) measures two independent checks. Cases 0–29 pass simulated computer identities to the [Windows host checks](../windows/WindowsStorage.cs). Result 1 passes those conditions. Cases 30–51 simulate VM detection and live mounts, including a removable USB device. Result 2 reaches the start of disk discovery in the [live fixture](../tests/windows_live_fixture.py). Result 0 stops before disk selection. Neither check authorizes a write. The native Windows test reads the same two properties and reports only the classification, then exercises the disk provider on a temporary file.

[os.windows.prepare.v1](windows-setup.blastospec) revision 4 requires a recognized guest before a system disk can be selected. Case 59 removes that observation from otherwise valid host conditions. Other host examples supply the required guest observation.

Revision 3 extends the [AnyCPU planner tests](../tests/windows/Probe.cs) with the wizard's machine code table. Cases 51–56 check both native 64-bit machine codes, 32-bit Intel and ARM codes and the lower and upper bounds. Cases 57–58 read the same C# layout on a detached QEMU VHDX with the [Linux reader](../tests/windows_live_fixture.py) on the matching and opposite media CPUs. Only a matching supported CPU returns 6. Refusal before disk changes returns 0. The existing host and partition decisions still apply.

[os.build.windows-arm-dispatch.v1](windows-arm-dispatch.blastospec) uses the [workflow reader](../tests/arm_dispatch_fixture.py) with the same event, ref, CPU and mode numbers as the ARM64 dispatch checks, including mode 8 for device discovery. One selects the [ARM64 Windows test](../WINDOWS.md#test-the-wizard-on-windows-11-arm64) and zero skips it. A selected job still needs a successful run on the requested machine.

[os.windows.kit.v1](windows-kit.blastospec) revision 3 tests a real compiled EXE, its media resource, the dedicated live policy, ZIP readback and build options. The [fixture](../tests/windows_kit_fixture.py) replaces the large guest and ISO inspection with temporary files. It never launches the wizard. Output 0 means refusal, 1 a valid live installer, 2 a matching Windows pair, 3 a verified ZIP and 4 a conflicting build request stopped before fetching anything. Cases 31–32 stage both editions of the dedicated Windows installer. Cases 33–35 reject incomplete or mixed owner guides. Cases 36–38 check the same file and architecture rules in the dedicated Windows media. The [one-command build](../WINDOWS.md#build-one-windows-kit) exercises the real media separately.

[os.windows.action.v1](windows-action.blastospec) revision 1 exercises [the native gate](../src/windows-action.blasto) on both architectures. The [trusted runner](../tests/specs.py) supplies the layout, edition, reserved MiB, validation state and consent. Results 0–3 cancel or refuse. Result 4 permits review, 5 needs confirmation, 6 permits a read of both partitions and 7 permits installation in the empty pair. Result 8 permits a new boot option after the checkpoint and loader. Result 9 rejects an unknown state. No result grants permission to write a partition table.

[os.windows.reserved-bytes.v1](windows-reserved-bytes.blastospec) exercises the [detached test file reader](../tests/windows/InspectVhdx.py) with [QEMU VHDX fixtures](../tests/reserved_bytes_fixture.py). Output 0 means refusal. Outputs 1 and 2 report unallocated and explicit zero ranges separately. Output 3 includes actual payload bytes checked for zero. These host tests cover the first and last byte of an allocation, the sector bitmap slot, damaged mappings, invalid bounds and partial blocks. Revision 2 adds cases 22–40 for two Windows shrink layouts, the backup NTFS sector and stale bytes at shared boundaries. The native Windows jobs test both placements on disposable VHDX files. The live ISO still checks every byte through Linux on the actual target before either format.

[os.windows.mbr.v1](windows-mbr.blastospec) revision 1 calls the live GPT reader on sparse disks with the two protective lengths, incorrect counts, damaged tables and hybrid MBRs. Output 1 means the inspected layout is valid and 0 means the reader refused it.

[os.windows.boot-choice.v1](windows-boot-choice.blastospec) uses the [firmware fixture](../tests/windows_live_fixture.py) and the same Windows and Linux disk plan as the installer. It tests changes before, between and after the two UEFI writes. Output 0 means refusal before a write, 1 successful registration, 2 a stopped attempt with the original order intact, 3 a different confirmation phrase and 4 detection of a late change without another write. The tests use private copies of firmware records. They cannot demonstrate recovery from a physical power loss.

[os.windows.ntfs.v1](windows-ntfs.blastospec) revision 1 verifies the [live volume checks](../installer/windows_disk.py) on a [temporary sparse disk](../tests/windows_ntfs_fixture.py). Result 0 refuses the volume. Results 1 and 2 accept matching boot records with the original or a changed partition code. Result 3 keeps the Windows code but changes the Linux confirmation when a matching pair changes. Result 4 stops a previously reviewed installation after that change.

[os.windows.live.v1](windows-live.blastospec) revision 5 also requires a matching NTFS extent and backup for the planner disk. It measures the [handoff](../tests/windows_live_fixture.py). Cases 0–19 use the Windows planner and sparse GPT structures. Cases 20–37 exercise EFI records and the boot menu. Cases 38–44 check confirmation and byte ranges. Cases 45–54 inspect the actual loop configuration passed to simulated kernel calls. Cases 55–57 check the Debian growroot opt-out. Case 58 checks the full-width protective MBR used by Windows with the C# planner's installation code. Cases 59–63 run the desktop sign-in and screen capture code with a simulated QEMU monitor. Result 0 means refusal or monitor failure. Results 1 and 2 distinguish matching and mismatched handoff codes. Results 3 and 4 distinguish registration from preservation after a late change, 5 marks a valid menu, 6 a complete phrase, 7 a successful storage check, 8 a bounded mapping and 9 a completed desktop check.

[os.windows.interruption.v1](windows-interruption.blastospec) revision 1 exercises [the interruption checks](../tests/windows_power_fixture.py). Cases 0–16 check installer progress on Core and Desktop. Cases 17–34 test the QEMU write counter, timeout and pause. Cases 35–51 check entire disk maps, changed sectors, protected images and fresh observation layers. Cases 52–55 require an isolated Desktop test. Cases 56–63 call the VM runner with simulated firmware and guest stages, including a normal installation. Result 1 means that all checks for the scenario passed. Result 0 means refusal or a failed preservation check.

The [VM exercise](../WINDOWS.md#reproduce-the-offline-vm-exercise) checks real disk writes, boot choices and Btrfs restoration on a generated disk. Its EFI sample program cannot establish Windows compatibility.

### EFI recovery

`os.recovery.efi.v1` revision 1 covers the native decision, menu, root and FAT
pairing, fallback directory contents and publication without replacement.
Scenarios 0–8 exercise the policy, 9–15 and 28–29 use unexpected EFI layouts,
16–24 and 30–31 change system metadata, and 25–27 exercise file publication.
Outputs 0–8 are confirm, add, cancel, refuse, preserve, unknown CPU, wrong CPU,
unknown disk and unexpected files. Outputs 9–12 are invalid system, complete
copy, existing file preserved and failed copy cleaned up. Run the separate
`--efi-repair` drill before claiming firmware boot coverage.

### Installed resource measurements

[os.resources.memory-stalls.v1](resources-memory-stalls.blastospec) tests readings from both ends of the [memory workload](../BUILD.md#measure-core-recovery-under-memory-load). The [observer](../tests/core_pressure_fixture.py) passes them through the guest log parser and ten-row CSV writer. Results distinguish refusal (0), an ordinary reading (1) and a preserved one-microsecond difference from the kernel's separate rounding (2). The absolute full total cannot exceed the some total at either endpoint.

[os.resources.pressure-kvm.v1](resources-pressure-kvm.blastospec) revision 1 checks the optional [accelerated workload](../BUILD.md#repeat-the-core-workload-with-kvm). The [fixture](../tests/pressure_kvm_fixture.py) exercises the manual workflow entry, guest guards, checkpoint selection, login and audit, hosted runner permissions and QEMU monitor replies. It uses real empty QCOW2 overlays and simulated guests to check that the runner releases a separate report only after ten restores. A failed last login or modified media invalidates the entire run. Result 1 means the check succeeded and 0 means the request was refused or failed. A live run needs a matching KVM host.

[os.resources.core-pressure.v1](resources-core-pressure.blastospec) revision 2 checks the [workload parser and report](../tests/core_pressure.py) and [one-boot edit](../tests/measure-core-pressure.py). The [fixture](../tests/core_pressure_fixture.py) runs the native [budget tool](../src/budget.blasto). Cases 0–1 cover pair order and CPU choice, 2–39 cover the observed policy, counters, checkpoint and completion, and 40–59 verify complete reports. Cases 60–63 cover the packaged test and virtual boot menu. Results are refusal (0), valid plan or guest payload (1), one reading within the memory limit (2), a memory miss (3), a complete report (4) or a successful temporary edit (5). The [ten real starts and restores](../BUILD.md#measure-core-recovery-under-memory-load) are separate from the fixtures.

[os.resources.workload.v1](resources-workload.blastospec) checks the [test VM launcher](../tests/install-vm.py) and [workload readings](../tests/reduced_memory.py). The [fixture](../tests/reduced_memory_fixture.py) intercepts process creation in cases 0–15 and supplies synthetic observations for cases 16–46. Outputs mean refusal (0), 512, 1024 or 2560 MiB configured (1–3), a Core or Desktop reading (4–5), recorded swap use (6) or a complete two-start report (7). Run the [installed test](../tests/measure-installed.py) with `--reduced-memory` to exercise real guests.

[os.resources.comparison.v1](resources-comparison.blastospec) validates the [comparison table](../tests/compare_installed.py) against synthetic readings. It requires five unique cold starts for each OS, CPU family and profile. The native budget tool checks individual Blasto OS boots in KiB before calculating the total within target. The table includes exact median memory because values on either side of the limit can round to the same MiB figure. Outcome 0 rejects a malformed or incomplete comparison, 1 covers a complete comparison within the targets and 2 retains an above-target sample in the report.

[os.resources.qemu-samples.v1](resources-qemu-samples.blastospec) checks the [numbered QEMU mode](../BUILD.md#save-five-numbered-qemu-records). The [fixture](../tests/qemu_samples_fixture.py) supplies synthetic serial data to the [reader](../tests/qemu_samples.py), which calls the same host summary and native budget program as the manual measurements. Cases 39–43 run the reporting path with temporary files and simulated launches. Cases 44–49 feed a pipe into the measurement code to exercise the final wait, including the [VirtIO GPU warning](vm-desktop-poweroff.blastospec) during Desktop shutdown. Output 0 means refusal, 1 a complete report within both goals and 2 a complete report that includes a missed goal. These examples do not measure resource use.

[os.resources.host-samples.v1](resources-host-samples.blastospec) uses the [collector](../tests/installed-sample), [reader](../tests/host_samples.py) and a [disposable fixture](../tests/host_samples_fixture.py). Scenarios 0–31 provide temporary system files and substitute tools for the collector. Scenarios 32–63 exercise the summary, including a native Blasto budget check on the target. Output 0 means refusal, 1 a complete sample and 2 a five-start summary. Simulated system labels cannot qualify a machine. Use the [manual procedure](../BUILD.md#measure-a-single-machine) on the named host.

[os.resources.installed.v1](resources-installed.blastospec) checks the [report parser](../tests/installed_metrics.py) using a native Blasto budget reading on each target and controlled counter records. Cases 0–4 retain valid samples, including results above target. Cases 5–17 and 21–25 check guest identity, invalid counters, ambiguous rows, missing measurements and unrelated console text. Cases 18–20 require exactly five readings and verify the reported range and median. Outputs 0–5 mean refused, within target, above the memory target, above the disk target, above both and a complete summary. Revision 2 adds cases 26–36 for stock Debian 13 and rejects mixed sources. Result 6 means a valid Debian reference reading without a Blasto budget decision. Actual measurements require [cold boots of a Btrfs installation](../BUILD.md#measure-an-installed-btrfs-guest).

### Offline browser handoff

[os.apps.browser.v1](apps-browser.blastospec) tests the native product URL and actual menu entry through the [browser test](../tests/trial_browser.py). Cases 0–3 select a single trial page. Cases 4–11 reject unsupported plans or guest configurations. Cases 12–19 refuse an unexpected interface, choice or command. Revision 2 adds cases 20–22 for a combined fixture install and product trial link. Revision 3 rejects the Debian mirror network in case 23. Cases 24–29 reject an empty, incorrect, altered or absent address and a background browser. Outputs 0–3 mean refusal, product link, general signup link and install with product link. The host runner never opens a browser. The [guest test](../APPS.md#verify-the-installed-browser) opens the menu entry and requires the exact URL in the active Firefox address bar.

### Public signup check

[os.apps.public-signup.v1](apps-public-signup.blastospec) measures native trial links against [local responses](../tests/trial_service_fixture.py). It exercises changed or missing defaults, a fallback catalog, extra and missing plans, ambiguous responses, service outages, unexpected destinations and page changes. Result 0 is an incomplete check, 1 reports the supplied default, 2 flags a fallback catalog and 3 records that the service supplied no default. The [separate public test](../APPS.md#check-public-trial-pages) is read-only and opt-in. No result can confer eligibility.

### Private desktop applications

[os.apps.qualification.v1](apps-qualification.blastospec) exercises the [offline product checks](../tests/qualify_products.py) using the native selector, generated menu entries and temporary package and window records. Cases 0–3 cover single, mixed and full selections. Cases 4–14 reject invalid or incompatible requests. Cases 15–24 check missing, unexpected or ambiguous packages and signup links. Cases 25–28 distinguish a new stable product window from old, unrelated and closed windows. Outputs 0–4 mean refusal, a single app with a plan, multiple apps with plans, general signup only and a matching stable window. Use the [private VM exercise](../APPS.md#check-private-product-installers) to test real application startup.

### Abrupt package update interruption

[os.recovery.update-interruption.v1](recovery-update-interruption.blastospec) exercises the [power test controls](../tests/power_update.py). Cases 0–12 feed temporary console records and process states to the host logic. Cases 13–18 check the evidence after a restore. Outputs 0–2 mean refusal, confirmed abrupt VM termination and evidence for both package versions. The examples are host checks. Use the [separate VM test](../tests/interrupt-update.py) on each CPU for Btrfs, APT and real boot coverage.

Revision 2 of [os.recovery.update-interruption.v1](recovery-update-interruption.blastospec) adds cases 19–25. Require the measured low-space refusal before the retry. The offline guest compares package state and the read-only subvolume list while the temporary reservation is in place.

Revision 3 adds cases 26–30. Require separate lines for the refusal, retry and durable write. The disposable package signals the last one through the guest kernel console so the test can stop the VM while the package script is still running.

### Power loss during a restore

[os.recovery.restore-interruption.v1](recovery-restore-interruption.blastospec) tests the [host controls](../tests/restore_interruption.py) and [guest inspection](../tests/restore_interruption_guest.py). The [fixture](../tests/restore_interruption_fixture.py) exercises observed interruption boundaries and emulator exits for cases 0–20. Cases 21–26 verify attachment of a separate test disk. Cases 27–38 exercise both root trees, home and boot markers in temporary directories with simulated Btrfs metadata. Cases 39–41 check nested terminal line endings. Results 1 and 2 indicate an original or restored root respectively. For attachment tests they indicate writable or read-only access. A 0 indicates refusal. Only the [separate VM exercise](../tests/interrupt-restore.py) stops a real guest and checks an installed filesystem.

### Home storage packages

[os.install.home-packages.v1](install-home-packages.blastospec) tests the [build host selector](../vm/home_bundle.py) with signed-index decisions supplied by a [fixture](../tests/home_bundle_fixture.py). Cases 0–24 use real data-only Debian archives and exercise CPU, Debian epochs, complete payloads, copies, index errors, destination handling and repeat cache verification. Output 1 requires all three archives, their expected control versions and a matching inventory. Output 0 means the bundle was refused. Verify the real signed Debian index with [the separate build commands](../BUILD.md#encrypted-storage-packages).

### Encrypted home setup

[os.install.encrypted-home.v1](install-encrypted-home.blastospec) exercises [native storage choices](../src/home-action.blasto) through a [setup fixture](../tests/home_setup_fixture.py). Cases 0–43 cover disk limits, opt-in account mode, distinct passphrases, package integrity, confirmation and credential transport. Result 0 refuses the request, 1 previews a layout, 2 accepts the owner plan, 3 approves the verified payload and 4 confirms explicit consent or delivery to the formatter through standard input. No secret is an input to the native policy.

### Encrypted home recovery

[os.recovery.encrypted-home.v1](recovery-encrypted-home.blastospec) checks the [recovery fixture](../tests/home_recovery_fixture.py) against the checkpoint configuration, locked partition, temporary mapping and running system. Cases 0–42 cover both layouts, changed files, ambiguous or mismatched kernel device mappings and incompatible VM tests. Result 0 refuses the operation, 1 accepts the original layout, 2 accepts protected configuration, 3 verifies a matching locked partition, 4 confirms the temporary mapping was closed and 5 accepts the active home mount or a compatible test request. [Guest checks](../tests/encrypted_home.py) independently verify a real LUKS2 volume and the mount after boot and recovery.

### Debian source review

[os.release.sources.v1](release-sources.blastospec) tests the [inventory and source index reader](../release/source_review.py). The [fixture](../tests/source_review_fixture.py) supplies synthetic release fields, compressed indexes and temporary disk and CLI inventories. Cases 0–4 exercise exact, duplicate, security, missing and local versions. Cases 5–22 check provenance, dates, lengths, hashes and records. Cases 23–44 cover incomplete inventories and source descriptions, archive paths, output preservation and container identity. Case 32 requires the Debian keyring and a successful signed fixture check before measuring the real verifier's rejection of an unsigned release. A missing verifier stops the test. Result 0 is a refused review, 1 is an indexed set with local sources identified and 2 is a report that still needs an exact Debian version. The [online exercise](../release/INVENTORY.md#match-debian-sources) verifies real Debian signatures separately.

### Debian binary review

[os.release.binaries.v1](release-binaries.blastospec) revision 1 checks the [binary and source index reader](../release/binary_review.py). The [fixture](../tests/binary_review_fixture.py) uses small Debian indexes and temporary inventories. Cases 0–21 exercise exact names, versions, source relationships, architectures, suite conflicts, sizes and digests. Cases 22–36 and 46–48 check early boot inputs, the local tool exception, duplicate records and shared architecture-independent packages. Cases 37–45 and 49 cover index integrity, a folded source field and a source-only run. Case 50 accepts a matching `Built-Using` field. Result 0 means refusal, 1 means all requested records matched, 2 preserves unresolved versions and 3 confirms that the optional binary check was omitted. These are test outcomes. The [real six-inventory exercise](../release/INVENTORY.md#december-26-preview-check) checks signed releases outside the fixture.

### Debian startup files

[os.release.dual-installer.v1](release-dual-installer.blastospec) revision 1 checks the [Windows kit ISO comparison](../release/INVENTORY.md#check-dedicated-dual-boot-media). The [runner](../tests/dual_installer_fixture.py) stages both installers and compares real program files in disposable live archives. Cases 0–21 cover the two editions, mixed media, altered files, permissions and the target CPU. Cases 22–25 check local build inputs and keep the standard target independent. The fixture supplies package metadata and substitutes the ISO extraction step. Use the separate kit and boot trials for actual media.

[os.release.installer-files.v1](release-installer-files.blastospec) revision 1 covers the optional [installer comparison](../release/installer_files.py). The [runner](../tests/installer_files_fixture.py) stages real Core and Desktop installer files and compiled programs in a small test archive. It exercises changed setup scripts, privilege settings, native tools, file types and unexpected paths with test indexes and simulated ISO extraction. Check [the exact build inputs and actual media](../release/INVENTORY.md#compare-the-staged-installer) separately.

[os.release.uefi-rebuild.v1](release-uefi-rebuild.blastospec) revision 1 covers the optional [GRUB rebuild](../release/boot_loader.py) during boot file review. The [fixture](../tests/uefi_rebuild_fixture.py) uses the same package and filesystem cases as the startup check with a disposable GRUB package, test indexes, a simulated GRUB builder and simulated ISO extraction. It checks the exact argument list, menu input, package identity and complete UEFI file comparison. Rebuild from [real signed package records](../release/INVENTORY.md#rebuild-the-uefi-boot-program) for each release.

[os.release.boot-inputs.v1](release-boot-inputs.blastospec) revision 1 checks [the offline review](../release/boot_inputs.py) for the live kernel, BusyBox and early modules. The [fixture](../tests/boot_inputs_fixture.py) creates disposable Debian archives, an ext4 root, a package database, a compressed newc archive and XZ modules. It substitutes the signed index results and the initial ISO extraction. Other suites cover those inputs. Output counts verified Debian files. Zero means no report was published.

### Debian package notices

[os.release.common-licenses.v1](release-common-licenses.blastospec) revision 1 checks the [offline comparison](../release/common_licenses.py). The [fixture](../tests/common_licenses_fixture.py) supplies simulated index results and substitutes an ext4 file for ISO extraction. It uses real Debian packages built from sample files, dpkg queries, temporary filesystems and CLI copies. It also feeds malformed tar entries directly to the reader. The result is the number of verified names or zero on refusal. Run the [full check](../release/INVENTORY.md#check-common-license-files) on the release media and signed indexes separately.

[os.release.license-references.v1](release-license-references.blastospec) revision 1 measures the optional [notice scan](../release/license_references.py). The [fixture](../tests/license_references_fixture.py) checks the original byte offsets, the per-image mapping, inventory digests and output publication with a temporary Debian package. A result of 0 means refusal, 1 no mentions, 2 a regular text, 3 an alias, 4 an unlisted filename, 5 a directory and 6 a mention needing inspection. A result of 7 means the fixture verified multiple occurrences and 8 means it checked the combined report or the default without the option. Check the [actual notices](../release/INVENTORY.md#check-references-in-package-notices) separately.

[os.release.notices.v1](release-notices.blastospec) revision 2 checks the [Debian copyright comparison](../release/notice_review.py). The [fixture](../tests/notice_review_fixture.py) builds small real packages with `dpkg-deb` and uses temporary inventories. It substitutes local indexes and transfers. Cases 0–11 cover direct files and shared directories. Cases 12–23 cover package control fields, paths, versions and sizes. Cases 24–44 cover cache behavior, notice integrity, offline replay, availability of the signed indexes, disjoint installation scopes and output preservation. Cases 45–48 exercise the eight-package chain limit and a scaled notice size limit. Cases 49–63 check optional [review groups](../release/notice_groups.py), including linked sources, two editions, different versions of one source and the offline replay. A refusal returns zero. A successful test counts the Debian references in its report. The [six-inventory test](../release/INVENTORY.md#comparing-the-actual-debian-package-notices) uses actual signed releases.

### Blasto guest package sources

[os.build.arm-dispatch.v1](arm-dispatch.blastospec) revision 1 checks how the [manual CI workflow](../.github/workflows/ci.yml) selects the native compiler check and guest tests. The [fixture](../tests/arm_dispatch_fixture.py) reads the actual conditions. It checks the native disk conversion command and all seven ARM guest steps independently of the job condition. It never starts a job or runs shell commands.

- Event 0 means a manual run, 1 a push and 2 a pull request.
- Ref 0 means main, 1 another branch, 2 a tag and 3 a pull request merge ref. CPU 0 is amd64 and 1 is arm64.
- Modes 0–7 follow the workflow choices in order from `simulate` to `nested-kvm`.
- Results 0–3 mean no native or guest job, refusal of the selection, native tools alone, or a guest selection on the x86-64 runner. Result 4 selects the native ARM64 build and two emulated boots. Results 5–8 add Core, pressure, Desktop or nested KVM tests, respectively. A selected step still needs an actual successful run.

[os.build.arm-kvm-hosts.v1](arm-kvm-hosts.blastospec) revision 1 covers the separate [`kvm-hosts` selection](../VM-HOST.md#find-an-arm64-runner-with-a-kvm-device). It uses the same event, ref, CPU and route numbers. Route 9 selects only the three fixed ARM64 Linux runner images. The fixture checks the matrix, independent failures, checkout and preflight command. It cannot establish that any runner has a KVM device.

[os.build.native-arm.v1](native-arm.blastospec) revision 4 tests the [ARM64 host checks](../tests/arm_host.py) with [temporary files](../tests/arm_host_fixture.py). Cases 41–58 remove the generated Rust or the ARM64 executable for each of nine additional tools. Zero means refused and one means ready to run. The fixture never launches a synthetic executable.

[os.build.native-execution.v1](native-execution.blastospec) revision 1 tests how the runner counts direct launches. A test event must name the full path to a required binary under the build output directory. Passing that path to a shell or to QEMU does not count. The tests cover the architecture, directory, event, path representation, multiple programs and separate operations. Zero means incomplete and one means every required command was observed. The [manual ARM64 test](../VM-HOST.md#arm64-on-github) also requires independently matched compiler output, real ARM64 programs and all measured answers to pass.

[os.tools.read-only.v1](tools-read-only.blastospec) revision 1 runs the [installation preview](../src/install.blasto) and [recovery report](../src/recovery.blasto) on each target. The [runner](../tests/readonly_reports.py) selects only cancellation, unknown profiles and invalid or missing names for the preview. The recovery command reads free space and boot file availability. Results 0–4 cover a malformed report, cancellation, a profile prompt, an unverifiable disk and a complete recovery report. A complete report can still say that the available space or kernel inventory is unknown.

[os.release.guest-sources.v1](release-guest-sources.blastospec) revision 4 adds the Rust notice copier and pinned checksums to the required guest sources. It retains the firmware collector and its native policy. It exercises the [guest source checker](../release/guest_sources.py) with synthetic Git entries, small archives and both native packages. Outcome 0 refuses a mismatch, 1 verifies the deterministic source archive, and 2 verifies both packages, generated Rust and each native executable for both CPUs. The [full clean rebuild](../release/INVENTORY.md#reproduce-the-blasto-guest-tools) requires a trusted checkout with the host compilers.

### Debian source archive

[os.release.source-archive.v1](release-source-archive.blastospec) tests [source selection, collection and verification](../release/source_archive.py). The [fixture](../tests/source_archive_fixture.py) substitutes small reports and memory-backed transfers for authenticated index reads and network requests. Cases 0–12 check source names, versions, a shared file and archive paths. Cases 13–21 and 30 cover failed transfers, publication and cache state. The other cases verify exact file contents, manifests, offline replay, selection and cache reuse. Output is the number of distinct verified files. A refusal returns 0. The [real file exercise](../release/INVENTORY.md#preserve-debian-source-files) checks signed records and mirror availability separately.

### BlastoSpec coverage

[os.ci.blastospec-coverage.v1](blastospec-coverage.blastospec) runs the [coverage checker](../scripts/blastospec_coverage.py) on [temporary repositories](../tests/blastospec_coverage_fixture.py) that start from the shipped [enforcement settings](../blastospec.enforcement.json). Cases 0–8 cover routes, methods, path guards, mounted routes, commands and screens. Cases 9–15 cover missing specs and instruction files, deleted pointers and wildcards. Cases 16–21 cover the off, warn and required levels, repository variables and a missing settings file. Cases 22–26 cover invalid settings. Cases 27–32 cover consumed endpoints and missing sibling checkouts. Cases 33–35 keep endpoints that a spec only consumes from counting as provided. Cases 36–38 require complete command names. Cases 39–41 check each relative route under its own mounts, or under every mount when the code does not show which one applies. Cases 42–43 cover prefixes that contain parameters. Cases 44–46 tell apart screens that share a filename. Cases 47–48 keep the coverage check working without any spec when the spec pointer check is off or warns. Cases 49–51 ignore routes in TypeScript and Python comments, but not code after a string that contains a comment mark. Cases 52–54 run in GitHub Actions and require one JSON document on stdout, with the annotations on stderr. Cases 55–58 ignore commands in Blasto and Rust block comments, but not commands in help strings that contain comment marks. Results 0 and 1 pass, without and with warnings. Result 2 means invalid settings. Results 3, 4 and 5 mean that the coverage, spec pointer or cross-repository check blocked the change. The checker is a host script, so both CPU targets run the same program.
