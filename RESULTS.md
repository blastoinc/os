# Debian guest evidence

These results describe individual development builds. A QEMU pass applies to the guest and settings tested. See the [release plan](PLAN.md#work-remaining-for-the-first-release) for tests still needed in Parallels, VMware and Hyper-V and on physical machines.

[VM preview checksums](docs/PREVIEW-064.md#check-the-files) · [Previous checksums](#private-previews-with-vm-check) · [Installed size and memory](#installed-footprints-compared-with-debian) · [Live boot](#live-iso) · [Desktop and sound](#desktop-input-and-sound) · [Installing to disk](#virtual-disk-installation) · [Windows simulation](#windows-dual-boot-fixture) · [Common Apps](#common-apps-after-installation) · [Restoring an upgrade](#installed-upgrade-recovery)

## Private previews with 0.6.4-1

The [four-image record](docs/PREVIEW-064.md) includes installation times and hashes for both CPU targets. VM Check identified the VirtIO display driver on both live desktops. Each guest passed cancellation on an empty NVMe disk, two sign-ins and a Btrfs restore. The record also distinguishes the product package simulations from a real service installation.

## Initial guest tests

We ran the first tests below on **December 25, 2026 UTC** on a Linux x86-64 build host using QEMU 10.0.13 software emulation. Each guest in this table uses a private copy of an official Debian 13 generic image from [20261217-2695](https://cloud.debian.org/images/cloud/trixie/20261217-2695/). The [image pins](vm/images.sha512) and [signed repository metadata and package pins](vm/sources.sha256) identify the base. Optional profile packages also come from Debian's signed package indexes.

| Guest | amd64 | arm64 |
| --- | --- | --- |
| Machine and firmware | q35, OVMF | virt, AAVMF |
| Linux kernel | 6.12.122+deb13-amd64 | 6.12.122+deb13-arm64 |
| Core | 2 virtual CPUs, 1 GiB RAM | 2 virtual CPUs, 1 GiB RAM |
| Desktop and kernel tests | 2 virtual CPUs, 2 GiB RAM | 2 virtual CPUs, 2 GiB RAM |
| Core provisioning and offline reboot | Passed | Passed |
| Desktop session and local browser rendering | [Passed](evidence/amd64/desktop.png) | [Passed](evidence/arm64/desktop.png) |
| Previous kernel, one boot | 6.12.117+deb13-amd64 | 6.12.117+deb13-arm64 |
| Current kernel on the following boot | 6.12.122+deb13-amd64 | 6.12.122+deb13-arm64 |

## Live ISO

On December 25, 2026 UTC, both Core and Desktop passed two successive UEFI boots on each CPU in QEMU with 2 virtual CPUs and 2 GiB of RAM. Each test used one read-only optical drive, no guest hard disk and no network interface. See the [build and test instructions](BUILD.md#live-iso).

| Check | amd64 | arm64 |
| --- | --- | --- |
| Core console, native tools and overlay reset | Passed twice | Passed twice |
| Desktop panel, file manager, Openbox, GTK and overlay reset | Passed twice | Passed twice |

The live test checks the optical filesystem, read-only lower device and writable overlay, then writes a marker in the user's home. The next boot must start without the marker. The status tool reports temporary storage separately from installed disk usage. Browser rendering is checked on the offline Desktop disk.

The [live test](scripts/vm) runs both virtual CPUs on one QEMU TCG thread. Earlier concurrent runs saw an x86 timer stall and a separate ARM64 stall in AAVMF. On December 25, 2026 UTC, the ARM64 optical run stopped in firmware for more than five minutes before GRUB. After the launcher change, two fresh boots of the same Core ISO (`ef6fbc648097b935ce3232c0fbbaa9bd48ff1cc79cdc526b96170fc2bd4fdc08`) passed the offline console, media and overlay checks. The ISO checksum still matched after both boots.

These tests do not qualify Secure Boot, physical media or other hypervisors. Keep these development images local.

### Desktop power notices

On December 25, 2026 UTC, we tested the [VM power defaults](INSTALL.md#power-settings-during-sign-in) on new x86-64 and ARM64 QEMU Desktop builds. Neither virtual machine exposed a power supply or a lid. On both architectures the offline source boot and both subsequent live ISO boots started LXQt power management without writing its first-run key to the user's settings. The last configuration directory contained the VM defaults and idle monitoring remained enabled. Each live boot also rendered six distinct Common Apps activity icons.

The fixture tests cover machines with a battery, an AC adapter or a lid. A separate x86-64 Qt settings test checked precedence with existing user settings. Physical laptops and the required commercial hypervisors still need direct tests.

### Four emulated CPU models

The four [private preview ISOs with Common Apps](#private-previews-with-common-apps) completed **16 offline live boots** with QEMU 10.0.13. We verified the ZIP digest before extraction and the ISO digest before and after testing each CPU model. Each run used two virtual processors, 2 GiB RAM, fresh UEFI variables, a read-only optical disc and no network adapter or target disk. QEMU used q35 with OVMF on x86-64 and virt with AAVMF on ARM64.

| QEMU model | Fields reported by Linux on each processor | Core | Desktop |
| --- | --- | ---: | ---: |
| `Nehalem-v1` | GenuineIntel, family 6, model 26 | 2 of 2 | 2 of 2 |
| `EPYC-v1` | AuthenticAMD, family 23, model 1 | 2 of 2 | 2 of 2 |
| `cortex-a53` | Arm implementer `0x41`, part `0xd03` | 2 of 2 | 2 of 2 |
| `neoverse-n1` | Arm implementer `0x41`, part `0xd0c` | 2 of 2 | 2 of 2 |

The [boot test](BUILD.md#test-an-emulated-cpu-model) checks the identity of both processors, the live overlay, guest report, Blasto tools, session readiness and shutdown. Desktop also had to start LXQt, the file manager and Openbox and render six distinct activity icons. The first attempts with Nehalem and Cortex-A53 shared the first CPU record with a console prompt. We fixed the probe to start on a new line and repeated both tests. Only the fresh runs appear here.

QEMU uses software emulation and can omit processor extensions. For EPYC-v1, QEMU reported six unavailable features on each processor in every run. They were `fxsr-opt`, `misalignsse`, `osvw`, `topoext`, `nrip-save` and `xsavec`. The results cover live startup. They do not qualify a physical CPU, ARM board, storage controller or commercial hypervisor.

### Native hosts and acceleration

#### Windows setup advice on a native ARM64 host

On December 27, 2026 UTC, the [three-job run](https://github.com/blastoinc/os/actions/runs/52098845132) at [`40fb454`](https://github.com/blastoinc/os/commit/40fb4541adfae7924d4443c6e3fb985d427d8dfb) finished in 38 minutes 30 seconds, including job scheduling and build setup.

- The [x86-64 runner](https://github.com/blastoinc/os/actions/runs/52098845132/job/161094763508) recorded 4,228 matching examples in 123 suites for each CPU. It ran amd64 programs directly and used QEMU user emulation for ARM64 programs.
- The [native ARM64 runner](https://github.com/blastoinc/os/actions/runs/52098845132/job/161098484360) used Blasto 0.8.0, matched the x86-64 build’s generated Rust output and executed all 23 native programs. The [selected operations](https://github.com/blastoinc/os/blob/40fb4541adfae7924d4443c6e3fb985d427d8dfb/tests/arm_host.py) covered 689 examples across 25 operations, including Windows reservation advice, wireless firmware selection and EFI recovery.
- The [Windows runner](https://github.com/blastoinc/os/actions/runs/52098845132/job/161094763241) accepted an intact setup pair and rejected a modified image before opening storage. The Windows storage test created and read back both reservations on a temporary virtual disk while preserving existing partitions. These checks leave actual Windows startup and dual boot unverified.

On the ARM64 host, the [Core guest](https://github.com/blastoinc/os/actions/runs/52098845132/job/161098484360) used QEMU software emulation. Provisioning took 795.0 seconds. An offline disk start took 142.1 seconds. The live ISO passed twice in 218.5 and 216.2 seconds. The ISO SHA-256 was `6cc7ee5996a6b720badb8d4e144106fecd0dc50b9d0714f29f09084f764f4c9d` before and after the live tests. The job published no installer. ARM64 KVM and the Mac and Windows VM products still need separate tests.

#### All 23 Blasto programs on ARM64

On December 26, 2026 UTC, two Linux runners built fresh Core media at [`46085a9`](https://github.com/blastoinc/os/commit/46085a97f78cf1a55ee62574dbeccd5780eac56f). On ARM64, the native Blasto compiler produced the same Rust source digest as the x86-64 reference build. The runner directly executed all 23 Blasto programs. All 616 examples across [23 selected operations](tests/arm_host.py) matched, including local accounts, disk checks, Docker choices, firmware advice and recovery. Each operation also had to launch every program assigned to it.

| Linux runner | Provision disk | Start disk offline | Two live ISO boots with TCG | Two more with KVM |
| --- | ---: | ---: | ---: | ---: |
| [amd64](https://github.com/blastoinc/os/actions/runs/51889294936/job/160426695252) | 208.3 s | 39.5 s | 52.6 s and 51.0 s | 10.5 s and 10.4 s |
| [arm64](https://github.com/blastoinc/os/actions/runs/51889261708/job/160428812790) | 543.6 s | 93.3 s | 145.1 s and 145.5 s | Not requested |

The live boots ran offline. Each runner recorded its ISO digest before the first boot and verified it after each pair of boots. On amd64 the QEMU monitor reported KVM present and enabled on both accelerated starts. The ARM64 guest ran under software emulation even though the compiler and program checks ran directly on the ARM64 host. These times include the guest checks and shutdown and apply only to these runners.

| Test ISO | SHA-256 |
| --- | --- |
| Core amd64 | `9677e6b156b3dd9a534f1df9c1b0a56e89f78b1ea71bd02b3a319bcaf06abc0b` |
| Core arm64 | `8505ff4970675fa724cbb173b30e1bbec9bdfc74577259db1786dd98bb460f96` |

These tests produced no public downloads. The [nested trial](#two-accelerated-desktop-boots-inside-desktop) covers x86-64 Linux. ARM64 KVM, physical machines and commercial hypervisors still need separate evidence. See the [native host guide](VM-HOST.md#verify-a-native-kvm-boot) to repeat the checks.

#### ARM64 KVM device checks on December 28

On December 28, 2026 UTC, the [full Core retry](https://github.com/blastoinc/os/actions/runs/52292843503/job/161727264914) at [`635b883`](https://github.com/blastoinc/os/commit/635b883d1b4c67ba32261271ca4bc3567b476bd3) ran all 23 Blasto programs directly on an Ubuntu 24.04 ARM64 runner. The generated Rust matched the x86-64 reference. All **944 examples across 31 operations** passed. The KVM preflight then failed because `/dev/kvm` was missing. The runner skipped the media build, live boots, installation and recovery.

The [device checks](https://github.com/blastoinc/os/actions/runs/52297395222) at [`77b1857`](https://github.com/blastoinc/os/commit/77b18574f8132d83840492a69426e48bbb6d9380) tested three more GitHub-hosted jobs. Each checked out the requested revision, reported `aarch64` and failed at the same device check. These jobs run the preflight alone.

| GitHub runner and log | Linux kernel | `/dev/kvm` |
| --- | --- | --- |
| [`ubuntu-22.04-arm`](https://github.com/blastoinc/os/actions/runs/52297395222/job/161735523630) | `6.8.0-1077-azure` | Missing |
| [`ubuntu-24.04-arm`](https://github.com/blastoinc/os/actions/runs/52297395222/job/161735524485) | `7.0.0-1020-azure` | Missing |
| [`ubuntu-26.04-arm`](https://github.com/blastoinc/os/actions/runs/52297395222/job/161735524347) | `7.0.0-1024-azure` | Missing |

**The retry stopped before the first of seven accelerated starts.** These results cover the machines allocated to these jobs. To complete the Core trial, use a native ARM64 Linux host with KVM access for [two live boots](VM-HOST.md#verify-a-native-kvm-boot) and [five installation and recovery stages](VM-HOST.md#install-and-recover-core-with-kvm). QEMU must report KVM present and enabled on every start. Check the restored home file, temporary disk and unchanged ISO before recording a pass.

#### ARM64 device checks on January 1

On January 1, 2027 UTC, the [device-only workflow](https://github.com/blastoinc/os/actions/runs/53100074438) repeated the December 28 check at [`e0eacdf`](https://github.com/blastoinc/os/commit/e0eacdf3354360e888a6a6ac6fab8f43c5153398). Each job ran `python3 -IS tests/live_kvm.py --hosted arm64 preflight` on a GitHub-hosted Linux runner. All three reported `aarch64` and stopped because `/dev/kvm` was absent.

| Runner and job log | Linux kernel | Accelerated boots |
| --- | --- | ---: |
| [`ubuntu-22.04-arm`](https://github.com/blastoinc/os/actions/runs/53100074438/job/164430879897) | `6.8.0-1077-azure` | 0 |
| [`ubuntu-24.04-arm`](https://github.com/blastoinc/os/actions/runs/53100074438/job/164430879639) | `7.0.0-1020-azure` | 0 |
| [`ubuntu-26.04-arm`](https://github.com/blastoinc/os/actions/runs/53100074438/job/164430879846) | `7.0.0-1024-azure` | 0 |

A [separate ARM64 job](https://github.com/blastoinc/os/actions/runs/53100977724/job/164438404519) matched the reference compiler output and ran 1,172 BlastoSpec examples directly on ARM64. All 35 operations across 23 programs passed, including 35 app selection cases and 38 stack action cases.

The same job provisioned a fresh ARM64 Core image and checked offline startup. QEMU with software emulation (TCG) booted the live ISO twice. The boots took 158.9 and 158.0 seconds on that runner. Both file checks matched SHA-256 `ade7a51f4af7762b85c4ca028c542acb2d9dca245c1ad30f0ad938fa1be3062d`. This verifies Core startup under emulation. Native KVM acceleration remains unverified.

The device results apply only to the allocated hosts. The [native Core trial](VM-HOST.md#record-a-native-arm64-core-trial) still requires an ARM64 machine that exposes KVM for two live starts and five installation and recovery stages. The [nested results under emulation](#arm64-core-recovery-under-software-emulation) are separate.

#### Installing Core and restoring a checkpoint with KVM

On December 26, 2026 UTC, an [amd64 Linux runner](https://github.com/blastoinc/os/actions/runs/51934614475/job/160571228599) built Core from [0b89ada](https://github.com/blastoinc/os/commit/0b89ada125878e322f3f3685561e73fb649323df). The two live starts under software emulation took 40.2 and 42.7 seconds. With KVM, each live start took 9.8 seconds. The [installation and restore test](VM-HOST.md#install-and-recover-core-with-kvm) used the same ISO, a local owner, a temporary 4 GiB QCOW2 disk, UEFI, two virtual CPUs and 2,560 MiB of RAM. The guest had no network adapter. QEMU reported active KVM on both accelerated live starts and on all five stages below.

| Stage | Elapsed |
| --- | ---: |
| Set up Core after cancellation | 21.7 s |
| Sign in from disk and create test files | 13.4 s |
| Sign in again and verify both files | 14.0 s |
| Restore the checkpoint from the original ISO | 9.3 s |
| Boot the restored system and confirm that only the home file survived | 14.0 s |
| **Total for the five stages** | **72.5 s** |

The job log records a start and a pass for each stage, including guest startup and shutdown. We summed the five durations before rounding to tenths of a second. The total excludes provisioning, building the ISO, the live trials and time between stages. This is machine time for an automated console test. A graphical VM setup on a Mac or Windows PC requires its own timing.

The final QCOW2 check passed and the ISO retained SHA-256 `24fb96f55b88bcb722255dd63a9c78e9ade25e0606065b4b70a703c6bc72fffb`. The test discarded its temporary disk. No image was published. This trial used the Core console edition. The next trial covers the graphical desktop.

#### Installing Desktop and restoring a checkpoint with KVM

On December 26, 2026 UTC, an [amd64 Linux runner](https://github.com/blastoinc/os/actions/runs/52008164082/job/160803994426) built Desktop from [4fb338c](https://github.com/blastoinc/os/commit/4fb338c545f69f39b4d791b1c1cb3311a42fcecb). Two live starts with QEMU software emulation took 134.7 and 136.2 seconds. The [graphical test](VM-HOST.md#install-and-recover-desktop-with-kvm) then used the same ISO in a new UEFI VM with two virtual CPUs, 2,560 MiB of RAM, an 8 GiB VirtIO disk and no network adapter. On all five starts, the QEMU monitor confirmed that **KVM was present and enabled**.

| Stage | Elapsed |
| --- | ---: |
| Install from the graphical desktop and create the first checkpoint | 61.955 s |
| Start the disk, sign in and create test files | 34.141 s |
| Restart, sign in and check both files | 34.104 s |
| Start the Desktop ISO, cancel one restore and complete the rollback | 28.065 s |
| Sign in to the restored system, check the files and reopen Common Apps | 35.181 s |
| **Total for the five stages** | **193.446 s** |

Each interval covers guest launch, the checks in that session and shutdown. The total uses the logged millisecond durations. This excludes the build, live trials, time between stages and final disk check.

Common Apps opened once at first graphical sign-in. The restored system retained the home file and the first-login setting. The later system change under `/var/tmp` was gone. The guide stayed closed until the owner requested it. The test verified each ISO checksum and the final QCOW2 disk, then discarded its private files. The test ISO had SHA-256 `6f938de45de30534d83eed6e6e5f439735f2a0734040308f30f5eacab1c82d15`.

The signed-in owner ran `blasto-vm-host` before administrator authentication. On both the first disk start and the restored start it reported `/dev/kvm restricted`. The device was present inside Desktop. The owner lacked direct access and the default desktop omitted the QEMU system emulator. This run did not start another guest inside Desktop.

This result covers one automated Linux run. Direct tests on Parallels, VMware and Hyper-V and acceleration on ARM64 remain open.

#### Two accelerated Desktop boots inside Desktop

**Blasto Desktop started a second graphical desktop twice using KVM on x86-64 Linux.** The inner boots took **78.4 and 88.7 seconds**. Both reached LXQt, passed the live desktop and offline checks, captured a display frame and shut down. Each inner QEMU monitor confirmed that KVM was present and enabled.

The [December 26, 2026 run](https://github.com/blastoinc/os/actions/runs/52017923726/job/160835230610) used [d090f65](https://github.com/blastoinc/os/commit/d090f657e2e0e204cc7481f02cd3d4be13988b91). We [installed Desktop](VM-HOST.md#boot-desktop-inside-an-installed-desktop-with-kvm) on a fresh 8 GiB VirtIO disk. Only the second stage used the network.

| Outer VM stage | Accelerator | Elapsed |
| --- | --- | ---: |
| Install from the ISO and save a Btrfs checkpoint | KVM | 65.523 s |
| Start the disk, check networking and install QEMU and OVMF | Software emulation | 314.517 s |
| Restart offline, verify the ISO and run both inner guests | KVM | 204.975 s |
| Boot the same ISO and restore the initial checkpoint | KVM | 31.334 s |
| Sign in again and verify the restored desktop | KVM | 34.277 s |
| **Total for the five stages** | | **650.626 s** |

Each interval covers guest launch, checks and shutdown. The third interval **includes** both nested starts. Its outer VM had 4 GiB RAM. Each inner VM ran separately with 2 GiB RAM, two virtual CPUs, UEFI, a verified read-only copy of the ISO and no writable disk or network adapter. The outer monitor confirmed active KVM in all four accelerated stages. The total excludes the build, two preparatory live starts under software emulation (144.9 and 145.1 seconds), gaps between stages and the final disk check.

The administrator authorized the owner's test processes to use the existing KVM device group. The test left device permissions and account groups unchanged. After rollback, the ordinary owner saw restricted access to `/dev/kvm`. The optional emulator and later system file were gone. The home file survived. The outer disk passed its consistency check and the ISO retained SHA-256 `359f30882ea15b1185d081ce4db2592325cef34925d297a798c8d0dfb2a0235e`.

This run exercised direct QEMU launches. Installing the inner OS through Virtual Machine Manager, native KVM on ARM64 and commercial VM hosts still need separate tests. No guest images were published.

#### Core inside an emulated ARM64 machine

On December 27, 2026 UTC, we ran two ARM64 Core live sessions inside an installed copy of Core. **The outer CPU was emulated in software.** The inner VM used the Linux KVM interface provided by that emulated machine. This run checks the guest kernel and boot path. It cannot establish native ARM64 acceleration or predict its speed.

We used the [Core build](https://github.com/blastoinc/os/commit/1764dfaa70eb6a79720d67f1594be762778657b2) with ISO SHA-256 `37b88af12df7e17c0705bef34df7be38a4370055161dd2eb15066ef4371f8a38`. The outer QEMU 10.0.13 used `-accel tcg,thread=single -machine virt,gic-version=3,virtualization=on -cpu max`. Turning off the virtual CPU's hypervisor mode (EL2) in a separate live test removed `/dev/kvm`. With EL2 enabled, the kernel reported that it had initialized the virtualization host extensions. The device belonged to `root:kvm` with mode `0660`.

| Stage | Observation |
| --- | --- |
| Install Core | A new 8 GiB VirtIO disk started the installed system. |
| Add optional VM software | APT installed 27 packages from a separate read-only disk. We checked the Debian-signed package list, versions and package audit. |
| Check firmware | The inner QEMU monitor confirmed active KVM and UEFI started a small test image with the default controller and with GICv3 selected explicitly. |
| Start Core twice | The inner live sessions took 247.4 s and 309.2 s including checks and shutdown. |
| Recheck the disks | All four completed test disks passed `qemu-img check`. The backing images and original ISO retained their hashes. |

The last two stages used separate overlays of the same installed system with the package disk detached. The administrator gave only the test processes access to the existing KVM group. The owner stayed unprivileged and the device permissions did not change. For the two live starts we gave the outer machine two virtual CPUs and 4 GiB RAM. Each inner machine had two virtual CPUs, 2 GiB RAM, a checked ISO copy and no target disk. Both layers stayed offline.

Inside Core, [the live test](https://github.com/blastoinc/os/blob/9376a4207ac8a9949cdf616a5ccb6feecdde733a/tests/boot.py) ran as `python3 -ISu tests/boot.py arm64 --profile core --live-kvm --timeout 1360`. Both launches had to confirm active KVM through QMP. Each checked the live overlay, guest report, clean base, ready session and offline state. These were direct Core launches with a local test harness. The [normal hardware test](VM-HOST.md#install-and-recover-core-with-kvm) and the separate Desktop test still need a native ARM64 host with KVM access.

#### ARM64 Core recovery under software emulation

**All seven inner starts passed twice. Native ARM64 KVM remains unverified.** On December 28, 2026 UTC, an x86-64 machine ran ARM64 Linux through QEMU 10.0.13 software emulation. That ARM64 kernel exposed a working KVM device to a second copy of QEMU. We used the QEMU Machine Protocol (QMP) to confirm that the inner VM had KVM enabled at every start, including the final sign-in after a Btrfs restore. We still need the [native host trial](VM-HOST.md#record-a-native-arm64-core-trial).

We used the [Core 0.6.4-1 preview](docs/PREVIEW-064.md#check-the-files) with ISO SHA-256 `74616721b2414d7cc0c87b8a282345f9efdc38da36340d0e1564d7cf2a469ab1`. The [measurements](evidence/arm64/kvm-emulated.json) identify the build, test revisions, control boots and incomplete trials.

**Host setup.** Installing Core on a disposable 14 GiB VirtIO disk took 661.0 s. Adding 27 Debian packages from a read-only disk took 316.9 s including startup and shutdown. We checked the signed package index and package contents, detached the package disk and gave each trial its own writable layer over the same installation. Neither VM had a network adapter.

**Controls.** With hypervisor mode (EL2) disabled on the virtual ARM64 CPU, Linux had no `/dev/kvm` and the host check refused the test. With EL2 enabled, the device belonged to `root:kvm` with mode `0660`. The ordinary account lacked access. Preflight passed after the administrator gave the test processes access to the existing KVM group.

| Earlier trial | Outcome |
| --- | --- |
| Initial live pair | The second live log opened. The run stopped 1,504.2 s later without a complete report. We could not establish why. |
| [Direct retry](https://github.com/blastoinc/os/commit/3a1aa632a5a99d99a07b4aa967a85b5fa3231a5f) | The first start printed `BLASTO_LIVE_OVERLAY` but never signaled console readiness. It reached the 2,400 s limit without a KVM confirmation. |
| [Diagnostic tests](https://github.com/blastoinc/os/pull/203) | Separate 90 s limits stopped the first and repeat paths as intended. Both diagnostics identified the correct boot number and Linux kernel marker. Neither start counted as a pass. |

**Two complete trials.** The two earlier incomplete runs used single-threaded emulation. For the complete trials we started the outer system with `-machine virt,gic-version=3,virtualization=on -cpu max -accel tcg,thread=multi -smp 2 -m 4608`. We left the default VM launcher unchanged. The offline checker ran [these tests](https://github.com/blastoinc/os/tree/4652ec7432871d0e1abd06ef44aefadc9f3538db/tests) with two virtual CPUs, `-cpu host -accel kvm` and the normal time limits. Each live boot used 2 GiB RAM. The five installation and recovery stages shared a fresh 4 GiB virtual disk and used 2,560 MiB RAM per start.

We then repeated the timed-out [direct commands](https://github.com/blastoinc/os/tree/3a1aa632a5a99d99a07b4aa967a85b5fa3231a5f/tests) on a new writable layer. The only change to the direct launch script was the outer emulator's switch from `tcg,thread=single` to `tcg,thread=multi`. The ISO, parent disk, test files, commands, limits and checks were identical. The device permissions and account groups were unchanged at the end. This comparison does not establish the cause of the earlier timeout.

| Inner start | Offline checker | Direct repeat | Observation |
| --- | ---: | ---: | --- |
| `live1` | 233.2 s | 191.3 s | The live system reached an offline session with a clean base. |
| `live2` | 229.1 s | 228.7 s | Fresh firmware variables and the same read-only ISO produced a second clean session. |
| `install` | 666.7 s | 617.1 s | The installer canceled once, then installed Core and created a Btrfs checkpoint. |
| `installed` | 196.1 s | 183.2 s | The owner signed in from disk and wrote a home file and a file under `/var/tmp`. |
| `unchanged` | 204.8 s | 208.7 s | A normal reboot preserved both files. |
| `recover` | 268.2 s | 247.0 s | After one canceled restore, the original ISO restored the checkpoint and retained the previous root. |
| `restored` | 206.0 s | 168.8 s | The owner signed in. The home file survived and the later system file was gone. |

Each interval includes startup, guest checks and shutdown. We rechecked the original ISO, the backing disks and both disposable test disks. Timings include software emulation and cannot predict performance on a physical ARM64 machine.

#### Earlier host checks

On December 25, 2026 UTC, an [amd64 Linux runner](https://github.com/blastoinc/os/actions/runs/51829302836/job/160234171469) built Core [at this revision](https://github.com/blastoinc/os/commit/22fd994f5a94b2a1643363ca78d546013e560d7b). It verified the same ISO before and after both pairs of live boots. The SHA-256 was `2004f16de5077137b2860fedc6f34df54517db6d06ddadc5f5cfb779d24703bb`.

| Core amd64 on the same runner | First boot | Second boot | Evidence |
| --- | ---: | ---: | --- |
| QEMU TCG | 51.8 s | 49.1 s | Both guest checks passed |
| QEMU KVM | 10.7 s | 10.4 s | Both guest checks passed and QMP reported KVM present and enabled on each boot |

These timings include the test commands and shutdown. They describe this runner only.

An [ARM64 Linux runner](https://github.com/blastoinc/os/actions/runs/51833598587/job/160249959119) built Blasto 0.8.0 natively [at revision 3468a71](https://github.com/blastoinc/os/commit/3468a71f8e0f43e6590d739eb949d131db8eff94). The generated Rust files matched the x86-64 reference digest. The runner executed 251 examples across 14 operations directly on ARM64. The subsequent KVM preflight failed because the runner had no `/dev/kvm`. That run stopped before building media and gives no evidence of ARM64 acceleration.

A [second ARM64 run](https://github.com/blastoinc/os/actions/runs/51836652858/job/160259802023) selected `tcg` [at revision 1388fc8](https://github.com/blastoinc/os/commit/1388fc872385b142e3ec5c172fb5eda6504f5957). The generated Rust matched the x86-64 reference. The ARM64 host ran 316 examples directly across 15 operations, including all 49 [common application choices](spec/apps-common-catalog.blastospec). The guest used QEMU software emulation.

| Core arm64 on the second runner | Elapsed | Evidence |
| --- | ---: | --- |
| Provision and start the virtual disk | 540.9 s | Built a fresh system and recorded 324 packages |
| Boot the disk offline | 90.7 s | Passed without a virtual network adapter |
| Boot the live ISO | 136.0 s | Passed the live guest checks |
| Boot the same ISO again | 135.9 s | Passed the guest checks again |

The live ISO SHA-256 was `6949337b43dc37b4cdb17d4c466485d971258f449b6579e2d969ea3ddd169dc2`. The checksum matched before and after both boots. The job skipped the KVM steps as requested. It did not test the installed app guide or publish a download.

Follow the [native host guide](VM-HOST.md#verify-a-native-kvm-boot) to reproduce each check. These results do not qualify an installed Blasto OS system as a nested VM host or verify a commercial hypervisor.

### Virtual Machine Manager inside Desktop

Both [private Desktop previews](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) ran as offline QEMU guests. Each provided a second, software-emulated machine of the same CPU family on December 26, 2026 UTC. The outer guest used two vCPUs, 2.5 GiB of RAM and a disposable Btrfs disk. The inner guest used one vCPU, 384 MiB of RAM and a read-only test disk containing just a UEFI program.

| Desktop guest | Inner machine | Firmware | Debian packages checked | Inner boot evidence |
| --- | --- | --- | ---: | --- |
| amd64 | q35, qemu64 | OVMF | 69 | `BLASTO_VM_HOST_amd64` |
| ARM64 | virt, cortex-a57 | AAVMF | 67 | `BLASTO_VM_HOST_arm64` |

The owner began without a system emulator, `virsh` or `virt-manager`. We verified the [per-user package set](VM-HOST.md#optional-graphical-management) against Debian's signed Trixie index and installed it from a read-only drive on a separate test overlay. The package simulation excluded the system daemon package and the default virtual network. APT's dependency check and `dpkg --audit` passed. The test used QEMU 10.0.13, libvirt 11.3.0, Virtual Machine Manager 5.0.0 and EFI firmware 2025.02.

ARM64 had no KVM device and the adviser reported the limitation of the outer VM. The amd64 guest exposed a KVM device. Its presence alone cannot establish acceleration. We selected software emulation on both CPUs. The owner checked `virsh -c qemu:///session capabilities` and opened Connection Details in Virtual Machine Manager. The test then used `virsh create --paused` to start a temporary domain. It verified the running XML specified QEMU, one read-only disk, no network interface and no host-device passthrough before resuming. The firmware program wrote the expected marker to a serial file and shut down. No domain remained. The management window stayed open through the check. The outer VM shut down cleanly and both disk images passed `qemu-img check`.

That first test covered the session window and firmware. The next test exercised a full guest.

### Running Core inside Desktop

On each CPU we installed the [private Core and Desktop previews](#private-previews-with-common-apps) on separate virtual disks. Desktop had a local owner. Core used the unprivileged, disposable sign-in option. Both systems started twice. We shut them down, checked the disks and saved read-only copies. The next phase used fresh overlays on the Desktop installation.

We installed the [graphical manager packages](VM-HOST.md#optional-graphical-management) from the verified local Debian repository. We checked the package plan, the installed packages, the user connection and the [VM host report](VM-HOST.md#check-the-running-system). We ran `virt-host-validate qemu` as the owner. Its overall exit status covers multiple host checks. The KVM listing comes from `virsh -c qemu:///session capabilities`.

| Desktop and Core | Date (UTC) | Inner hardware | Owner and KVM device | KVM listed | Validation exit | Disk boots |
| --- | --- | --- | --- | --- | --- | ---: |
| amd64 | 2026-12-26 | q35, qemu64, OVMF | Account has access | Yes | Zero | 2 of 2 |
| arm64 | 2026-12-26 | virt, Cortex-A57, AAVMF | No device | No | Nonzero | 2 of 2 |

An automated test drove the installed [Virtual Machine Manager wizard](VM-HOST.md#import-a-disposable-core-disk) and selected the option to import a disk. We used the wizard’s XML editor to set the test devices before starting the machine. Each running domain used QEMU software emulation with one virtual CPU, 768 MiB of RAM, UEFI, one writable 4 GiB VirtIO disk, VirtIO video and keyboard, and a VNC console listening only on loopback. Both the outer and inner VMs ran offline. The inner guest had no network adapter, host devices or shared folders.

One early ARM64 attempt could not open the serial console. In later attempts each CPU timed out once waiting for serial output. With blocking reads we saw the kernel start. The x86-64 test then stopped making progress during startup. The ARM64 viewer lost its D-Bus connection and the kernel reported a timeout. We ended both runs without confirming sign-in.

In the completed trials, we kept the main manager window open as the wizard closed. We also tied the inner clock to emulated instructions with QEMU’s `-icount shift=3,align=off,sleep=off` option on both CPUs. Several test settings changed between attempts. These results establish the [recorded configuration](VM-HOST.md#import-a-disposable-core-disk) only. They cannot establish ordinary startup times or a single cause for the earlier failures.

On each start the serial test checked the CPU, UEFI, EFI filesystem, separate Btrfs system and home subvolumes, package audit and ordinary account permissions. The test typed a command in the graphical console to create a file in the home directory, then confirmed it through the separate serial console. The second boot checked that file and a separate system marker, then used the keyboard again to create another file. Each guest powered off through ACPI and passed a disk check after both starts. The original disk hashes stayed unchanged.

**Separate x86-64 KVM attempt.** The owner tried the earlier 8 MiB read-only UEFI test disk in a separate 384 MiB VM, using QEMU directly. The outer Desktop still ran under software emulation. With `-accel kvm -cpu host`, the inner QEMU monitor (QMP) reported KVM present and enabled, then accepted the command to run. The outer console closed before we received a boot confirmation or a final disk check for this attempt. We could not establish why. The protected source images passed their checks again.

For comparison we repeated the firmware test on a fresh outer overlay with `-accel tcg,thread=single -cpu qemu64`. QMP reported KVM disabled. The UEFI program produced the expected marker, both machines shut down, and the media and disk checks passed. This shows the test can observe a firmware boot. The later [nested Desktop trial](#two-accelerated-desktop-boots-inside-desktop) used hardware acceleration at both levels.

The test imported an already installed console system. Installing from an ISO inside Virtual Machine Manager remains untested. Neither the KVM device nor the capability listing proves acceleration. Both levels used software emulation throughout the full Core tests. The [Mac and Windows trials](docs/VM-TRIALS.md) are separate.

### Emulated USB boot

On December 25, 2026 UTC, the [removable media test](BUILD.md#boot-the-iso-from-emulated-usb-storage) booted the following Core images from a read-only USB mass storage device on an emulated xHCI controller. Each guest had two virtual CPUs, 2 GiB of RAM, new firmware variables and no network interface, optical drive or writable system disk.

| CPU | Successful boots | SHA-256 of the local Core ISO |
| --- | ---: | --- |
| [amd64](https://github.com/blastoinc/os/commit/f24d40ff9b9c3781f95dc9c537f6086581314ca3) | 2 | `32b9b6080d1cc674a886e803e6430b3650a4e57d8bbfd2dd0c80a525aeefbfe8` |
| [arm64](https://github.com/blastoinc/os/commit/dd20f190e4ba301aa5e345adb5af037b5d9969c6) | 2 | `7e4c8f8c62f08139c73e4e87cdbbc7af04da6a4c7d54d5241fdd63e763b6ba95` |

UEFI started GRUB from the same ISO format used for optical boot. Both the initial RAM filesystem and the running guest identified `/dev/sda` as the source. Linux reported a removable read-only device on a USB bus. The repeated session found no marker from the first boot. An earlier amd64 run reached the live prompt but the host parser missed a marker following a terminal carriage return. The table counts only the full reruns with the corrected parser.

The temporary sessions above cover USB boot. The [installation tests](#installation-from-emulated-usb) below add a separate target disk.

### Two more USB controllers

On December 27, 2026 UTC, we extracted the [Core](#private-previews-with-a-disk-check-indicator) and [Desktop](#desktop-on-a-firmware-display) ISOs from the verified private ZIPs. We booted each ISO twice per controller with fresh firmware variables, a read-only USB disk, no other drive and no network adapter. All 16 starts passed the offline live checks. We verified the kernel path from the boot disk through the USB storage interface to its PCI controller in every guest.

| QEMU device | PCI ID | Linux controller driver | Storage driver | Reported link | Boots per CPU |
| --- | --- | --- | --- | ---: | ---: |
| `usb-ehci` | `8086:24cd` | `ehci-pci` | `usb-storage` | 480 Mbit/s | 4 |
| `nec-usb-xhci` | `1033:0194` | `xhci_hcd` | `usb-storage` | 5000 Mbit/s | 4 |

The [amd64](evidence/amd64/usb-controllers.csv) and [arm64](evidence/arm64/usb-controllers.csv) records include elapsed time, the ISO and ZIP hashes and the base revision of the test runner. A local copy of that revision substituted the controller on the existing USB bus and read the PCI and USB attributes in sysfs. The link rates describe the negotiated connection. They do not measure file transfer speeds. These tests cover startup. Installation, physical removable media and the controllers in commercial VMs require separate checks.

### Three USB controller models

On December 27, 2026 UTC, the [controller selection test](BUILD.md#boot-the-iso-from-emulated-usb-storage) passed **24 of 24 offline boots**. For each row, we started both Core and Desktop twice on amd64 and twice on arm64. We used the same four preview ISOs as in the [previous test](#two-more-usb-controllers). These are fresh starts, independent of the earlier 16.

| Controller | PCI ID | Class | Driver | USB link | Core boots | Desktop boots |
| --- | --- | --- | --- | ---: | ---: | ---: |
| `usb-ehci` | `8086:24cd` | `0x0c0320` | `ehci-pci` | 480 Mbit/s | 4/4 | 4/4 |
| `nec-usb-xhci` | `1033:0194` | `0x0c0330` | `xhci_hcd` | 5,000 Mbit/s | 4/4 | 4/4 |
| `qemu-xhci` | `1b36:000d` | `0x0c0330` | `xhci_hcd` | 5,000 Mbit/s | 4/4 | 4/4 |

The [test runner](https://github.com/blastoinc/os/commit/1bb290ffae5a1cbef910b029605664f8a4c5ec81) traced the live drive back to its controller in each guest. Every drive used `usb-storage`. Each guest started from read-only media with fresh UEFI variables, no other drive and no network adapter. We checked the transcript hash, controller observation, offline startup markers and elapsed time for every boot.

The [amd64](evidence/amd64/usb-model-boots.csv) and [arm64](evidence/arm64/usb-model-boots.csv) rows identify the exact ISO and ZIP. Elapsed time includes the automated live checks. The link rate describes the emulated bus. Physical drives, hubs and commercial hypervisors still need their own tests.

### Installation from emulated USB

On December 25, 2026 UTC, the [USB installation test](INSTALL.md#test-installation-from-virtual-usb) used a read-only ISO on an emulated xHCI controller and a separate blank VirtIO disk. Each guest booted twice from USB without a target. We then installed to the new disk, started the installed system, restored the checkpoint from Core on USB and started the restored system. Both disk boots checked the local owner account. Neither the installer nor recovery had access to a host disk or network adapter.

| Profile and setup | CPU | USB live boots | Install, first boot, restore, second boot | Optical boots |
| --- | --- | ---: | --- | ---: |
| Core CLI | amd64 | 2 | Passed | 2 |
| Core CLI | arm64 | 2 | Passed | 2 after [firmware retest](#live-iso) |
| Desktop GUI | amd64 | 2 | Passed | 2 |
| Desktop GUI | arm64 | 2 | Passed | 2 |

The [guest check](tests/install_usb.py) verified read-only USB media, one separate installation disk, a preview before setup and occupied storage during recovery. The installer checked the mounted source independently before excluding it from the target count. All four disk checks and media checksum comparisons passed. The optical retest used the identical Core arm64 ISO. The first optical attempt stalled before Linux started.

The images used the [USB installer](https://github.com/blastoinc/os/commit/27a312f8d371662839afc8faf973e2c3076c0024) and `blasto-hw` 0.4.0-1. Each Desktop run used a separate Core recovery build. These are private test media.

| ISO | SHA-256 |
| --- | --- |
| Core amd64 | `0e3858882fe42f1f28532a669611d86b2440c911dea16f3ee15975c7f46839f1` |
| Core arm64 | `ef6fbc648097b935ce3232c0fbbaa9bd48ff1cc79cdc526b96170fc2bd4fdc08` |
| Desktop amd64 | `bef68550f640ff5169db57bead099f1d45570ef05b7ca4b19276d3c8d00f10a8` |
| Core for Desktop amd64 recovery | `8265a48d7305c638c3c927b4e0df57704de7b463991ffebf11d6b2025fa2662f` |
| Desktop arm64 | `bf8f01ae9621d61471ffe0901bb61d4d0e80b3fdfc424151533c1640a350d51b` |
| Core for Desktop arm64 recovery | `1cc2352997dd0ec033a09f6d48f035948bb9518abab2829342d2d5977b5f96db` |

These tests cover only read-only emulated storage in QEMU. Writable flash drives, physical firmware, Secure Boot and other hypervisors need separate tests.

## Desktop input and sound

### Changing resolution in LXQt

We booted each [Desktop preview](#private-previews-with-common-apps) offline with a single VirtIO GPU, two emulated CPUs, 2 GiB of RAM and no install disk. The [display test](BUILD.md#change-the-display-while-lxqt-is-running) used XRandR inside the guest to change the mode, then switched back.

| Guest | Initial | Smaller | Restored | Click and typing | Stereo output |
| --- | --- | --- | --- | ---: | --- |
| amd64 | 1280 × 800 | 800 × 600 | 1280 × 800 | 3 of 3 | 440 and 880 Hz |
| arm64 | 1280 × 800 | 800 × 600 | 1280 × 800 | 3 of 3 | 440 and 880 Hz |

On the first return to 1280 × 800 on each CPU, the input check passed while the desktop still showed a split background and a second panel. We kept those captures as failed examples. The revised test waits for both sides of the background to redraw and compares 48 points against the initial screen. All 48 samples matched on each CPU after restoration.

At all six accepted stages the GTK root and the QEMU frame agreed on the resolution. We inspected each captured screen. The USB tablet clicked into a GTK field, the keyboard entered the test word and Enter submitted it. The guest also played two tones through PipeWire. We checked both channels in the recording after each shutdown.

These results cover guest-selected resolution changes in QEMU. Automatic resizing when dragging a host window, other hypervisors and physical display changes remain open.

### Desktop on a firmware display

On December 27, 2026 UTC, we tested [two Debian Desktop builds](https://github.com/blastoinc/os/commit/3326a9272fbd481827a8e5332723d1af2052fece) in offline QEMU guests. Both reached LXQt with a fixed 800 × 600 UEFI display. An earlier build had reached the console but failed to start Xorg on that device. The only package added to the earlier Desktop previews was `xserver-xorg-video-fbdev`. Core users can keep the [earlier console images](#private-previews-with-a-disk-check-indicator).

| CPU | Optical boots | ZIP size | Files checked | ISO SHA-256 |
| --- | ---: | ---: | ---: | --- |
| amd64 | 2 | 759.6 MiB | 472 | `2b8e2aba15467a19e4aae697cf382b2d45122ebe8d190f0f57954b16f3d8d44b` |
| arm64 | 2 | 765.8 MiB | 472 | `17e087fe3a7586a2a211e98fd9a8578a47292ae0628beb4f9102f8b8ff6416a6` |

| Private archive | ZIP SHA-256 |
| --- | --- |
| `blasto-desktop-amd64-preview.zip` | `d6677060d488f5fe2f9727d3247f4810315e641aa4c5cf1308ffe4c8fb373602` |
| `blasto-desktop-arm64-preview.zip` | `fab3a3af869d5d1076a4fa613878ed1cba12025c53f2350624b7ee7beacc1fff` |

We verified each entry against the archive's checksum list, excluding the list itself. These are [unsigned private previews](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc). The hashes identify the exact test media. They cannot authenticate the publisher.

| Emulated display | What we saw on both architectures |
| --- | --- |
| [RAM framebuffer](BUILD.md#test-the-firmware-display) | The active local account could use the primary EFI framebuffer without joining the video group. Xorg used fbdev and `blasto-guest` reported `efi-framebuffer`. USB typing, clicking and both audio channels passed at the fixed size. |
| [VirtIO GPU](BUILD.md#change-the-display-while-lxqt-is-running) | LXQt changed from 1280 × 800 to 800 × 600 and back. USB input worked at each size. Stereo playback passed. |
| Bochs PCI display | Xorg used modesetting at 1280 × 800. The kernel driver and guest report both identified `bochs-drm`. |

For each CPU we used two new 24 GiB NVMe disks, one per display path under test. We completed graphical setup, signed in from disk, restored the Btrfs checkpoint using the same Desktop ISO and signed in again. Common Apps appeared once after each login. All four disks passed consistency checks. For the fixed display, a local extension to the test runner also verified the driver's identity, the active session and access to the display at each of the four stages. The other two installations used the usual VirtIO GPU.

Separate, paired [Windows test kits](#paired-windows-kits) also passed on both CPUs. In six stages per guest, the test verified that all changed clusters stayed inside the two Blasto partitions. Each guest started an EFI test program twice and started Blasto before and after recovery. The fixture used a test NTFS volume and an EFI sample in place of Windows. No physical disk was attached. The Windows kits remain private.

**Graphics limitation.** On amd64, the QEMU `vmware-svga` model reached a console. Its driver reported an unsupported hypervisor and missing pitch lock. LXQt failed to start. A separate temporary boot menu with `nomodeset` for one boot reached LXQt at 1280 × 800 using fbdev. Input and sound worked. Its kernel, initial RAM filesystem and compressed filesystem matched the preview. The ZIPs above have the original menu. This experiment does not establish support for VMware, Parallels, Hyper-V, 3D graphics or physical displays.

### First live input test

On December 25, 2026 UTC, [live device tests](BUILD.md#test-desktop-input-and-sound) in QEMU exercised both Desktop architectures. The local ISOs carried signed data-only product fixtures. These tests used a temporary session and no installation disk.

| Check | amd64 | arm64 |
| --- | --- | --- |
| LXQt resolution | 1280 × 800 | 1280 × 800 |
| USB tablet click in a GTK text field | Passed | Passed |
| USB keyboard typed the test word and submitted it | Passed | Passed |
| PipeWire routed playback through ALSA to emulated Intel HDA | Passed | Passed |
| 440 Hz followed by 880 Hz on both recorded channels | Passed | Passed |

The first amd64 test missed the click. That run grouped button press and release in one emulated input report. A second attempt detected a click but the typed text differed. The passing reruns on both CPUs held each button across separate polls and waited for the focused field to acknowledge each letter before sending the next one. The audio check reads an output-only WAV capture after shutdown. Physical input and sound, audio quality under load, guest tools and commercial hypervisors require separate tests.

## Rebuilt live filesystems

On December 25, 2026 UTC, the [offline build process](BUILD.md#how-the-live-filesystem-is-built) copied the four freshly provisioned build VMs to new filesystems at [revision 5afdcf1](https://github.com/blastoinc/os/commit/5afdcf167c410c1fec57b88fbd69006bcc4902e7). These standard media included `blasto-hw 0.4.0-1` and no optional product packages.

| Image | ISO bytes | Installed packages | Filesystem check |
| --- | ---: | ---: | --- |
| Core amd64 | 388,382,720 | 325 | Passed |
| Core arm64 | 407,957,504 | 324 | Passed |
| Desktop amd64 | 793,907,200 | 688 | Passed |
| Desktop arm64 | 800,059,392 | 686 | Passed |

For each completed ISO, a separate local check extracted SquashFS and the underlying ext4 file, ran a read-only `e2fsck`, compared the dpkg status bytes and package inventory with the source VM, then scanned the entire ext4 file for that build’s machine ID. All four matched their package data and had no copy of the original literal machine ID. The check also confirmed empty machine ID and mount table files and the absence of the build log, old home cache, previous cloud-init instance, random seed and SSH host key. This does not rule out every possible identifier.

Each standard image passed two offline UEFI boots in QEMU, including the new checks on the read-only base. The [package inventory](release/INVENTORY.md) covered the 2,023 installed package entries across these four builds plus two boot packages per image. It reported no missing package notices. A package used by two images counts twice here.

The first attempt used an old Desktop package cache without the required GTK bindings. The new cache check rejected both outdated sets. Both fresh Desktop VMs passed offline session and browser checks with complete inputs. These are build checks only. Public distribution still requires source and license review, signature verification and tests on each advertised host.

## Private VM test folders

On December 25, the [transfer tool](DOWNLOADS.md#make-a-private-vm-test-folder) inspected each of the four [rebuilt live images](#rebuilt-live-filesystems). Each had already booted twice in QEMU. Each copied ISO matched its original byte for byte. The checks covered the EFI loader CPU, kernel, installer entries, clean root filesystem, original machine ID removal, installed packages and copyright notices. All entries in each folder’s SHA-256 list verified on the Linux build host.

| Edition | CPU | Files checked | Installed packages | Boot inputs |
| --- | --- | ---: | ---: | ---: |
| Core | amd64 | 232 | 325 | 2 |
| Core | arm64 | 232 | 324 | 2 |
| Desktop | amd64 | 470 | 688 | 2 |
| Desktop | arm64 | 470 | 686 | 2 |

These are local transfer checks. Copying to a Mac or Windows machine, starting the images on vendor hypervisors, publisher signatures and final licensing review remain pending.

### Private VM ZIP checks

On December 25, 2026 UTC the [ZIP builder](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) inspected four standard ISOs and their source guests. The inputs came from the [Core](https://github.com/blastoinc/os/commit/dbd73f845215aaddd346c9f0fc758639b02ed974) and [Desktop](https://github.com/blastoinc/os/commit/cffe52f458b0091a0a5b5bd881440fe607c10663) builds. The archive [implementation](https://github.com/blastoinc/os/commit/a52c73784ca0ea195b3bb9873428edf3516b97c4) was the same in all four runs.

| Edition | CPU | ZIP bytes | Checksums inside |
| --- | --- | ---: | ---: |
| Desktop | arm64 | 801,832,633 | 471 |
| Desktop | amd64 | 795,535,042 | 471 |
| Core | arm64 | 409,544,157 | 232 |
| Core | amd64 | 389,619,157 | 232 |

On Linux, the writer reopened every archive and verified all member digests. An independent `unzip -tq` and extraction followed. Each ZIP matched its outer SHA-256 digest. Every file listed in `SHA256SUMS` passed `shasum -a 256 -c`. The four extracted ISOs passed the original checksums and byte-for-byte comparisons with the build originals. These are private developer previews. Mac and Windows extraction, vendor hypervisors and public distribution remain unverified.

#### Booting the extracted ISOs

On December 25, 2026 UTC we [extracted each ISO from its ZIP](BUILD.md#test-a-private-zip-after-transfer) on Linux and checked the ISO digest before and after two boots. Each QEMU guest started with fresh UEFI state, a read-only USB mass storage device on an emulated xHCI controller, no network adapter and no writable system disk.

| Edition | CPU | Offline boots | Extracted ISO SHA-256 |
| --- | --- | ---: | --- |
| Desktop | arm64 | 2 of 2 | `9f5d0e171c861da7c0efcb66acee02c68f6da46777c435d9066e4bb8f6ef0db5` |
| Desktop | amd64 | 2 of 2 | `26dbaf11ddc58f74281d7f288dfcbe672466ad824a007d79d044f967008f3cf7` |
| Core | arm64 | 2 of 2 | `8e5f3f540cf713f8107163223acc2a559206a1f11887993501fa38ec685f602d` |
| Core | amd64 | 2 of 2 | `d457b763b9ca158c2cd995e703d9218b7f11755f9477f6299c0f7451d4737a7e` |

All eight sessions confirmed the removable USB source, completed the guest report and clean base checks and reached the console or LXQt desktop. The [live test](tests/boot.py) confirmed offline operation. This exercises the files a developer transfers. Physical USB boot, native Mac and Windows extraction, Parallels, VMware and Hyper-V still need direct testing.

### Private previews with VM Check

On December 27, 2026 UTC, we built [four unsigned previews](https://github.com/blastoinc/os/pull/163) from [the same commit](https://github.com/blastoinc/os/commit/d35a7bcd4fe937418f32bc860b8402161c289906). All four booted offline in QEMU, installed to a new virtual NVMe disk, accepted two owner sign-ins and restored a Btrfs checkpoint. Each image carries `blasto-hw 0.6.2-1`. For a first [Parallels or VMware trial](docs/VM-TRIALS.md), use ARM64 on Apple silicon or x86-64 on an Intel Mac.

**Before installation** we ran `blasto-guest` and `blasto-install --preview`, cancelled the installer and repeated both commands. The reports matched. The target had no partitions and Linux reported zero completed writes or discards before and after cancellation. In Desktop we left every product skipped, reached the final review and verified that Install stayed disabled with an empty confirmation. In Core we cancelled at the terminal prompt. These results concern fresh disks. They do not establish that an unfamiliar disk is safe to erase.

**In the live Desktop** we opened Blasto VM Check through its installed launcher with the guest desktop API. Copy put the seven lines of the command-line report on the guest clipboard. We checked Refresh, another copy and Escape. A separate run checked the report with the installation disk attached. Core kept the command-line tool. No product account or external service was involved.

**Display identification has a limitation in these ZIPs.** On both Desktop builds the report showed `Graphics | unknown` even though the desktop worked. The DRM card pointed at the PCI transport, with `virtio_gpu` bound to a child. We tested USB clicks and typing at 1280 × 800, at 800 × 600 and back at the original size. Both channels of the emulated audio device passed the separate tone check. Check the screen and input devices on the intended host.

**After installation** we started each guest from disk twice. Common Apps opened for the first Desktop sign-in and stayed closed on the next. We returned to the live ISO to test cancellation and confirmed recovery, then signed in from disk again. The system change was gone and the owner's home file survived.

#### Five offline starts per preview

Each value is elapsed seconds in QEMU software emulation. Setup includes the initial preview, cancellation and installation. Recovery uses the live ISO of the same edition. Totals sum the five displayed values. These measurements include guest startup, checks and shutdown. They exclude image building, downloads and optional app installation. See [the budget](PLAN.md#time-and-budget) for the separate estimate of hands-on time.

| Guest | Setup | First sign-in | Second sign-in | Recovery | Restored start | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core x86-64 | 388.7 | 67.8 | 79.7 | 92.0 | 66.2 | 694.4 |
| Core ARM64 | 402.2 | 125.7 | 115.4 | 112.1 | 101.8 | 857.2 |
| Desktop x86-64 | 783.0 | 120.4 | 106.6 | 131.6 | 117.7 | 1259.3 |
| Desktop ARM64 | 1095.3 | 164.8 | 137.7 | 179.2 | 153.9 | 1730.9 |

#### Image preparation and checks

We used an offline package cache. The table gives the installed package count, the number of regular installer files compared against a fresh staging directory, and elapsed seconds for each preparation run. Both live starts used the finished ISO. These four starts per build are separate from the NVMe trial.

| Guest | Packages | Installer files | Provision | Offline disk | Live 1 | Live 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core x86-64 | 325 | 52 | 212.8 | 51.9 | 72.3 | 78.7 |
| Core ARM64 | 324 | 52 | 393.1 | 81.7 | 79.0 | 83.1 |
| Desktop x86-64 | 692 | 61 | 514.0 | 111.0 | 136.7 | 108.9 |
| Desktop ARM64 | 690 | 61 | 828.7 | 151.3 | 194.2 | 174.8 |

We read every ZIP member back, checked its manifest and extracted the ISO for the disk trial. The installer bytes and modes matched. The kernel, BusyBox and 49 x86-64 or 48 ARM64 modules matched Debian packages. The EFI boot program matched a separate GRUB build. These checks support review of the selected files. A digest match alone cannot authenticate a publisher.

| Preview file | ZIP bytes | SHA-256 |
| --- | ---: | --- |
| Core x86-64 ZIP | 390,693,926 | `467a2053f287692b274cde0329e7556a0a02e4bf0115916a8fb234f8015bfc7e` |
| Core x86-64 ISO | — | `8500819ba585f81f67cea48ac32cedbb6f61eb95193fc2629e16e6c82d8307d1` |
| Core ARM64 ZIP | 410,246,189 | `3adb7e887f8eb69dab5d4ef1af3ccf76d9953631442c6424479ecfc9c1f7e732` |
| Core ARM64 ISO | — | `677b36c042beaaa1ee62d39b608fa55c78995c51618c5b18eea7f14312717aae` |
| Desktop x86-64 ZIP | 796,754,456 | `cef59b4fdf5f77d11b84638f7e12ea4b422bbc26d020706eeb57d8aabf8efb73` |
| Desktop x86-64 ISO | — | `13dd018b7a8ed50fc97d1b20083d1f2c3e7471d214daa9a6aba84c12d1c99c03` |
| Desktop ARM64 ZIP | 803,256,860 | `84571db10d6cd7efc77107fff3e3a61d7e7d195ee2be283bedc3c80d5b597dc1` |
| Desktop ARM64 ISO | — | `d64d9ed1211aebabb3cb279773593c1f9fd00dd2194b65002202dd2f90b48332` |

These are private development artifacts. Real Parallels Desktop, VMware Fusion, VMware Workstation, Hyper-V, physical USB boot, Windows dual boot and signing remain open. The [ARM64 host test](#windows-setup-advice-on-a-native-arm64-host) used a different commit and software emulation.

### Private previews with Common Apps

On December 25, 2026 UTC, we made four new [VM preview ZIPs](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc). Each ISO first passed two offline UEFI optical boots in QEMU. After packing, the tests reopened and extracted the ZIP, checked the file list and digests, and compared the extracted ISO byte for byte with the booted file. The two Desktop builds included the SVG loader and VM power defaults.

| Edition | CPU | Build | ZIP bytes | ISO SHA-256 |
| --- | --- | --- | ---: | --- |
| Core | x86-64 | [7bd79f5](https://github.com/blastoinc/os/commit/7bd79f5bbe83f4fc32ec32d4e1e38a1d18c9f691) | 389,906,065 | `7609166dcc542e58169abf67a1ec6fc438d014e997c28d2f952fd7271ec93581` |
| Core | ARM64 | [94f79e1](https://github.com/blastoinc/os/commit/94f79e1b91fa524cade0ebeddb6cef596d61de8d) | 409,734,798 | `7fc4c402fca01f4d52076afd34f15cfeb08214038de6b407f0271c07b8836813` |
| Desktop | x86-64 | [a17c043](https://github.com/blastoinc/os/commit/a17c0435a6be5c44b2c0d443f54b9d8d34632422) | 795,971,484 | `91a0dc9a3309e21428adaaff1fdcfa94b42af7814e45008807dd45286e1833bf` |
| Desktop | ARM64 | [a17c043](https://github.com/blastoinc/os/commit/a17c0435a6be5c44b2c0d443f54b9d8d34632422) | 802,551,697 | `a8b3088c4c9bb43bde6534162633e7b299da3a0ab75345d33418bf8c49c53ce5` |

Each Core ZIP listed 232 file checksums and each Desktop ZIP listed 471. We then ran the [new file check](release/preview.py) separately on the initrd read back from each archived ISO. All 30 installed Common Apps files matched the originals in contents, permissions, ownership and link count. The native catalogs had the expected ELF architecture. The [source recheck](release/INVENTORY.md#recheck-after-adding-common-apps) covers these builds and the two CLI containers.

All four ZIPs are private and unsigned. Each contains the standard VM installer. Windows dual-boot media are separate. A successful local extraction cannot establish compatibility with a commercial hypervisor.

## Booting exported disks

On December 26, 2026 UTC we used the [private Common Apps preview](#private-previews-with-common-apps) on a Linux amd64 host. The [export test](DOWNLOADS.md#boot-the-converted-disks-in-qemu) installed each edition once per architecture on a blank virtual disk, creating the standard Btrfs layout. We used a locked, unprivileged preview account and kept the guests offline. The installer and ISO were absent from each converted disk boot.

| Edition | CPU | Virtual capacity | Converted disk formats | Disk boots passed |
| --- | --- | ---: | --- | ---: |
| Core | amd64 | 4 GiB | QCOW2, VMDK, VHDX, VDI | 8 of 8 |
| Core | arm64 | 4 GiB | QCOW2 | 2 of 2 |
| Desktop | amd64 | 8 GiB | QCOW2, VMDK, VHDX, VDI | 8 of 8 |
| Desktop | arm64 | 8 GiB | QCOW2 | 2 of 2 |

Each conversion passed a virtual size and guest-visible sector comparison. QEMU used new UEFI variables for each format and presented it to Linux through VirtIO. A new QCOW2 overlay accepted writes. The first boot wrote files in the test user's home and in `/var/tmp`. The second boot found both files. Both starts checked the Btrfs mounts, EFI filesystem, account restrictions and installed tools. The Desktop tests also checked the graphical session. The overlays passed disk checks after both boots. The ISO, original disk and each conversion retained their checksums.

These were private format tests. The test disks were discarded. No test covered native import, a vendor-specific controller, a physical host or the [Mac and Windows products](docs/VM-TRIALS.md). A supported download also needs a clean first-start experience and the [release checks](DOWNLOADS.md#release-gate).

### Two independent copies of each QCOW2 disk

On December 26, 2026 UTC we ran a [separate first-start test](DOWNLOADS.md#check-two-copies-of-a-vm-disk) after four new installations from the [Common Apps preview](#private-previews-with-common-apps). Each installed disk was powered off and converted before its first start. Two independent QEMU guests shared that read-only copy. Each had its own write overlay and firmware settings.

| Edition | CPU | Disk boots passed | Different machine IDs between copies | Same ID and home file after restart |
| --- | --- | ---: | --- | --- |
| Core | amd64 | 4 of 4 | Yes | Both copies |
| Core | arm64 | 4 of 4 | Yes | Both copies |
| Desktop | amd64 | 4 of 4 | Yes | Both copies |
| Desktop | arm64 | 4 of 4 | Yes | Both copies |

All eight guests had a valid machine ID and a D-Bus link to it. Each began without the test file, wrote its own and kept it across shutdown. We also checked the offline Btrfs mounts, locked account restrictions and Desktop sessions. The guest checks retained no machine IDs or comparison values. The test does not qualify a disk for public reuse. Accounts, other identifiers, random seeds, logs and first sign-in still require [release review](LICENSING.md#before-distributing-an-image).

### Two independent copies of every planned format

We installed the [VM Check previews](#private-previews-with-vm-check) on four fresh disks. For each guest, the [copy test](DOWNLOADS.md#check-two-copies-of-a-vm-disk) converted the disk and compared the sectors and virtual size with the installed source. We started two writable copies of every planned format in offline QEMU, shut each one down and started it again. All **40 starts** passed.

| Guest | Disk formats | Copies | Starts | Elapsed seconds |
| --- | --- | ---: | ---: | ---: |
| Core x86-64 | QCOW2, VMDK, VHDX, VDI | 8 | 16 | 1315.3 |
| Core ARM64 | QCOW2 | 2 | 4 | 730.7 |
| Desktop x86-64 | QCOW2, VMDK, VHDX, VDI | 8 | 16 | 2406.0 |
| Desktop ARM64 | QCOW2 | 2 | 4 | 1409.3 |

Within each installation trial, each new copy had its own machine identity, including across formats. Each copy started without the other copy’s file and retained its own identity and home file after a restart. We used fresh UEFI variables and a private overlay for each copy. The comparison ran in memory. No machine IDs or guest console logs are included here.

Each elapsed time includes setup, conversion, the two starts per copy and the final file checks. Some jobs ran together, so adding the rows overstates the wait. QEMU presented each disk through VirtIO. These checks do not cover native import into a Mac or Windows VM product or authorize distribution of installed disks.

## Live VM advice

On December 25, 2026 UTC, [Blasto VM Check](INSTALL.md#inspect-a-vm-before-setup) ran without administrator access on Core media [built from this revision](https://github.com/blastoinc/os/commit/dbd73f845215aaddd346c9f0fc758639b02ed974). Each offline QEMU guest booted twice from a read-only optical drive with no hard disk. Both runs reported the missing disk. A separate install used one new 4 GiB virtual disk with 512-byte logical sectors.

| Check | amd64 | arm64 |
| --- | --- | --- |
| Storage driver reported before setup | `nvme` | `virtio_scsi` |
| No partitions seen, suggested installer preview | Passed | Passed |
| Owner install and first boot from disk | Passed | Passed |
| Partitions detected when booted into recovery | Occupied | Occupied |
| Restore, owner sign-in and disk consistency check | Passed | Passed |
| Files verified in each new [private test folder](DOWNLOADS.md#make-a-private-vm-test-folder) | 232 | 232 |

The report never authorizes a write. These checks cover the terminal command on Core. They do not establish a boot or installation on Parallels, VMware or Hyper-V. Record the guest report together with the actual hardware and host results when testing a new VM product.

### Virtual disk model checks

The [updated live report](https://github.com/blastoinc/os/commit/184a886ac18a78a1007679a15dd0a957960a387a) checks the virtual disk model on Parallels, VMware, Hyper-V and VirtualBox. The [36 model cases](spec/install-guest-model.blastospec) use simulated sysfs data and include absent fields, conflicting observations, malformed strings and comparisons with the installer’s existing model rules. The [40 guest report cases](spec/install-guest-check.blastospec) also ran on both CPU targets. Missing attributes now produce a model warning when a platform requires them. No raw model, vendor or serial is printed.

Two fresh Core builds from the pinned Debian inputs used `blasto-hw` 0.5.0-1. Each booted once for provisioning and once offline. After two diskless optical boots, the test attached one blank emulated 4 GiB NVMe disk for setup and recovery.

| Core | Disk before setup | Recovery report | Installed and restored boots | ISO SHA-256 |
| --- | --- | --- | --- | --- |
| amd64 | Preview | Occupied | Passed | `25daf91ec7a743fdf9dc78058060af610b35eac506b7e2fc3508ec025be6c6a6` |
| arm64 | Preview | Occupied | Passed | `fa26cf262bc33d458e1231592876f11d11abb7ce914f0d1cef42b9ca99d5c216` |

Both runs checked the mounted root, separate home subvolume, EFI partition and NVMe driver before and after rollback. The final disk checks and media checksums passed. QEMU uses its own test disk rules. The commercial VM checks above still need direct testing on each host product.

## Kernel driver files

The [four private previews](#private-previews-with-common-apps) used Debian kernel package version `6.12.122-1`. On each architecture the Core and Desktop lists matched. The [file check](DOWNLOADS.md#inspect-a-local-kernel) compared each live kernel with its root copy and examined 50 driver names per ISO. For loadable modules it checked the CPU, kernel version and module name, then compared the early copy where present.

| Selected driver names | amd64 | arm64 |
| --- | --- | --- |
| NVMe and SATA (`nvme`, `ahci`) | Early | Early |
| VirtIO PCI | Built in | Built in |
| VirtIO block and SCSI | Early | Early |
| Hyper-V bus and storage | Early | Early |
| VMware PVSCSI | Early | Absent |
| VMware VMXNET3 and SVGA, Hyper-V network, DRM and keyboard | Module | Module |
| Intel `i915` | Module | Absent |
| `amdgpu`, `nouveau`, `xe` | Module | Module |
| `iwlwifi`, `ath10k_pci`, `ath11k_pci`, `brcmfmac`, `mt7921e`, `rtw88_pci`, `rtw89_pci` | Module | Module |

Read the full inventories for [Core amd64](evidence/drivers/core-amd64.json), [Core arm64](evidence/drivers/core-arm64.json), [Desktop amd64](evidence/drivers/desktop-amd64.json) and [Desktop arm64](evidence/drivers/desktop-arm64.json).

**Try NVMe first on ARM64.** This kernel lacks VMware PVSCSI. Even an early driver cannot guarantee firmware will boot a particular disk. See the separate [QEMU controller trials](#guest-storage-controllers).

**Physical Wi-Fi is unverified.** All four reports had an empty list of installed packages named `firmware-*`. Record the adapter model, required firmware, association and reconnection on each real computer. No device, physical GPU or commercial hypervisor passed a test just by appearing in the file inventory.

### Storage drivers for the installed system

On December 28, 2026 UTC, we read the installed boot archives from all four [0.6.4-1 previews](docs/PREVIEW-064.md#check-the-files). The [installed driver check](DOWNLOADS.md#check-the-drivers-copied-to-disk) compared 35 distinct module files in each archive, including the dependencies of the selected drivers. Each file matched the copy on the root filesystem, its guest CPU, module name and kernel version. Each report includes the SHA-256 of the ISO and the installed initramfs.

| Preview report | Debian kernel | Included | Built in | Omitted | Absent |
| --- | --- | ---: | ---: | ---: | ---: |
| [Core x86-64](evidence/drivers/installed-064/core-amd64.json) | `6.12.122+deb13-amd64` | 17 | 1 | 0 | 0 |
| [Desktop x86-64](evidence/drivers/installed-064/desktop-amd64.json) | `6.12.122+deb13-amd64` | 17 | 1 | 0 | 0 |
| [Core ARM64](evidence/drivers/installed-064/core-arm64.json) | `6.12.122+deb13-arm64` | 16 | 1 | 0 | 1 |
| [Desktop ARM64](evidence/drivers/installed-064/desktop-arm64.json) | `6.12.122+deb13-arm64` | 16 | 1 | 0 | 1 |

All four had Btrfs, NVMe, AHCI, VirtIO block and SCSI, and Hyper-V storage. VirtIO PCI was built into both kernels. VMware PVSCSI was absent on ARM64. The 18 names in this table concern disk startup. The earlier table covers the live environment. These file checks leave firmware, device binding and [each host installation](docs/VM-TRIALS.md) unverified.

### Offline Wi-Fi firmware check

On December 25, 2026 UTC the [firmware checker](docs/WIFI-FIRMWARE.md) on an amd64 Linux build host used the `non-free-firmware` indexes from the Debian 13 release dated November 21. We tried all five example filenames with **both** CPU catalogs. Ten preparations and ten offline checks succeeded. Both catalogs selected the same architecture-independent (`all`) packages, version `20250410-2`. Each offline check authenticated the indexes, matched the package digest and found the requested regular file and its package notice.

| Exact file under `/usr/lib/firmware/` | Debian package | Package bytes |
| --- | --- | ---: |
| `iwlwifi-ma-b0-gf-a0-89.ucode` | `firmware-iwlwifi` | 16,693,476 |
| `ath10k/QCA6174/hw3.0/firmware-6.bin` | `firmware-atheros` | 29,474,828 |
| `brcm/brcmfmac4350-pcie.bin` | `firmware-brcm80211` | 5,379,304 |
| `mediatek/WIFI_RAM_CODE_MT7922_1.bin` | `firmware-mediatek` | 19,598,740 |
| `rtw89/rtw8852a_fw.bin` | `firmware-realtek` | 2,859,648 |

On December 26 we installed a fresh Core build with `blasto-hw` 0.6.0-1 on a disposable Btrfs disk for each CPU. The first owner boot had no network and one extra read-only data disk containing the Realtek package and indexes. Each guest verified that copy. Both rejected a one-byte change to a private copy and a missing filename. Neither installed the package. The package audit passed, and the owner signed in again without the data disk. The two guest disks passed `qemu-img check`.

This checks the offline tool in QEMU. It cannot show that a particular device loads the file, that Wi-Fi works or that we can redistribute a package. The OS images contain neither the optional firmware downloads nor the private test drive.


### Wireless firmware names in two Debian kernels

For a specific missing file, search the [declarations table](evidence/drivers/wireless-declarations.csv) for the exact name reported by the kernel. Check the [offline firmware guide](docs/WIFI-FIRMWARE.md) before downloading anything. A module can name many alternatives, load a different version or construct a board name at runtime. **No physical adapter was tested.**

On December 27, 2026 UTC we compared 27 selected drivers and helper modules per CPU from Debian `linux-image-6.12.122+deb13-*`, version `6.12.122-1`. The kernel package hashes matched those in the Core and Desktop preview inventories. We checked the [amd64](evidence/drivers/wireless-modules-amd64.csv) and [arm64](evidence/drivers/wireless-modules-arm64.csv) modules with `modinfo -F firmware`. Both architectures gave the same results.

| Result for a distinct declaration with 0.6.2-1 | Count | What we observed |
| --- | ---: | --- |
| Verified | 90 | The offline checker found the exact regular file and copyright notice in the authenticated package. Two files are in Debian main and 88 in non-free-firmware. |
| Link refused | 19 | The requested Broadcom name was a symbolic link in `firmware-brcm80211`. The checker refused all 19. |
| Other package | 1 | The only match for `brcm/brcmfmac43456-sdio.bin` was `raspi-firmware`, outside the supported set. |
| Pattern | 11 | These names contain a wildcard. We did not guess the filename. |
| No exact match | 59 | No entry in the tested non-free-firmware file index and neither of the two specific Atheros USB names checked in main. We did not search all Debian components. |

The module tables count all **183 declarations** from 12 modules on each CPU. The other 15 reported none. Intel's `iwlwifi` repeated `iwlwifi-sc-a0-hr-b0-93.ucode` and two MediaTek names appeared in both `mt7921e` and `mt7921u`. Counting each string once gives **180**. This sample measures file lookup only.

We read the 19 link texts as archive metadata and confirmed that each named a different regular Cypress file in the same package. We gave each [target name](evidence/drivers/wireless-targets.csv) separately to the offline checker. Both CPUs verified all 19 targets. No filesystem links were followed. The original 19 requests failed on 0.6.2-1.

#### Broadcom requests with 0.6.3-1

On December 27 we repeated the [19 original requests](evidence/drivers/wireless-targets.csv) with the 0.6.3-1 [checker](scripts/blasto-firmware) and [policy](src/firmware-action.blasto). We used the same signed Trixie 13.8 indexes and [Debian package](evidence/drivers/wireless-packages.csv), `firmware-brcm80211` version `20250410-2`. We ran the amd64 binary directly and the arm64 binary under QEMU user emulation on the same Linux build host.

Each CPU prepared a folder from the authenticated files for `brcm/brcmfmac4356-pcie.bin`. With downloads disabled, all 19 requested links and all 19 separate regular targets passed. Each CPU rejected the other CPU’s package index and a one-byte change to its own copy of the package. The [new check](docs/WIFI-FIRMWARE.md#broadcom-and-cypress-files) compares names and link text inside the archive and requires exactly one owner for each path. We did not install or distribute firmware. These results leave the 0.6.2-1 media and the physical Wi-Fi requirement unchanged.

#### How the files were checked

We authenticated the Debian security index dated December 26 and the Trixie 13.8 indexes dated November 21. For each CPU we checked the kernel archive against the security package list. The module paths in the tables are relative to `kernel/drivers/net/wireless/`. We read the files without loading modules. The [input hashes](evidence/drivers/wireless-inputs.csv) identify the catalogs, kernel packages and checker programs. The [package table](evidence/drivers/wireless-packages.csv) lists the six architecture-independent packages and the counts of matching declarations, excluding the separate target checks.

We used [blasto-hw 0.6.2-1](https://github.com/blastoinc/os/commit/6195b548ca32c8b5ec1a55fcde9970c393aed079) on an amd64 Linux host, running the ARM64 policy executable through QEMU. After checking the package hashes we disabled downloads in the test process and called the checker’s verification routine for each candidate. Each CPU used its own package indexes. The real Atheros preparation test also rejected the opposite CPU’s main index and a changed package byte on each target.

#### Atheros and Realtek inside installed Core

| Private test ISO | Bytes | SHA-256 |
| --- | ---: | --- |
| amd64 | 389,818,368 | `7b8a23e08fb12b2b8c0ca889117f56361a10ea5c9aec6a59172b71ffa686e3e5` |
| arm64 | 409,331,712 | `30c856277978ccb0680b09b145f04ba2d070937b763a897b898847b7c7afc0ca` |

On each architecture, we installed Core from the test ISO on a new 4 GiB virtual disk. We signed in offline. A separate read-only disk held both packages and their indexes. The installed checker verified the AR7010 and AR9271 names and the Realtek `rtw89/rtw8852a_fw.bin` file. It refused an altered copy of each package, a missing name and an Atheros request with the Realtek indexes. Neither package was installed. Both package audits were clean, both owners could sign in after we removed the test disk and both virtual disks passed `qemu-img check`. These are QEMU results. The packages remain separate from the OS.

## Guest storage controllers

The earlier five-disk [controller test](DOWNLOADS.md#storage-controller-tests) booted the Core ISO on each QEMU architecture with five labeled scratch disks and no network. It checked each visible filesystem label against its Linux driver in sysfs. All ten source disk hashes matched after shutdown.

| Emulated controller | amd64 | arm64 |
| --- | --- | --- |
| VirtIO block | Read | Read |
| VirtIO SCSI | Read | Read |
| NVMe | Read | Read |
| AHCI SATA | Read | Read |
| VMware PVSCSI | Read | **Unavailable** |

The initial ARM64 test stopped at the PVSCSI disk. The second check confirmed that PCI device `15ad:07c0` was present but unbound. Debian's arm64 kernel 6.12.122 lacked the `vmw_pvscsi` module and the guest could not read that label. Test NVMe first on Apple silicon. The QEMU results cover storage discovery only. The real VMware, Parallels, VirtualBox and Hyper-V tests remain open.

### Where the NVMe vendor appears

On December 29 we booted each original [0.6.4-1 Core ISO](docs/PREVIEW-064.md#check-the-files) offline in QEMU with one disposable NVMe disk. Both Linux guests reported the same model through `lsblk` and the kernel. Neither exposed a disk vendor. Both exposed a PCI controller with class `010802`, IDs `1b36:0010` and driver `nvme`. The host reported the disk as read-only and recorded zero writes and discards. Both guests reported `ro=0`, so we relied on the host counters to check for writes.

The [VMware NVMe examples](spec/install-vmware-nvme.blastospec) use synthetic devices to exercise the separate VMware identity check. Debian's `pci.ids` database from June 9, 2025 lists VMware's controller as `15ad:07f0`. On a second boot of each ISO, we checked all seven links between the namespace, driver, PCI bus and controller. The updated identity check refused both QEMU devices, including with a VMware model supplied as a test input. Both probes again recorded zero writes and discards. Keep the [Fusion and Workstation runs](docs/VM-TRIALS.md) open until the actual guests complete setup and recovery.

### VM Check with a PVSCSI controller

On December 28 we booted both original [0.6.4-1 Core ISOs](docs/PREVIEW-064.md#check-the-files) and repeated the test on temporary copies. Each guest had no network and one read-only 4 GiB virtual disk behind an emulated VMware PVSCSI controller. The temporary copies used the [updated reporter](https://github.com/blastoinc/os/blob/2913a47ea7f643e7b616cb36c3a9c31b89b46fdc/installer/guest_report.py) and the program built from the [updated Blasto policy](https://github.com/blastoinc/os/blob/2913a47ea7f643e7b616cb36c3a9c31b89b46fdc/src/guest-check.blasto). We checked the kernel, root filesystem and every other startup file against the original.

| Guest | PCI driver | Original VM Check | Updated VM Check |
| --- | --- | --- | --- |
| ARM64 | None bound | No virtual disk detected. Check the controller and disk attachment. | No disk detected. A VMware PVSCSI controller has no driver attached. Try NVMe in a new VM. |
| x86-64 | `vmw_pvscsi` | Attach a writable virtual disk. | Attach a writable virtual disk. |

On ARM64, the controller was visible but the disk was absent in both runs. The additional advice does not establish which disk is connected. On x86-64, both runs identified the disk size, 512-byte logical sectors and the read-only flag. The virtual disks remained read-only with no blocks allocated. We did not attempt installation.

For [a new VM](INSTALL.md#prepare-a-virtual-machine), start with a blank NVMe disk if the VM product offers it. Check the disk again before installing. These four boots used QEMU software emulation. [Fusion and Workstation](docs/VM-TRIALS.md) need separate installations.

### Seven disks and two SCSI optical drives

On December 27, 2026 UTC, the seven-disk test booted the original [private Core ISOs](#private-previews-with-a-disk-check-indicator) with the standard optical drive. Each guest then read the 53C895A and SAS1068 test disks as well as its previously supported disks. The two LSI models used `sym53c8xx` and `mptsas`. We set a nonzero address on the SAS controller and a different one on its disk. The amd64 guest read seven labels and the arm64 guest read six. The latter reported the same unbound PVSCSI device. All 14 disk files kept their original SHA-256 hashes.

The installer must also read its own disc **before** the full system is available. In a separate [early discovery test](INSTALL.md#check-early-scsi-media-discovery), we used each controller as the only optical drive, one at a time. Direct kernel loading bypassed the firmware's choice of boot device. With the original early drivers, Linux timed out waiting for the disc in all four tests. Adding the matching drivers let Linux read `/dev/sr0` and start the live overlay in each case.

To check the [driver change](https://github.com/blastoinc/os/commit/7dcd665874f61f2e814dc87a1c469ca4f44663f8), we rebuilt the early archive from each Core filesystem and inserted it in a private test copy. The existing modules kept their order and contents. Both copies passed the two direct discovery tests and booted twice with the standard UEFI optical setup.

| CPU | Increase in compressed early archive | SHA-256 of the rebuilt test ISO |
| --- | ---: | --- |
| amd64 | 93,027 bytes | `58019bbdae02b5a96a8727d3a1095667205750e9d36a66cc2907e9fc72f902e3` |
| arm64 | 76,199 bytes | `796d734e224c06e0edaad6b36a08c31dc67ab20fee8399ba6eba6da809f62cdb` |

**Keep the standard optical drive for boot.** With only an LSI optical device attached, OVMF and AAVMF both entered the firmware shell on both models. The Linux drivers load later. Neither these checks nor the separate disk label tests establish a writable installer target, a vendor VM result or physical support.

## Starting and recovering from a virtual disk

On December 25, 2026 UTC the [firmware test](https://github.com/blastoinc/os/commit/987ff86dc1cd9c8bef21a9a122f3b5b57c515791) tried a single disposable EFI disk in each QEMU VM. The [installation exercise](INSTALL.md#test-a-storage-controller) used separate 4 GiB disks, an offline Core ISO and a local administrator. Each pass includes confirmation, an installed boot without the ISO, a cancelled and a confirmed restore and a second installed boot. On both installed boots the check matched the Linux driver, serial, 512-byte logical sectors, EFI partition, root UUID and Btrfs root and home subvolumes.

| QEMU controller | amd64 OVMF | arm64 AAVMF |
| --- | --- | --- |
| VirtIO block | GRUB started. [Default installation tests](#virtual-disk-installation) passed. | GRUB started. Default installation tests passed. |
| NVMe | GRUB and install through restore passed | GRUB and install through restore passed |
| VirtIO SCSI | GRUB and install through restore passed | GRUB and install through restore passed |
| AHCI SATA | GRUB and install through restore passed | UEFI shell after installation and on the marker disk |
| VMware PVSCSI | UEFI shell on the marker disk | Skipped, no guest driver |

[Both NVMe runs](https://github.com/blastoinc/os/commit/ec218af91e1ca8d99e1199cf201447154f3eb094) passed after correcting the test to read the unpadded sector size. [AHCI on amd64](https://github.com/blastoinc/os/commit/ae2c8ef1f25b51e77808656b0b0e4117f1a791b9) and [VirtIO SCSI on arm64](https://github.com/blastoinc/os/commit/6f6ca569c173ba7b9a97e118688254085e4ee372) passed as well. These runs used the [earlier Core media](https://github.com/blastoinc/os/commit/6cfdf1c0eaad36554d3ce534134f39b38824b1e9). The current installer excludes the two configurations that reached the UEFI shell.

The first amd64 SCSI installation booted but recovery refused the disk. A separate timing test observed a blank GPT label for the system partition before udev finished. Recovery now waits up to 30 seconds for the device queue before checking the parent, labels, filesystems and mount state. Missing metadata still blocks recovery. A [fresh amd64 SCSI install](https://github.com/blastoinc/os/commit/987ff86dc1cd9c8bef21a9a122f3b5b57c515791) with this change passed. The owner authenticated, the expected driver was present on both boots and the final image check found no errors. The firmware results apply only to the tested QEMU configurations. Mac, Windows and physical hardware still need direct tests.

### Desktop on an NVMe disk

On December 25–26, 2026 UTC, we extracted the [four private previews with Common Apps](#private-previews-with-common-apps) on Linux. The [storage trial](INSTALL.md#test-a-storage-controller) used two emulated CPUs, 4 GiB of RAM, one new 24 GiB NVMe disk and no network adapter. It drove the real graphical installer, signed in as the owner, restored the first checkpoint from the matching Core ISO and signed in again.

| Guest | Live boot and setup | First disk boot | Core recovery | Restored disk boot | Total elapsed |
| --- | ---: | ---: | ---: | ---: | ---: |
| x86-64 | 16m 55s | 2m 35s | 1m 47s | 2m 02s | **23m 20s** |
| ARM64 | 26m 02s | 3m 22s | 2m 30s | 3m 48s | **35m 45s** |

Each disk boot checked the NVMe device, Btrfs mounts, EFI partition, user login and installed software. Common Apps appeared once on the first sign-in. It stayed closed after recovery and reopened on request. Both disk checks passed and the ISO digests stayed unchanged.

These are single automated runs with QEMU TCG on a shared host. Timings include each guest startup and shutdown, with the final disk check in the total. Each duration was rounded independently. They exclude downloading and extracting the ZIPs. Measure [hands-on time separately](docs/VM-TRIALS.md) on Mac and Windows.

### One Desktop ISO for setup and recovery

On December 26, 2026 UTC we verified each [private Desktop ZIP and ISO](#private-previews-with-common-apps) on a Linux amd64 host. Each [single-ISO trial](INSTALL.md#test-setup-and-recovery-with-one-desktop-iso) used an offline QEMU guest with two emulated CPUs, 4 GiB of RAM, UEFI and one blank 24 GiB NVMe disk. No Core ISO was available to the test.

| Guest | Graphical setup | Start from disk | Restore from Desktop ISO | Restored start | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| amd64 | 835.4 s | 106.6 s | 119.8 s | 106.7 s | 1170.8 s |
| arm64 | 1184.5 s | 139.2 s | 160.6 s | 140.9 s | 1627.8 s |

Each test created a local owner, ejected the ISO and signed in. We saved a test file in home and another under `/var/tmp`. The same verified Desktop ISO then started LXQt with the occupied disk attached. Inside each recovery session we checked the read-only optical media and the live overlay. The test listed checkpoints, cancelled a restore and confirmed the rollback from the live command line.

After shutdown, both guests started from disk again. The owner could sign in and reach Common Apps. The previous root was retained. The home file remained and the later change to `/var/tmp` was gone. The disk check passed and each ISO retained its original checksum.

Each duration includes guest startup and shutdown. The total includes the test program’s checks and uses unrounded times. These are single QEMU trials. They do not predict the speed of Parallels, VMware, Hyper-V or physical hardware.

### Desktop on SATA and VirtIO SCSI

On December 26, 2026 UTC, two more [storage trials](INSTALL.md#test-a-storage-controller) used the same private ISOs, one new 24 GiB disk each, two emulated CPUs, 4 GiB of RAM and no network. On x86-64 we used the graphical installer with SATA. On ARM64 we ran the terminal installer from Desktop with VirtIO SCSI. Each test confirmed the expected driver inside the installed and restored system.

| Guest and controller | Live boot and setup | First disk boot | Core recovery | Restored disk boot | Total elapsed |
| --- | ---: | ---: | ---: | ---: | ---: |
| x86-64, AHCI SATA | 15m 57s | 2m 22s | 1m 27s | 1m 51s | **21m 39s** |
| ARM64, VirtIO SCSI | 18m 20s | 2m 22s | 1m 55s | 2m 57s | **25m 35s** |

The signed-in owner saw Common Apps once. After recovery the guide stayed closed until we reopened it. We checked the window in each guest and inspected both captures per platform. The [capture test](tests/desktop_frame.py) waits for a complete image if the emulated display is still blank. Both installations passed the mount, boot and disk checks. The ISO digests matched before and after the tests.

Each time is one automated QEMU trial under shared host load. Totals include the final disk check and use unrounded timings. They exclude downloads and ZIP extraction. Differences between rows cannot establish which controller or interface is faster. VirtIO SCSI is separate from VMware PVSCSI.

## Emulated Ethernet adapters

On December 25, the [Ethernet checks](DOWNLOADS.md#virtual-ethernet-tests) at [6da9704](https://github.com/blastoinc/os/commit/6da9704c8d34e746e5c143b634c7a2a254bc88c8) used both rebuilt Core ISOs under QEMU. Five adapters were attached at once. Each had an independent, restricted IPv4 network with no default route. Both guests booted from the live ISO, reported carrier and obtained a dynamic lease on every subnet, then shut down.

| QEMU adapter | Observed Linux driver | amd64 | arm64 |
| --- | --- | --- | --- |
| VirtIO network | `virtio_net` | Passed | Passed |
| Intel E1000 | `e1000` | Passed | Passed |
| Intel E1000E | `e1000e` | Passed | Passed |
| VMXNET3 | `vmxnet3` | Passed | Passed |
| Realtek RTL8139 | `8139cp` | Passed | Passed |

These results apply to the QEMU device models. VMware, Parallels, Hyper-V, VirtualBox and physical adapters still require direct tests. See [installed networking](#installed-guest-networking) for separate DHCP and rollback results.

## Virtual disk installation

Development tests on December 25, 2026 UTC installed LXQt from the read-only ISO into a new 8 GiB VirtIO disk and booted it offline with the ISO ejected. Both QEMU guests used two virtual CPUs and 2,560 MiB RAM. The amd64 run used the CLI and the arm64 run used the [graphical installer](evidence/arm64/installer.png). Both reached the desktop on the installed disk.

Both guests then booted the matching Core ISO, verified a checkpoint, cancelled a restore and completed a confirmed restore. After reboot, the desktop came back, the home marker survived and the newer system marker was absent. These first Desktop runs preceded the APT hook integration. The [isolated APT tests](RECOVERY.md#apt-transaction-checkpoints) cover a failing package transaction separately. See [how to reproduce installation and recovery](INSTALL.md#reproduce-the-checks).

A second run installed Core from the terminal on new 4 GiB virtual disks for amd64 and arm64. Both passed confirmation cancellation, installation, an offline boot, recovery from Core media and a second offline boot. The tests checked Btrfs mounts, the EFI partition, the APT hook configuration, a clean package audit and removal of the live installer and its sudo rule. Both mounted a writable restored system and kept changes in home. These runs used the initial checkpoint.

The [disk replacement test](tests/replace-vm.py) disconnected the verified 4 GiB VirtIO disk as setup began writing. QEMU attached an occupied replacement with the same capacity, slot and serial. Linux assigned it a new disk sequence on both CPUs. In these runs amd64 used a different device name and arm64 reused the original name. Both installers stopped. After shutdown a strict full-disk comparison found the replacement images unchanged. These are simulated hot removals of disposable virtual devices.

### Progress before the first disk write

We installed Core and Desktop with the [disk check](INSTALL.md) in four offline QEMU guests. We also tested all four [private dual-boot kits](WINDOWS.md) with a simulated Windows disk. The terminal printed each 5% step. The graphical test checked the visible fraction against the text and captured the meter during each installation. The screen can skip intermediate values if the next read completes before a refresh.

Each of the three disk columns counts distinct progress updates observed during a single check. The whole disk belongs to the ordinary install. The next two columns belong to a separate install beside the Windows fixture.

| Installer | CPU | Whole disk | Blasto boot partition | Blasto system partition | Windows kit entries checked | Ordinary trial |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Terminal | amd64 | 20 | 20 | 20 | 233 | 7m 46s |
| Terminal | arm64 | 20 | 20 | 20 | 233 | 10m 03s |
| Desktop | amd64 | 20 | 5 | 19 | 472 | 18m 23s |
| Desktop | arm64 | 20 | 1 | 20 | 472 | 23m 15s |

The four ordinary installations started from disk, cancelled a restore, rolled back a Btrfs checkpoint and started again. The final column measures elapsed time for that entire ordinary trial, including the checks within each guest and shutdown, using whole-second timestamps. It excludes the build, file transfer and Windows fixture. Each guest used two emulated CPUs. Core used a blank 4 GiB VirtIO disk with 2,560 MiB of RAM. Desktop used a blank 24 GiB NVMe disk with 4 GiB of RAM. All four final image checks passed. These machine times cannot predict the hands-on work needed on other hosts.

The four dual-boot tests checked cancellation and a wrong code before writing. Every changed disk cluster stayed within the two reserved partitions. We confirmed the default EFI selection before and after rollback. The Core trials also tested occupied space and power loss during installation on each CPU. The kit checks rejected a one-bit change to each extracted ISO.

These tests cover the [synthetic Windows fixture](#windows-dual-boot-fixture). The default EFI entry runs a test program. Real Windows startup and physical dual boot remain open.

#### Private previews with a disk check indicator

On December 26, 2026 UTC we tested four [standard builds](https://github.com/blastoinc/os/commit/1764dfaa70eb6a79720d67f1594be762778657b2) with the `blasto-hw` guest package at `0.6.1-1`. Each optical image booted twice without networking before we made the [private transfer ZIP](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) on Linux. We extracted each archive, checked the file hashes, compared the ISO with the original and verified that the guide explains how to restore from that ISO. File counts exclude the checksum list itself.

| Edition | CPU | ZIP size | Files checked | Installation ISO SHA-256 |
| --- | --- | ---: | ---: | --- |
| Core | amd64 | 372.3 MiB | 232 | `d2aa69d766f4c27d0245df413e521be3a153af2083cdcf6ba084ab7279332738` |
| Core | arm64 | 390.9 MiB | 232 | `37b88af12df7e17c0705bef34df7be38a4370055161dd2eb15066ef4371f8a38` |
| Desktop | amd64 | 759.4 MiB | 471 | `ee7d0f6072a538efe6f7c1c11d221142466829df2daa269bf90442ac106a350b` |
| Desktop | arm64 | 765.4 MiB | 471 | `9b38412878ee9ac316e16629b7b4597e9c0d85b8b82d54574d10bdd2ee426c3c` |

| Standard archive | ZIP SHA-256 |
| --- | --- |
| `blasto-core-amd64-preview.zip` | `878b845c8c4c5967c6ea42b2afc8c793b6298ed3ac80f0a1aee5e3cd27996e47` |
| `blasto-core-arm64-preview.zip` | `e2667d9ec5818ad48b2c814eb35b6015d381a94e66a446ef641e2f2cf48cf9b5` |
| `blasto-desktop-amd64-preview.zip` | `a11551f70dbce3fca7ed2a0165a7da100deeea1e114ebf290d755ed8167a079b` |
| `blasto-desktop-arm64-preview.zip` | `6aaf9ad15c8d44acb0a5727091919f36a695895e4364836a58c8bbcbfc3b38f3` |

On each Desktop ISO we repeated the [input, display and sound test](BUILD.md#test-desktop-input-and-sound). USB clicks and typing passed in the original mode, at 800 × 600 and after restoring the original mode. Both channels of the emulated audio device carried the 440 and 880 Hz tones in sequence.

The four installation tests above used the same verified ISO bytes. Both Desktop guests recovered with their own [Desktop ISO](#one-desktop-iso-for-setup-and-recovery). The Core guests used their original Core ISO. These builds remain unsigned and private. The checksums identify the test inputs and cannot authenticate a publisher. The separate Windows kits are excluded.

### Cancellations and disks the installer refused

The read-only preview can report **no partitions** on a disk that still contains data. To test that case we put a single nonzero byte at the very end of a 4 GiB virtual disk. The live check offered a preview. After confirmation the installer checked the disk, reported 95% as its last completed interval and refused to partition it. **The final byte remained intact on both CPUs.**

On December 27, 2026 UTC we started a fresh Core guest for each row on each architecture with the [private Core ISOs](#private-previews-with-a-disk-check-indicator). The [amd64 observations](evidence/amd64/disk-decisions.csv) and [ARM64 observations](evidence/arm64/disk-decisions.csv) cover 16 starts and 18 temporary disks. Both CPUs gave the following results.

| Test disk | Live guest advice | Installer result |
| --- | --- | --- |
| Empty 4 GiB, cancelled at the prompt | Preview | Cancelled before the full disk check |
| 4 GiB with one byte at the end | Preview | Found data during the full disk check and stopped |
| One existing partition | Occupied | Refused at preview |
| Two disks, one containing data | Multiple | Refused at preview |
| Read-only disk | Read-only | Refused at preview |
| 4,096-byte logical sectors | Unsupported sectors | Refused at preview |
| 4,095 MiB | Too small | Refused at preview |
| 131,073 MiB | Too large | Refused at preview |

Each offline VM used QEMU software emulation, two virtual CPUs, 2,560 MiB of RAM, fresh UEFI variables, a read-only virtual CD and new sparse VirtIO test disks. QEMU presented each drive with 4,096-byte physical sectors. The logical size was 512 bytes except in the 4,096-byte test. Capacity was 4 GiB per disk unless specified. All disks used the [normal installation path](INSTALL.md#inspect-a-vm-before-setup).

We used a [test launcher](https://github.com/blastoinc/os/blob/685e0d70a84295428f9612aa92ff6f1d590a0064/tests/install-vm.py) with a local harness that attached temporary raw files in place of its usual QCOW2 target. The two-disk test included a second drive with the same final-byte marker. The existing partition test used an MBR with a single 4 MiB partition.

We checked the advice in `blasto-guest`, ran `blasto-install --preview` and then tried `blasto-install --preview-account` in each disposable VM. We closed the input stream without confirming, except on the synthetic final-byte disk. No personal or physical disk was attached. Immediately before shutdown we read QEMU's block statistics for every target. QEMU recorded no writes, failed or invalid write attempts, or discards. After shutdown `qemu-img compare -s` matched each disk with its independently prepared reference.

The CSV records one row per disk. `highest_progress` gives the largest completed 5% interval and is zero if the scan never began. Read totals include the guest's other disk reads. A cancelled prompt returns success without installing. These checks cover refusal and cancellation. They leave [Windows dual boot](#windows-dual-boot-fixture), successful installations and other VM products to separate tests.

## Windows dual-boot fixture

### Windows partition reservation

The [Windows Server 2022 job](https://github.com/blastoinc/os/actions/runs/51810576911/job/160174412719) ran the [Storage provider test](tests/windows/test.ps1) on a new 96 GiB VHDX. It refused the initial request for 32 GiB and left the original partitions intact. The test harness then shrank the temporary NTFS volume from 91 GiB to 57 GiB. The wizard reserved 32 GiB beginning at 58 GiB. The marker file, NTFS health, existing partition records and recovery partition at 92 GiB passed their checks. The wizard leaves resizing to the owner in Windows Disk Management.

Windows wrote `0xffffffff` for the length of the protective MBR partition. The first Linux inspection rejected this disk. The [corrected parser](https://github.com/blastoinc/os/pull/72) recognizes that Windows value and the exact protective span. It still validates both GPT copies. The [detached disk check](tests/windows/InspectVhdx.py) read the Windows-generated metadata and reproduced the wizard’s installation code.

| New partition on this VHDX | Explicit zero blocks | Unallocated space | Mapped payload |
| --- | ---: | ---: | ---: |
| Boot | 32 MiB | 96 MiB | 0 bytes |
| System | 32 MiB | 32,608 MiB | 0 bytes |

These counts describe the virtual disk file. Another volume may retain data in freed space. The live installer still reads every byte of both reservations and refuses nonzero data.

### Offline boot and recovery

A separate [QEMU exercise](WINDOWS.md#reproduce-the-offline-vm-exercise) used the C# planner’s test geometry and code. Each synthetic 256 GiB GPT disk had a Windows-style EFI partition, Microsoft Reserved space, a test NTFS volume, a recovery marker, a 16 GiB reservation and additional unallocated space.

| Core and Desktop guests | amd64 | arm64 |
| --- | --- | --- |
| Preview, cancellation and incorrect code | Zero target writes | Zero target writes |
| Ten-second default choice | GNU EFI sample reached | GNU EFI sample reached |
| Choose Blasto, sign in, use sudo and check mounts | Passed | Passed |
| Restore the initial checkpoint and boot, retaining the home marker | Passed | Passed |
| Default boot after restoration and original firmware entry byte comparison | Passed | Passed |

The first amd64 trial caught Debian’s cloud-image initramfs growing the root partition on boot. The installer now sets `/etc/growroot-disabled` before checkpoint creation. On clean reruns every changed qcow2 cluster remained within the two Blasto partitions after setup, both boot choices, restoration and both post-recovery boots. The test data outside included both GPT copies and the Windows EFI volume. The root marker disappeared on restore. The separate home file survived.

The [Desktop review](evidence/windows/dual-review.png) and [confirmation](evidence/windows/dual-confirm.png) were captured from the live amd64 VM. Both Desktop guests completed the GTK flow and reached the desktop with the local owner before and after restore. The four tests used the same six phases and each checked the disk write map after every phase. Eight GTK layout checks covered normal and larger text at 640×448, 800×568, 814×648 and 1280×800.

Both Core interruption tests seeded old data in one reservation and confirmed that setup stopped before writing to the disk. On a fresh fixture the harness cut power during Debian file copying, verified the original firmware boot choice, tried the partial disk again and checked that no further sectors were written. The original choice booted again on each CPU.

The sample at the Windows Boot Manager path is an independent Debian GNU EFI program. No Windows system booted in these tests. Windows 10/11, real C: shrinking, BitLocker configurations, vendor hypervisors and physical hardware remain unqualified.

### Paired Windows kits

All four private [Windows kits](WINDOWS.md#build-one-windows-kit) were rebuilt from [the corrected Windows MBR parser revision](https://github.com/blastoinc/os/commit/9786946ecbb4503d4d078e9516cfec3a6059c04c). For each kit the builder inspected the ISO, matched it to its guest, compiled the wizard and checked its embedded digest. A separate extraction verified the ZIP, the inventory checksums and the compiled Windows resource using Mono. The same media check accepted each original ISO and refused a copy with one bit changed. These sizes identify local test builds. Future builds can differ.

| Edition | Windows guest CPU | ZIP bytes | Files verified against the manifest |
| --- | --- | ---: | ---: |
| Desktop | x86-64 | 795,970,444 | 472 |
| Desktop | ARM64 | 802,304,886 | 472 |
| Core | x86-64 | 389,876,371 | 233 |
| Core | ARM64 | 409,787,018 | 233 |

All four rebuilt ISOs passed the six boot and recovery phases above. Each Core ISO also passed five interruption and refusal checks. That gives 34 QEMU phases across the four kits. A final read of the retained ZIPs verified their SHA-256 checksums and both embedded files against the build records. The four inventories covered 1,410 files in total.

The EXE is unsigned. Checking the ISO digest detects a mismatched disc but does not authenticate the EXE or the ZIP. The Windows wizard was never run against a personal system disk.

## Installed guest networking

On December 25, 2026, the [isolated network test](INSTALL.md#test-the-installed-network) used a new Core owner account and a restricted QEMU network on each architecture. The live install and recovery environments had no network device. The test changed the simulated Ethernet address between the installed boot and the restored boot.

| Installed system check | amd64 | arm64 |
| --- | --- | --- |
| Detect the expected VirtIO adapter and obtain a dynamic IPv4 lease | Passed | Passed |
| Cancel once, restore the Btrfs checkpoint and sign in again | Passed | Passed |
| Detect the replacement adapter and obtain a dynamic IPv4 lease | Passed | Passed |
| Default route on the restricted network | Absent | Absent |

### Simulated Wi-Fi after installation and recovery

On December 25, 2026 UTC, the [offline Wi-Fi test](INSTALL.md#test-simulated-wi-fi) ran against the [preview ISOs](#booting-the-extracted-isos) in two fresh Desktop VMs. QEMU attached no Ethernet or host wireless device. Before each exercise the guest saw only loopback. Debian’s `mac80211_hwsim` module supplied two simulated radios. NetworkManager used temporary profiles for one WPA2 access point and one client.

| Guest | Installed Desktop | After Core recovery | Final disk check |
| --- | --- | --- | --- |
| amd64 | Connected and reconnected | Connected and reconnected | Passed |
| arm64 | Connected and reconnected | Connected and reconnected | Passed |

The [test](tests/virtual_wifi.py) verified the active access point’s address, network name and advertised WPA2 capabilities through NetworkManager. It checked that neither IPv4 nor IPv6 had a default route. It removed the profiles, unloaded the module and confirmed that no radio remained. The same steps ran again after restoring the Btrfs checkpoint.

The test exercises local association and reconnection. It does not measure throughput, internet access, signal quality, roaming, suspend and resume, or physical firmware support.

### Public Debian updates

The [manual internet check](INSTALL.md#run-the-internet-test-on-github) passed on both Core guests on December 25, 2026. Both jobs built [the same source revision](https://github.com/blastoinc/os/commit/cd2730838185bb371bfa4037bf3b32da970d5914) on fresh Linux runners and verified two live ISO boots. The installer and recovery ISO ran offline. The installed system received a different virtual Ethernet address after Btrfs recovery.

| QEMU guest | First installed boot | Restored boot | Core ISO SHA-256 |
| --- | --- | --- | --- |
| [amd64](https://github.com/blastoinc/os/actions/runs/51809821173/job/160171982603) | All four checks passed | All four checks passed | `414ecdd117c111bcbf5db3cb86b6d03f98f7160433986d73aa4aa5f3f6fcb082` |
| [arm64](https://github.com/blastoinc/os/actions/runs/51809823877/job/160171994341) | All four checks passed | All four checks passed | `42abd60b3dc83959edaa9122b0bfeecdfa71e080fbd668637f0543d07231a10b` |

Each connected boot obtained a DHCP lease and resolved its gateway. The [guest test](tests/installed-network) then verified four operations.

1. Resolve `deb.debian.org`.
2. Retrieve the signed Trixie release over HTTPS using the normal guest trust store.
3. Refresh signed APT indexes for Trixie, updates, security and backports.
4. Simulate an upgrade and confirm a clean package audit.

An earlier local amd64 attempt resolved the mirror but failed to reach HTTPS. The hosted runs confirm the public route in that environment. They left package versions unchanged. Physical Wi-Fi and vendor hypervisors still need direct tests.

### Debian package upgrade and rollback

Both [manual upgrade tests](INSTALL.md#upgrade-one-debian-package-and-roll-back) ran on fresh hosted Linux runners on December 25, 2026. They built the [same source revision](https://github.com/blastoinc/os/commit/97453b49ba27f25cf89dbff77f0ea48a4e979bbc) and booted each live ISO twice. After offline setup, each Core VM used Debian's signed public indexes to install `iotop-c` from Trixie and upgrade only that package from Trixie backports. Each APT operation created a separate verified Btrfs checkpoint.

| QEMU guest | Stable | Upgraded | After rollback | Core ISO SHA-256 |
| --- | --- | --- | --- | --- |
| [amd64](https://github.com/blastoinc/os/actions/runs/51817402005/job/160196203710) | `1.30-1` | `1.33-1~bpo13+1` | `1.30-1` | `91b570298ec3835656b8f384e84893ba7ffb0c3c466cc1ffb7a38c155e87171f` |
| [arm64](https://github.com/blastoinc/os/actions/runs/51817405123/job/160196213307) | `1.30-1` | `1.33-1~bpo13+1` | `1.30-1` | `dc3e60e7234c92c92799fbfc75bdbead86852d851f38f4a31e5f3f7ebfd2db72` |

The recovery ISO ran offline and selected the checkpoint immediately before the upgrade. After reboot, the version matched the stable release. The [guest check](tests/online_upgrade.py) matched SHA-256 hashes for the original executable and the full dpkg status file. The home record survived and a system marker written after the checkpoint disappeared. The installed and restored guests both passed DNS, HTTPS, signed index refresh and upgrade simulation. Each virtual disk passed `qemu-img check`.

This exercise covers one real package change on Core. See the separate [kernel recovery test](#installed-kernel-recovery). A major Debian release upgrade and physical hardware still need direct verification.

### Signed Debian packages on an isolated network

On December 25, 2026, the [local mirror test](INSTALL.md#test-a-local-debian-mirror) used fresh installed Core guests on [amd64](https://github.com/blastoinc/os/commit/af1d8fa4e8cd3db3aaf9c7a18baa998880120981) and [arm64](https://github.com/blastoinc/os/commit/684271abb1a8f8f098afaeec0c8c81f42bea64d8). Both guests refreshed Debian's signed trixie, trixie-updates and trixie-security indexes through a restricted QEMU adapter. Each simulated an upgrade, verified a Btrfs checkpoint through the installed APT hook, installed and ran Debian's `tini` 0.19.0 and passed `dpkg --audit`. Neither guest had a default route. The test used separate APT source lists and package caches.

After restoring the initial checkpoints, both guests signed in again with the mirror disconnected, matched their original package database checksums and confirmed that `tini` was absent. Both disk checks passed.

An earlier ARM64 attempt installed the package and completed recovery but dropped into the initramfs shell while opening the console on the final boot. The successful repeat used single-threaded CPU emulation. The emulator paused briefly during the recovery step to manage build-host memory. These are functional tests. The original boot failure remains unexplained.

The guest-only mirror supplies one installable package. The [public network test](#public-debian-updates) covers a separate route. A full upgrade and wireless hardware still need verification.

## Desktop owner sign-in

The [local sign-in page](evidence/amd64/local-login.png) was exercised inside both Desktop installers in QEMU on December 25, 2026 UTC. Each used a fresh 8 GiB virtual disk. The amd64 test used the base Desktop selection. The arm64 test included signed data-only Vibe and Pulse packages plus the Bots, Command Center and general signup links. Both guests required a password on the serial console and virtual keyboard. Each reached LXQt, authenticated with `sudo` and passed the package checks after installation and again after restoring its initial checkpoint. Neither serial log contained the generated password. No trial was activated.

## Common Apps after installation

The [owner guide](INSTALL.md#choose-common-apps) was tested in disposable UEFI QEMU guests with no network adapter. The two Core ISOs and x86-64 Desktop used [682b28b](https://github.com/blastoinc/os/commit/682b28b0d694dffe2c6efff266c5a4101b5140ee). ARM64 Desktop used [adcadcd](https://github.com/blastoinc/os/commit/adcadcdd917e4be445f1c74c4a7257fa15d68ddf) with the same installer and catalog.

Each test used a blank system disk, the matching Core recovery ISO and a separate read-only disk with Debian’s signed Trixie index and the test packages. The test first tried the public sources offline. It checked that the failed refresh left no package changes or download cache, then temporarily changed its Debian source to the local copy inside the guest. It restored the normal sources before recovery.

| Edition | CPU | Installation ISO SHA-256 | Owner check |
| --- | --- | --- | --- |
| Core | x86-64 | `f3c129a37979a662711c8894cccc42e3383e8847479a2d32f07f9f2deadaf84c` | htop |
| Core | ARM64 | `9edba9f5e774a62cb8d02c52f5b226f3fe2c4317e1acf80737b2f6df18400bb9` | htop |
| Desktop | x86-64 | `2fb64bac4938cf02a1c3fb8ca2c24c7b745892ae2e49d15141917086e9792375` | Calculator and shortcuts |
| Desktop | ARM64 | `612903426c04e1059ff725290ba496862042af4b6ee3bc771263a796ddf83f9a` | Calculator and shortcuts |

In each VM the test signed in as the owner, checked the available apps, skipped the guide, cancelled at the final prompt and then approved an installation. The test verified htop 3.4.1-5 on Core or galculator 2.1.4-2 on Desktop, the pre-install Btrfs checkpoint and the original package state after booting from a restore. Home files survived. The cache held no downloaded files after restoration. All four virtual disks passed `qemu-img check`.

On Desktop the test installed the OS through GTK. Cancelling the Firefox shortcut left it absent. Approving it added the shortcut offline for the bundled Firefox ESR. The test also verified the selected launcher after installing Calculator through the terminal. The guide opened at first graphical login and stayed closed at the next one until opened manually.

The preview inspection matched all 30 copies of the app guide files in those ISOs against the staged scripts and matching native Blasto catalogs. Core has six files and Desktop has nine per CPU. The guide runs after installation. It is absent from the live desktop.

For each CPU we also checked the 15 graphical launcher names from the native catalog against Debian 13.8’s signed `Contents` index. We verified package checksums, extracted each launcher and applied the guide’s file and entry checks in a temporary directory, using the extracting user as the test owner. All 30 files contained an `Exec` entry. The two bundled applications came from the Desktop build inputs. The others came from Debian main.

### Install Chromium and open the shortcut

On December 25, 2026 UTC, we started a disposable copy of each restored Desktop guest and used [Common Apps](INSTALL.md#choose-common-apps) to select **Browse the web**, **Chromium** and **Add to desktop**. The tests drove the GTK controls and approved the package prompt through the LXQt authorization agent. Debian's signed packages came from the read-only test disk. Both VMs remained offline.

We checked `chromium` 156.0.8078.79-1~deb13u1 with `dpkg --verify`, checked package consistency and verified the user's executable shortcut matched Debian's launcher byte for byte. The temporary package cache contained no files. We removed the test source, used `gio launch` on the shortcut and verified the Chromium window title on a local HTML page. Both disposable disks passed `qemu-img check`. This tests the installed launcher and browser. It does not measure internet performance.

An earlier ARM64 run reached the authorization prompt but timed out before confirming the installation. We repeated the graphical step from a clean copy of the previously restored system with more time for keyboard input and installation.

### Install htop from Debian online

On December 25, 2026 UTC, we ran [the connected test](INSTALL.md#run-the-internet-test-on-github) with `package_check=apps` at [fb8df88](https://github.com/blastoinc/os/commit/fb8df882ac06a220bf3fbc9e0e23963ca841191f). Each Core VM used the owner CLI, cancelled the first installation, installed htop from Debian on the next attempt and checked the APT checkpoint. After a Btrfs restore and reboot, each VM had the original packages and retained the owner's home files. Both guests verified public DNS, HTTPS, signed package indexes and an upgrade simulation before and after recovery.

| Core guest and job log | Installation ISO SHA-256 |
| --- | --- |
| [x86-64](https://github.com/blastoinc/os/actions/runs/51848623224/job/160295961380) | `a18b8113d5bff61da8e46780b8ca03a1b6be787fb0701431c2bda52b721b208d` |
| [ARM64](https://github.com/blastoinc/os/actions/runs/51848633447/job/160295993518) | `7804749967290ae59200725b88434798491f85d2527770f7d5c36c33cf55c136` |

### Package estimates

We simulated APT with the package lists from each new image and Debian 13.8 main for that CPU. Each missing catalog app resolved on its own and all missing apps resolved together, with no removals and no recommended extras. The [size table](INSTALL.md#how-much-space-to-allow) sums Debian’s archive sizes and the declared installed sizes of new packages. It excludes package indexes, file system overhead and the existing installation. The estimate uses one signed main index. Normal online setup also reads updates and security.

We repeated the Desktop calculation with the [SVG loader](vm/desktop.packages) for the six activity icons. The 16 optional choices together required 359 new packages on x86-64 and 357 on ARM64. Debian reported 537.4 MiB to download and 2,071.1 MiB to install on x86-64, and 498.7 MiB and 2,056.2 MiB respectively on ARM64.

The package estimates alone cannot establish that every app launches, that a public mirror is reachable or that a commercial VM host is supported.

## Encrypted storage package checks

On December 25, 2026 UTC, the [package preparation checks](BUILD.md#encrypted-storage-packages) passed for both Trixie architectures. The three archives totaled 930,800 bytes for amd64 and 893,180 bytes for arm64. Both sets contained `cryptsetup-bin` and `libcryptsetup12` at `2:2.7.5-2` with `systemd-cryptsetup` at `257.13-1~deb13u1`. All six files matched the signed Debian index and passed the independent checksum readback. These are host package checks. They do not exercise storage encryption, account login or recovery.

## Encrypted home installation

On December 25, 2026 UTC, both Core terminal installers created a password-protected owner and a separate LUKS2 home volume on a fresh 12 GiB QEMU disk. Each guest prompted for the unlock passphrase before the owner password, accepted a fresh administrator authentication and created a new system checkpoint. The tests verified the Btrfs mount, the mapper device and its backing partition, the volume identifiers and package state. The two credentials were generated independently and neither appeared in the serial output.

The Core recovery environment restored the initial system while the home volume stayed locked. Each installed guest then accepted the original credentials, kept a file in the user's home, matched the recorded mount and unlock configuration and created another checkpoint. Both virtual disks passed an offline image check.

An earlier amd64 setup stopped before formatting home because the mapper check relied on a parent name missing from the device listing. The successful runs verified the device numbers and the kernel's mapping and backing device information instead. These checks cover [encrypted home](RECOVERY.md#encrypted-home-and-rollback) in the virtual installer. The system, EFI, logs and Docker storage remain unencrypted.

Both Desktop installers then passed the same test on new 12 GiB QEMU disks using the graphical interface. Each selected encrypted home, Docker and optional apps. The owner could cancel service setup and retry a client download without repeating the completed service step. The installed and restored systems verified the home mapping, the saved file and package state. Neither test unlocked home during system recovery. All four disks passed `qemu-img check` after shutdown.

| Storage-enabled private test ISO | SHA-256 |
| --- | --- |
| Core amd64 | `73682b154e7b03ab8a02ece25f2827303239e95ab803c14a6bfc716965663231` |
| Core arm64 | `45f6d221c3e2b01f34087e4817ecd0d2e07603a33a6b3bce34cd9a335c34c95e` |
| Desktop amd64 | `a92276c0948b8bfe032a15557bdc8cff14cb3ef9b5854a5c7546ccccbb0bcca7` |
| Desktop arm64 | `22e5b61320383d98cb01a9fc9eaf2743a8fe62a9122d16f563a2640088f9a13f` |

The Core images used [6a280f6](https://github.com/blastoinc/os/commit/6a280f65ea1952531a7259b038d51f6bd0f926e9). The Desktop images used [6d89616](https://github.com/blastoinc/os/commit/6d89616a09a6a9883449e814493b3d4252c8ca78) with an isolated HTTPS service and signed test packages. The test never enrolled an account or started a commercial trial. Standard preview ZIPs remain unencrypted. No Windows reservation, physical disk or commercial VM host was tested here.

## Installed upgrade recovery

On December 25, 2026 UTC, both Core installers set up a local owner on fresh 4 GiB QEMU disks. Each test used a separate temporary local password. Both guests required sign-in and fresh `sudo` authentication. The serial logs contained no echoed password.

| Test with the ISO ejected except for recovery | amd64 | arm64 |
| --- | --- | --- |
| Install version 1 of an offline test package through APT | Passed | Passed |
| Capture a verified checkpoint before version 2 leaves dpkg half-configured | Passed | Passed |
| Boot Core recovery, cancel once, confirm restore and boot from disk | Passed | Passed |
| Confirm version 1, identical pre-upgrade dpkg status checksum and clean audit | Passed | Passed |
| Retain the home marker, discard the failing script's system marker and authenticate again | Passed | Passed |

See the [guest transaction](tests/installed-update) and [reproduction steps](INSTALL.md#reproduce-the-checks). The failure is a local package script returning an error. The tests below cover a separate interruption during APT. Neither test qualifies a Mac or Windows host.

### Signed tool upgrade on an earlier Core installation

On December 27, 2026 UTC, two offline QEMU guests installed **`blasto-hw` 0.6.1-1**, upgraded to **0.6.2-1** and restored the older version. The older package came from the [earlier standard Core media](#private-previews-with-a-disk-check-indicator). The newer package was built from [the firmware change](https://github.com/blastoinc/os/commit/6195b548ca32c8b5ec1a55fcde9970c393aed079). Both runs used a new local owner, a fresh 6 GiB disk and no virtual network adapter.

| SHA-256 input | amd64 | arm64 |
| --- | --- | --- |
| Standard Core ISO | `d2aa69d766f4c27d0245df413e521be3a153af2083cdcf6ba084ab7279332738` | `37b88af12df7e17c0705bef34df7be38a4370055161dd2eb15066ef4371f8a38` |
| 0.6.1-1 package in the build record | `7327ea9b11f108ed08d4488e3f3b32c65d3a175da97bee29a592cc065881a51b` | `ca8ec4dffeb72a1e0a0b4892bd91d3f114bf02ea3fa0c05b18dfa1d2fdc65c1a` |
| 0.6.2-1 package in the test archive | `0dea6540f21b614e40648bd91b65d58e6b886898c1a9a4c7c2803036cc8ce18f` | `42bfd12d1c95bb816bf2612af7a8665a942054ccf309be61f6d06b02bd691465` |

The test channel carried a temporary public certificate and the local repository on read-only media. APT rejected it with the Debian keyring alone. A source under `/run` then named that test certificate in `Signed-By`. Both guests verified `InRelease`, simulated a change to exactly one package and reported a new pre-upgrade checkpoint.

After ejecting the archive, both machines booted the upgraded package. In the first trial, `blasto-firmware` and its native `firmware-action` matched the new build. A request for `firmware-ath9k-htc` reached the description step. The test left firmware uninstalled. Each guest booted the original ISO, cancelled recovery once, restored the APT checkpoint and started from disk again. Both original tool hashes returned, the request was refused again, the dpkg status hash matched the pre-upgrade value and the owner's file survived. The later system marker was gone. Package audit and disk checks passed on both CPUs.

We repeated the [five-boot exercise](release/README.md#upgrade-a-previous-core-installation) with another fresh installation on each CPU. This time the guest also checked the content and modes of every installed tool file and the symbolic link destinations against the new package. Both runs passed. Elapsed test times were **10 min 8 s** on amd64 and **16 min 17 s** on arm64, including archive staging and disk checks under shared software emulation. These timings exclude the ISO and package builds. This is a local publisher test. Production signing and delivery over a public update service remain unverified.

### Power loss during APT

On December 25, 2026 UTC, the [interrupted upgrade test](RECOVERY.md#low-space-and-power-loss-during-apt) ran offline on fresh 4 GiB Core disks using the [same ISOs as the setup interruption test](#power-loss-during-setup).

| Observation | amd64 | arm64 |
| --- | --- | --- |
| Runner commit | `d90a6ba` | `4044733` |
| Available data space when APT refused the upgrade | 448 MiB | 448 MiB |
| Version 1, package database and read-only subvolume list unchanged after refusal | Passed | Passed |
| Released reservation, verified a new checkpoint and stopped the VM during version 2 configuration | Passed | Passed |
| Restored version 1, identical dpkg status checksum, clean audit and retained home file | Passed | Passed |
| Found version 2 and the interruption marker only in the displaced system | Passed | Passed |
| QCOW2 consistency checks after the stop and after the restored boot | Passed twice | Passed twice |

The first instrumentation attempt on each CPU missed a signal in buffered APT output. The passing runs signalled through the guest console after flushing the new payload. They cover an abrupt VM stop at that point. They do not simulate lost controller writes, metadata exhaustion or a second interruption during recovery.

### Power loss during restore

On December 25, 2026 UTC, [the interruption test](RECOVERY.md#power-loss-during-restore) stopped a QEMU guest during a Btrfs restore on three independent copies of each CPU's installed Core disk. Both tests used [the same generation of Core media](https://github.com/blastoinc/os/commit/dbd73f845215aaddd346c9f0fc758639b02ed974).

| Point where the VM stopped | [amd64 test](https://github.com/blastoinc/os/commit/e225c7e3e8abdc44c8cbb7661c7dd538ef19a19c) | [arm64 test](https://github.com/blastoinc/os/commit/fe45b1baa54a82c58d49cebc50882c99015f2477) |
| --- | --- | --- |
| Before exchanging the root names | Original active | Original active |
| After the exchange and before sync | Original active | Original active |
| After Btrfs sync | Restored active | Restored active |

**Wait for the restore command to finish.** Immediately after the exchange the running controller saw the replacement root. Read-only inspection after power loss found the original active again on both CPUs. Either whole root can survive that interval. After sync both disks had the restored root.

All six inspections found an intact checkpoint, both sets of boot files, a single writable tree with the later change and the independent home data. The machines booted and accepted the local owner's password. The four with the original system still active completed a retry from Core media and booted the restored system. These results cover QEMU virtual disks. Physical controller caches and drive write ordering remain untested.

## Installed kernel recovery

On both amd64 and arm64, the [kernel recovery test](RECOVERY.md#installed-kernel-fallback) installed Core on a new 8 GiB virtual disk. APT added Debian Linux 6.12.117 alongside the running 6.12.122 from a read-only package disk. Both kernels appeared in GRUB with 6.12.122 first. The test saved a checkpoint with both entries.

| Step | amd64 | arm64 |
| --- | --- | --- |
| Select 6.12.117 from GRUB for one boot and check the running version | Passed | Passed |
| Call the pre-removal hook for the running kernel and verify refusal | Passed | Passed |
| Reboot without input into 6.12.122, then remove 6.12.117 through APT | Passed | Passed |
| Restore from Core live media and boot 6.12.122 with both entries available | Passed | Passed |
| Compare checksums for the menu, both kernels, both initramfs files, both module indexes and dpkg status | Passed | Passed |

The [test](tests/installed-kernel) used a previously published kernel from the pinned Debian index. This exercises a second kernel, menu ordering and rollback offline. Installing a future security update over the network, recovering from an interrupted EFI write and booting with Secure Boot still need separate evidence.

## Power loss during setup

The [first-checkpoint test](INSTALL.md#interrupt-the-first-checkpoint) ran on December 25, 2026 UTC with [these Core ISOs and VM controls](https://github.com/blastoinc/os/commit/6b5a51098c825ff52dd5950773b2b0210fbae9ef). Both QEMU runs used a fresh 4 GiB disk, UEFI firmware and no network. The host paused and terminated the VM when the installer announced the first read-only checkpoint.

| Check after interruption | amd64 | arm64 |
| --- | --- | --- |
| QCOW2 check and read-only FAT check | Passed | Passed |
| Entries on the EFI partition | None | None |
| Retry on a new overlay of the interrupted disk | Refused, contains data | Refused, contains data |
| Logical sectors changed by retry | 0 | 0 |

Both [repeat tests](https://github.com/blastoinc/os/commit/4638bb24e4f00e4dd0f4a2b0a7c27619707fc2bc) required the QEMU process to exit from SIGKILL. They used the same media and reproduced the empty EFI partition, specific refusal and full disk comparison.

Separate fresh installs from the same two Core images completed setup and booted without the ISO. Both the [amd64](https://github.com/blastoinc/os/commit/834fc612b39bfdffce768ef13a152e34dc9745d5) and [arm64](https://github.com/blastoinc/os/commit/d9bbcb3e397d52aa50fa9c324dede0da3f14663a) runs removed the fallback file on the test disk, cancelled a repair, confirmed a repair from live media and booted from the repaired disk. Both final QCOW2 checks passed.

The interruption test covers the checkpoint stage. It leaves an incomplete disk for inspection. It does not prove recovery during a write to the FAT partition or resilience to faults in a physical storage device.

## Missing EFI boot file

On December 25, 2026 UTC, the [EFI recovery exercise](RECOVERY.md#repair-a-missing-efi-loader) passed on two fresh offline QEMU Core VMs at [83933fd](https://github.com/blastoinc/os/commit/83933fd950c063739ed53d01074a0f0eb41cd2ef). Each installer created a 4 GiB virtual system disk with a local owner. The guest saved a copy of the fallback loader and removed it from the 128 MiB FAT partition.

| Check | amd64 with OVMF | arm64 with AAVMF |
| --- | --- | --- |
| Missing file recognized, first repair cancelled | Passed | Passed |
| Confirmed repair added one fallback file | `BOOTX64.EFI` | `BOOTAA64.EFI` |
| Another repair left the file in place | Passed | Passed |
| Boot from disk, sign in and use sudo | Passed | Passed |
| Boot menu, fstab and package database hashes unchanged | Passed | Passed |
| Home and root markers preserved, disk image check clean | Passed | Passed |

These runs used unsigned development media and the current generated kernel menu. They cover a missing file in an intact directory on a healthy filesystem. They do not address file corruption, damaged FAT, Secure Boot or a physical firmware failure.

## Optional products

### Product pages and signed GitHub downloads

On January 1, 2027 UTC, we checked [`e0eacdf`](https://github.com/blastoinc/os/commit/e0eacdf3354360e888a6a6ac6fab8f43c5153398) after [the product links changed](https://github.com/blastoinc/os/pull/290). The [setup screen](tests/installer-ui.py) passed all 32 subsets of the five desktop clients on each of four virtual displays, at both standard and large text sizes. That gives 256 selection checks on the amd64 build host. The displays were 640 × 448, 800 × 568, 814 × 648 and 1280 × 800. With a signed test catalog for each CPU, all 32 choices including Core passed and all 32 requests without Core were refused. A user can still skip products and install the base OS offline.

The build host fetched the [six public destinations](APPS.md#optional-blasto-products) without following redirects. Vibe, Bots, Pulse, Node and Core returned HTTP 200 with the intended product in the page title. The home page returned HTTP 200 and had one `command-center` anchor. The [installed sessions](#installed-product-checks-after-the-link-change) checked Firefox and recovery separately.

**Three signed Node packages passed on the build host.** The [release checker](APPS.md#verify-a-published-debian-package) used a separately obtained [public certificate](https://blasto.dev/blasto-release-key.asc) with file SHA-256 `ef58504b3a527fec2fa33319d2707207308b9b23ac3d3614a3e9133163a17f8f`. It verified each signed checksum list, both listed file digests, the package signature and the Debian package identity, version and CPU. The same lists failed with an unrelated test certificate. None of the three lists contained an ARM64 Debian package.

| GitHub release | CPU | Bytes | Debian package SHA-256 |
| --- | --- | ---: | --- |
| [Node 1.0.0](https://github.com/blastoinc/node-desktop/releases/tag/v1.0.0) | amd64 | 118,377,000 | `72ed964ab4a093d1b6021428052e8d25aa435b9763f3ba8949c2e3ffa5cbab64` |
| [Node 1.0.3](https://github.com/blastoinc/node-desktop/releases/tag/v1.0.3) | amd64 | 118,500,400 | `b8ee993a10005d36dd423650b5fce61d2e56f8b8b94c99be476bafde87e0fc85` |
| [Node 1.0.5](https://github.com/blastoinc/node-desktop/releases/tag/v1.0.5) | amd64 | 118,601,544 | `fe5e7eb101651376d904085301b3aa065c1f95c19f5f5cdd4ac35319917f2d7d` |

The [download name check](APPS.md#verify-a-published-debian-package) selected the signed versioned file for Node 1.0.5. We also ran APT simulations for all three packages using the 692-package amd64 Desktop inventory from [the product page change](https://github.com/blastoinc/os/pull/290). We modeled the service step with test Stack Installer metadata, `libnotify4` and `libnss3`. After that step each client simulation proposed only installing and configuring `node-desktop`.

We inspected the archives without installing or running them. The [Stack Installer](https://github.com/blastoinc/stack-installer/releases), [Vibe](https://github.com/blastoinc/vibe-desktop/releases), [Bots](https://github.com/blastoinc/bots-desktop/releases), [Pulse](https://github.com/blastoinc/pulse-desktop/releases) and [Command Center](https://github.com/blastoinc/command-center-desktop/releases) repositories returned empty public release lists. The [Stack Installer source](https://github.com/blastoinc/stack-installer/blob/b7f93605cf247a833280ed78978584ec92fafc57/src/cli/index.js#L339-L343) supports checking for a saved result. Live setup still needs authorized packages on each CPU, separate service consent and a successful Core installation before the selected clients download.

### Installed product checks after the link change

By 2027-01-01 UTC, **all six Desktop installations and recoveries passed in QEMU** at [`e0eacdf`](https://github.com/blastoinc/os/commit/e0eacdf3354360e888a6a6ac6fab8f43c5153398). We used a new disk for each row and inspected the installed and restored displays. Each test started from firmware four times. The times below are elapsed seconds on the build host.

| CPU | Test | Setup | Install | First login | Recovery | Restored login |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| amd64 | Vibe shortcut | CLI | 2171.3 | 869.0 | 432.9 | 810.3 |
| amd64 | Vibe test client | GUI | 6832.7 | 995.8 | 548.2 | 878.6 |
| amd64 | Unavailable and altered installer | CLI | 2396.8 | 586.4 | 349.8 | 436.9 |
| arm64 | Bots shortcut | CLI | 3745.3 | 1682.4 | 551.2 | 791.1 |
| arm64 | Vibe and Pulse test clients | CLI | 3185.1 | 851.3 | 510.1 | 681.0 |
| arm64 | Unavailable and altered installer | GUI | 4091.7 | 564.4 | 507.3 | 534.2 |

**Graphical test timing.** The first amd64 app selection run reached the disk check and stopped while waiting for the completion screen. The cause remains unknown. On the second attempt the first serial console never signaled readiness within two hours. The third amd64 selection run installed Desktop and completed its first sign-in, then timed out waiting for the recovery console. The first ARM64 browser test timed out waiting for the installer console. For the amd64 graphical selection test and all three ARM64 tests, we used QEMU’s instruction clock (`-icount shift=3,align=off,sleep=off`) during installation, first sign-in, recovery and the second sign-in. These passes do not explain the earlier timeouts or verify ordinary clock behavior. The successful graphical tests recorded fixed startup events before console readiness. From the second amd64 attempt onward we adjusted the test observer in `tests/install-gui-guest.py` to follow visible progress and allow one longer wait during the copy. We kept the same software, installer and two-hour limit per boot. Both graphical tests finished within the original wait. Two ARM64 outage tests stopped before installation finished. The first cause is unknown. On the repeat, the guest failed the assertion for a missing download. The test expected `Product setup unavailable` on a page titled `Setup options unavailable`. We [corrected the assertion](https://github.com/blastoinc/os/pull/313) and kept the checks for zero writes, zero discards and no new partition.

**Firefox.** Both installed and restored sessions opened the [selected product address](APPS.md#verify-the-installed-browser) in the active tab. The x86-64 check used `https://blasto.dev/vibe/` and ARM64 used `https://blasto.dev/bots/`. The guests had no network adapter. These checks establish where the shortcut points. They cannot verify page contents, TLS or service availability.

**App choices.** The [isolated service](APPS.md#exercise-the-whole-flow-in-an-isolated-vm) supplied signed test packages. Declining the service stack, cancelling in Stack Installer and handing off to a browser without a completion record all kept client downloads blocked. When a client download failed, retry kept the record of completed services. Reopening setup preserved the selected clients without repeating service setup.

**Offline fallback.** The [test service](APPS.md#test-an-unavailable-installer) first withheld Stack Installer, then supplied an altered copy. Setup refused each attempt before changing the disk. The owner could skip products and install the base OS on that disk. We disconnected the guest and checked for leftover tools before and after recovery.

**Build checks.** Both editions also completed two live starts per CPU. The table counts installed Debian packages and changed files in the recorded installer inventory relative to [the earlier build](https://github.com/blastoinc/os/commit/f510495159d5ea081313e930d03862b896469160). Start times are in seconds.

| CPU | Edition | Packages | Changed files | Start 1 | Start 2 |
| --- | --- | ---: | ---: | ---: | ---: |
| amd64 | Desktop | 692 | 11 of 62 | 474.2 | 522.9 |
| amd64 | Core | 325 | 9 of 53 | 213.5 | 205.7 |
| arm64 | Desktop | 690 | 11 of 62 | 723.1 | 669.8 |
| arm64 | Core | 324 | 9 of 53 | 475.4 | 398.3 |

The first Core live boot on each architecture reached the overlay, then timed out waiting for the serial device. Serial login failed before the device manager reported startup. A second ARM64 attempt timed out after the device manager started. A third ARM64 attempt at normal scheduling priority also timed out before the device manager reported startup. The first ARM64 Desktop boot also timed out waiting for the serial device. Its serial login failed before the device manager reported startup. We stopped all five stalled test guests and kept the logs. We repeated each affected test with its original ISO. For both ARM64 live images, we set QEMU to advance its clock with emulated instructions (`-icount shift=3,align=off,sleep=off`). Each passed two fresh live boots. The ordinary clock remains unverified for both ARM64 live images. The cause remains unknown.



Both ARM64 Desktop repeats reached LXQt and passed the offline checks. At shutdown, each reported that `/run/live/files` and `/run/live/media` were busy. Both guests powered down. These results leave clean release of the read-only live mounts unverified.

The capture tool moved the pointer on 3 of the 12 screens to wake the display. It did not click. The first amd64 outage screenshot shows the wallpaper before the panel was visible. Both first selection captures show the panel against a black background. Both restored captures show the wallpaper and home folder without a visible panel. The restored images are identical. The two guests have separate boot and console records. The first ARM64 outage capture also shows a panel against black. Its restored frame matches both restored selection images byte for byte. Each run has a separate record. The captures show early desktop startup and cannot confirm a fully drawn desktop. The guest confirmed that LXQt Panel, PCManFM-Qt and Openbox were running at both sign-ins. These captures alone cannot establish that the panel controls worked. These Desktop images include a test certificate and must stay private. Live installation of released software on both CPUs remains [a separate check](PLAN.md#before-item-1--optional-product-setup).

The December tests below record earlier builds. Their trial links predate the current product pages.

### On-demand setup and separate consent

On December 25, 2026 UTC, [isolated Desktop installations](APPS.md#exercise-the-whole-flow-in-an-isolated-vm) in QEMU exercised the product chooser with a password-protected local owner. Only a temporary HTTPS server was reachable. The test ISO held metadata derived from signed packages. The server supplied data-only clients and a simulator for the interactive Stack Installer command. No account, service, cloud resources or trial were created.

| Installer | Client selections | HTTPS requests through recovery | SHA-256 of the private test ISO |
| --- | --- | ---: | --- |
| [amd64 CLI](https://github.com/blastoinc/os/commit/38af5769e45d5604597e20266f0bc19e35bc5cf7) | Vibe | 6 | `e33c4818bccd5236fdf070f2b7a7d3d720fbf8f9f7489e497f3cabf48c1e8024` |
| [amd64 GUI with Docker](https://github.com/blastoinc/os/commit/80d81453b6584286d11bad4226a0e165fa5a344b) | Vibe | 6 | `86a9886dff82c2efeae0ac2a3af7ac2c29c175a79889b8d7cb392d74ddb35898` |
| [arm64 GUI with Docker](https://github.com/blastoinc/os/commit/38af5769e45d5604597e20266f0bc19e35bc5cf7) | Vibe, Pulse | 8 | `db242dd096621845566e72114dfcc24cc447a220c608618522d213a26b23f176` |

1. Previewing Vibe and its signup link made no requests. After disk confirmation, setup fetched two Debian libraries and the Stack Installer fixture. The first installed session had no desktop clients.
2. The owner reviewed the full service list and declined. No services started. Cancelling inside the simulated installer also prevented client downloads.
3. After a successful simulated install, the first Vibe request failed because the server deliberately withheld the file. The owner chose **INSTALL APPS** to retry. APT created a verified Btrfs checkpoint and installed just the selected clients.
4. Restoring the initial system removed those clients. The completed setup record in the separate home volume survived. The owner confirmed the client downloads again without repeating service setup. Both installed sessions checked the selected links, signed in to LXQt and shut down. The final disk check passed.
5. The two graphical runs checked the Docker daemon, Compose, Buildx and the restricted socket after setup and after rollback.

An earlier amd64 run found that APT refused to acquire the local client archive with `--no-download`. The successful runs supplied only verified local files with empty APT sources and ran the transaction in an isolated network namespace.

These tests verify the installer workflow. Real Stack Installer deployments, commercial binaries on each CPU and [trial eligibility and expiry](PLAN.md#before-item-1--optional-product-setup) still require approved releases and a service test account. The standard preview ZIPs offer links only.

### Unsigned development checks

Two private [development builds](APPS.md#unsigned-development-only) exercised the warning, the separate decision to run services and the download boundary. The test HTTPS server was confined to the QEMU network. Neither ISO contained the installer or desktop clients. The base OS and signup preview made no requests.

| Desktop guest | What the owner tested | ISO SHA-256 |
| --- | --- | --- |
| [amd64](https://github.com/blastoinc/os/commit/53b793472cac15dc2c6510e7f702fa25cbe97a26) | Actual Stack Installer, help only | `253d6f30686432b2002e20990edf9d43fe5c8a57669d8cee165b7400a75f14de` |
| [arm64](https://github.com/blastoinc/os/commit/e562013b7038b84a04cf17e17de9f2f15602caa1) | Simulated service consent, cancellation and client retry | `c1c06bdbd7d30ac17f22551219b11d256d31904ba8a4839dafb7b97b73e3963c` |

The amd64 owner declined service setup. Only two library packages and the reviewed Stack Installer were fetched. `blasto-stack --help` opened as the owner before and after Btrfs recovery. There were no service deployments or desktop client downloads. The arm64 exercise used a simulator. Cancelling service setup blocked the client downloads. After a simulated deployment succeeded, the owner could retry an unavailable client without repeating service setup.

A development digest identifies a particular file. It cannot authenticate a publisher. Both tests used disposable disks. They did not start a trial, create an account or test a production service. Trial length remains a service decision.

### Missing or changed installer downloads

On December 25, 2026 UTC, four disposable QEMU Desktop guests [tested a failed product download](APPS.md#test-an-unavailable-installer). Each used an isolated HTTPS fixture. The product and signup previews made no requests. We then selected Vibe. The server first withheld Stack Installer and on retry changed its contents without changing its length. Both attempts stopped before any write or discard to the target. The graphical tests also checked the reset controls. The unsigned tests required renewed development consent.

| Download fixture | Desktop interface | ISO SHA-256 |
| --- | --- | --- |
| [Signed](https://github.com/blastoinc/os/commit/512caa44524651f38465f9ca657a4f949897ce29) | amd64 terminal | `9323dff1b49ce0810cd3fe5c325f478b0ae8bef6b986c63c41fe0c2e5c9522ae` |
| Signed | arm64 GTK | `a83ecc0146221df73a6d462e530815f9d6b341a13c829386ed00f284f8da4862` |
| [Unsigned development](https://github.com/blastoinc/os/commit/a7e746b08a716e42fbca04b739757de0654fc6e4) | amd64 terminal | `eb54e530f7f183e31a5c2ed023464808dd4d0edf55491913f0e5bb4e07cdab82` |
| Unsigned development | arm64 GTK | `0d1964091a703184d41aa621d5eb40a325fc34369c4d635a6a0b69caff51a2c6` |

After declining all products, we installed the base system on the same disk, booted with the virtual network adapter disconnected, restored the installation checkpoint and booted again. Each installed session checked that product tools and pending services were absent. All four virtual disks passed the final consistency check. These tests did not contact the commercial service, enroll a trial or verify a live service outage.

### Earlier offline packaging tests


**Historical packaging results.** The installation tests using product packages on media below predate the [on-demand delivery decision](APPS.md#delivery-requirements). They do not qualify a download or a Core deployment. The current ISO contains no Blasto product packages.

The [Desktop setup tests](APPS.md#tests) cover an empty catalog, multiple signed test packages, per-product opt-out and trial links. Both CPU builds rejected damaged packages, wrong architectures and missing offline dependencies. The CLI and GTK checks exercised cancellation and changes before confirmation. A local substitute verified the browser handoff and a failed launch without contacting the service.

In offline QEMU Desktop guests, the [graphical installer](evidence/arm64/products.png) started with all six rows set to Skip. The amd64 run selected a signed Vibe fixture and the arm64 run selected signed Vibe and Pulse fixtures. Both added the Bots signup, Command Center information and general trial links. The installed guests verified those choices and the absence of other packages after reboot and again after restoring the checkpoint. These early runs preceded the disk binding change. The ARM64 run used a rebuilt Core ISO to correct a checkpoint listing error. The amd64 run used the corrected code on both ISOs.

The fixtures contain test data. They cannot qualify commercial builds, product startup, invitations, entitlement or billing. The service determines whether a trial is available and for how long.

### Installing an app with a trial link

On December 25, the [graphical setup test](https://github.com/blastoinc/os/commit/75ae95ae17f3b93e0cdbbb9dbdb7b8f4e9e97ed2) installed the signed Vibe fixture on amd64 and added its individual trial signup link in one selection. It skipped the Pulse package and added the Bots trial page, Command Center information page and general signup page. Both the first boot and the boot after Btrfs recovery verified the chosen package, the four links, owner sign-in, administrator access and the LXQt panel. The final disk check found no errors. This run used the earlier live filesystem build.

The [ARM64 terminal setup test](https://github.com/blastoinc/os/commit/161faaa67f5f7ee6943abc9d8c8028d239cbf0e6) also installed the Pulse fixture without a Pulse signup link. Both packages, the same four links, owner access and LXQt passed before and after rollback. The final disk check passed.

These tests checked the contents of the menu entries. A follow-up inspection found that both earlier Desktop images lacked the `qtxdg-mat` helper used by `xdg-open` in LXQt. Rebuild the Desktop disk with `qtxdg-tools` before testing a browser launch. Installation and adding a link work offline. Commercial activation requires a separate service test.

### Setup on small displays

On December 25, 2026 UTC the [GTK test](tests/installer-ui.py) ran on an amd64 host with a simulated disk service. Each Xvfb work area passed with the normal font and again with Sans 16. All six product menus started on Skip. Tab reached every product, the general signup option, navigation, account fields and disk confirmation. The product notice was visible on entry. Only the matching disk phrase enabled installation. The test service received one installation request.

| Work area in logical pixels | Window | Branding panel |
| --- | --- | --- |
| 640 × 448 | 600 × 384 | Hidden |
| 800 × 568 | 760 × 504 | Narrow |
| 814 × 648 | 774 × 584 | Full |
| 1280 × 800 | 780 × 620 | Full |

A separate [ARM64 QEMU run](https://github.com/blastoinc/os/commit/643fe2df516f56250c694b64aa587bcf9f4b11c2) used a 1280 × 800 display and fresh Desktop media. Setup created a local administrator and installed signed Vibe and Pulse test packages with signup links for Vibe, Bots and the general catalog plus a Command Center information link. The owner signed in, restored the initial checkpoint from Core media and signed in again. Package checks, shortcuts and the final QCOW2 check passed. No online account was involved. The small work areas still need direct testing on the target VM products.

### Installed trial shortcuts

Rebuilt Desktop disks include Debian's `qtxdg-tools` and `desktop-file-utils` with a user-overridable Firefox ESR default. The [offline browser check](APPS.md#verify-the-installed-browser) launches the installed menu entry under the local owner. No test VM had a network interface other than loopback.

The [amd64 Vibe test](https://github.com/blastoinc/os/commit/c84be81073f2509d593d1b86e3247771b59e3b90) used a signed data-only package plus its signup link. The [arm64 Bots test](https://github.com/blastoinc/os/commit/1b38eadfc6846a1c47fb0ebbca2299991c34932f) used a signup link on a standard ISO without a product bundle. Both tests confirmed the owner, the package and shortcut choices and an actual Firefox process with the exact requested URL. They repeated the checks after restoring the first Btrfs checkpoint.

The first screenshots could capture the blank startup tab. The [stronger check](https://github.com/blastoinc/os/commit/d8a203b63146fe3823f7f5f273f28de15bf13bdf) selects the current address inside the active browser window and compares it within the guest. A fresh installation from the same amd64 test ISO matched `https://blasto.dev/trial/?plan=vibe` before and after rollback. A [fresh arm64 installation](https://github.com/blastoinc/os/commit/0bd2db77b540a3c853881eb00ee98cb632ad4188) from the standard Bots test ISO matched `https://blasto.dev/trial/?plan=bots` on both boots as well. Both virtual disk checks passed.

The browser could not reach the service in these disconnected guests. No account was created, trial started or service response verified.

### Public signup pages

On December 25, 2026 UTC, the [release check](APPS.md#check-public-trial-pages) at [6247325](https://github.com/blastoinc/os/commit/62473254eb49808048fcb357795ea31731681580) used the native amd64 policy on the Linux build host. All four public HTTPS signup pages returned a plan selector. The Vibe signup page also included an invitation field. The [public catalog](https://blasto.dev/api/billing/plans) included Vibe, Bots and Pulse. The service marked its response as a **fallback** and reported a 14-day default at that time. It listed no individual Command Center or Node plan.

The separate offline checks used the native policy for each architecture and simulated changed terms, missing products and unavailable pages. The public check sent no account details, invitation or billing information. No enrollment was attempted. This result cannot establish an individual offer, plan preselection in the browser, signup acceptance, service availability during an outage or expiry after rollback.

#### Trial plan selection in Firefox

We replayed copies of the public signup pages, scripts and fallback catalog in headless Firefox ESR `153.9.0esr-1~deb13u1` on each [live Desktop](#desktop-on-a-firmware-display). Each guest used a local web server, a clean browser profile, no external network and a policy that blocked form submissions. A test script checked the six options, the selected plan and the trial duration in both the heading and the terms.

| Page | Selection in the captured page | With the captured catalog | After changing only the test catalog |
| --- | --- | ---: | ---: |
| General signup | Pulse | 14 days | 9 days |
| Vibe | Vibe | 14 days | 9 days |
| Bots | Bots | 14 days | 9 days |
| Pulse | Pulse | 14 days | 9 days |

All eight observations per CPU matched. The OS sets no duration. The general link did not establish a separate offer for Command Center or Node. Confirm the plan and terms on the service before enrolling. This offline replay did not request an account, submit an invitation, start a trial, grant access or test expiry.

### Private amd64 application startup

On December 25, a separate offline QEMU Desktop test at [the reviewed setup revision](https://github.com/blastoinc/os/commit/dee6c8b5f62a619062ff605bb7a712f3effa4b0b) installed private amd64 builds of Vibe, Bots, Command Center and Node together. A temporary test key authenticated this isolated bundle. The installed system retained the selected packages and links after a confirmed Btrfs restore. This run used the original preview account, before local owner setup was added.

Each application started from its installed desktop entry as an ordinary user in a separate boot of the restored disk. The test matched a new X11 window to an executable installed by the selected package and checked it again after ten seconds. All four passed that startup check.

An earlier run had verified the packages but missed the LXQt panel after recovery. A fresh install passed the desktop and recovery checks. After the four app launches, a second restore on that disk also passed the package, link and panel checks. The cause of the earlier miss remains unknown.

A later [graphical installer test with a local owner](https://github.com/blastoinc/os/commit/18e1b70419e13c9187d3d97bb4619f2823cc55df) ran on a fresh 8 GiB amd64 virtual disk. The [private package exercise](APPS.md#check-private-product-installers) used a signed test bundle with four real applications, each selected from its own row. The test chose a password, signed in, verified the packages and signup shortcuts, cancelled a restore, confirmed a restore and signed in again. The disk passed its consistency check. Each launch then used a new temporary copy of the same restored disk.

| Product | During setup | First boot and restored boot | Window after restore |
| --- | --- | --- | --- |
| Vibe | Install app and Vibe trial signup link | Package and link verified | Passed |
| Bots | Install app and Bots trial signup link | Package and link verified | Passed |
| Command Center | Install app | Package verified | Passed |
| Node | Install app | Package verified | Passed |

The separate general signup link was selected and checked on both boots. No individual Command Center or Node plan was assumed. The test matched the exact link commands and checked that no other optional package or setup link appeared. All four windows belonged to the local owner and to executables from the corresponding package. The guest had only loopback, so no signup or billing request was made.

This covers offline startup only. Pulse, commercial ARM64 builds, product functionality, production publisher signatures, service signup and trial expiry still require qualification. No private packages, account data or test keys are distributed here.

## Developer VM

On December 25, 2026 UTC, the [Docker profile](BUILD.md#docker-engine-guest) passed on amd64 and arm64 in separate QEMU guests. Both had two virtual CPUs, 2 GiB RAM and Debian's docker.io and docker-cli 26.1.5, Compose 2.26.1, Buildx 0.13.1 and containerd 1.7.24.

| Check | amd64 | arm64 |
| --- | --- | --- |
| Build from scratch using local files and the default Buildx builder | Passed | Passed |
| Compose runs the native Blasto adviser as UID 65534 with a read-only root and networking disabled | Passed | Passed |
| Docker starts after reboot without a network interface from the host | Passed | Passed |
| The ordinary preview account cannot write to the system daemon socket | Passed | Passed |

The [test](vm/docker-test) builds a temporary guest image, disables registry pulls, checks the adviser output and removes the image. The preview user can run `blasto-docker` to inspect the local service, plugins and socket permissions. See [installed Docker checks](#docker-selected-during-setup). Rootless Docker, registry publication and the Mac and Windows VM products still need separate tests.

## Docker selected during setup

On December 25, 2026 UTC the [terminal installer](INSTALL.md#optional-docker-engine) installed the seven optional Debian packages from developer media in fresh offline Core VMs on [amd64](https://github.com/blastoinc/os/commit/9451a1fa0dd9fdace2a21968ca5342f1bee7157a) and [arm64](https://github.com/blastoinc/os/commit/25c109a8f368b93b4432789202d8df41a8232936). Both guests used a password-protected owner. The first installed boot and the boot after a confirmed Btrfs restore passed the package audit, local sign-in, administrator and Docker checks. Both disk image checks passed.

The Docker service was enabled. The local user had no write access to the daemon socket and no Docker group membership. `blasto-docker` reported restricted access, `sudo docker version` reached the daemon and the Compose and Buildx plugins reported their versions. These tests used no registry. The [separate rollback exercise](#docker-data-after-an-installed-rollback) checks a real container, image and volume.

### Docker and optional products together

This earlier fixture run predates on-demand distribution. The graphical installer on an 8 GiB QEMU disk kept Docker separate from the product list. Both architectures installed Docker Engine, Compose, Buildx and a signed data-only Vibe package in the same offline transaction. The ARM64 selection also installed a Pulse test package. Both tests added Vibe and Bots trial links, Command Center information and the general signup page. No account was registered or trial started.

The guests signed in with a local password, reached LXQt, passed the package and link checks and verified restricted access to Docker. They repeated those checks after restoring the initial Btrfs checkpoint. These are setup tests with [test packages](APPS.md#tests). The [private application startup checks](#private-amd64-application-startup) use actual desktop applications separately.

## Docker data after an installed rollback

The [container recovery exercise](CONTAINERS.md#check-container-data-after-rollback) passed on December 25 in two fresh, offline Core VMs. The amd64 test used [305fa6e](https://github.com/blastoinc/os/commit/305fa6e1e109ad98c622cd7f4733fdcad80ed1c1) and earlier live media. The arm64 test used [66c43e8](https://github.com/blastoinc/os/commit/66c43e896da1dcf4bf651dc211853ab639fe7fce) with the rebuilt live filesystem. Each used one new 8 GiB virtual system disk. APT installed seven Debian packages from read-only media. The test took a second checkpoint after the install, then built an image with Buildx and created a named volume.

| Check | amd64 | arm64 |
| --- | --- | --- |
| Automatic checkpoint before APT unpacked the packages | Passed | Passed |
| Offline restore returned the root to the post-install checkpoint | Passed | Passed |
| Package database digest matched, later home marker survived | Passed | Passed |
| Docker 26.1.5 kept the image ID and the named volume | Passed | Passed |
| Compose 2.26.1 read the later volume marker without pulling | Passed | Passed |
| Owner required sudo to access the daemon socket | Passed | Passed |
| Clean virtual disk check after shutdown | Passed | Passed |

The test ran the Blasto adviser as UID 65534 with a read-only root, a read-only volume mount and networking disabled. Both tests used Buildx 0.13.1. This verifies separation of the system and container data with the same Engine version. It does not establish that an older engine can read newer data or that a database can recover from a crash.

Two earlier ARM64 starts stalled in AAVMF before GRUB under concurrent emulation. Another paused run timed out during boot. The complete ARM64 exercise passed with both virtual CPUs on one TCG thread and no pause. No vendor hypervisor or performance claim follows from this run.

## Installed footprints compared with Debian

Each row below covers five cold boots of a newly installed system in offline QEMU. We measured this [private preview](DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) and two standard Debian 13 installations per architecture on December 25–26, 2026 UTC. [All 40 readings](evidence/installed-boots.csv) use the same [readiness and two-minute idle checks](BUILD.md#measure-an-installed-btrfs-guest). A negative disk figure means fewer used blocks. A positive RAM difference means Blasto OS used more memory than Debian.

The limits are 256 MiB of RAM and 3 GiB of storage for Core, 768 MiB and 6 GiB for Desktop. The count uses **unrounded KiB** from each boot. A value within a limit after rounding can still exceed it.

Both Desktop installations and ARM64 Core met the storage and idle RAM targets on every measured start. The x86-64 Core median exceeded its RAM target by 8 KiB. All 20 Blasto boots met their disk target.

![Median disk and RAM use in MiB for both editions on each CPU. The tables below give the differences, ranges and misses.](evidence/installed-resources.svg)

| Profile and CPU | Disk difference | RAM difference (MiB) | Blasto median RAM (KiB) | Blasto boots within both limits |
| --- | ---: | ---: | ---: | ---: |
| Core amd64 | -52.0% | +74.2 | 262,152 | 2 of 5 |
| Core arm64 | -54.9% | +43.0 | 175,524 | 5 of 5 |
| Desktop amd64 | -77.6% | -102.3 | 403,324 | 5 of 5 |
| Desktop arm64 | -76.1% | -96.7 | 307,152 | 5 of 5 |

### Individual runs and variation

Numbers below give the median and the range from lowest to highest. Ready time includes boot and login. RAM is `MemTotal − MemAvailable`. The CPU column shows busy time over the final ten seconds. The second Blasto OS amd64 Desktop boot reached **52.1%** in that window. Debian Desktop reached **51.34%** on the second amd64 boot and **52.18%** on the third ARM64 boot. We kept all three readings. The samples do not identify the processes responsible or establish a common cause.

| Profile and CPU | System | Ready (s) | RAM (MiB) | Disk (MiB) | Swap (MiB) | CPU (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Core amd64 | Blasto OS | 67.22 (59.46–90.04) | 256.0 (225.9–258.1) | 448.7 (448.7–448.7) | 0 | 0.40 (0.30–0.65) |
| Core amd64 | Debian 13 | 45.72 (43.88–47.63) | 181.9 (172.2–246.3) | 935.8 (935.8–935.9) | 0 | 0.40 (0.30–10.51) |
| Core arm64 | Blasto OS | 78.52 (69.44–90.91) | 171.4 (166.8–176.3) | 470.3 (470.3–474.1) | 0 | 1.40 (0.75–3.07) |
| Core arm64 | Debian 13 | 135.61 (110.02–179.47) | 128.4 (122.0–133.3) | 1,042.0 (1,041.9–1,042.0) | 0 | 1.56 (0.70–4.45) |
| Desktop amd64 | Blasto OS | 90.41 (88.30–111.18) | 393.9 (387.2–417.4) | 994.7 (985.3–994.7) | 0 | 1.00 (0.30–52.10) |
| Desktop amd64 | Debian 13 | 104.19 (102.10–107.17) | 496.2 (486.0–515.4) | 4,438.6 (4,438.5–4,438.7) | 0 | 0.55 (0.45–51.34) |
| Desktop arm64 | Blasto OS | 154.31 (115.69–159.86) | 300.0 (293.0–303.1) | 1,071.2 (1,071.1–1,071.2) | 0 | 0.70 (0.65–2.01) |
| Desktop arm64 | Debian 13 | 145.41 (142.36–148.30) | 396.7 (389.3–411.3) | 4,482.9 (4,482.7–4,491.0) | 0 | 0.55 (0.25–52.18) |

### What went into the comparison

- We gave each machine two emulated CPUs, 2,560 MiB of RAM and UEFI. Core used a 4 GiB VirtIO disk and Desktop an 8 GiB one. QEMU used q35 with OVMF for x86-64 and virt with AAVMF for ARM64. Each row uses a separate initial installation. The five measured starts share that installation, including the files left by earlier sessions.
- Blasto OS used the [Common Apps preview](#private-previews-with-common-apps), Linux 6.12.122, Btrfs with a read-only baseline checkpoint, a local owner and no optional downloads. The four stock Debian 13.8 systems used Debian Installer, Linux 6.12.117 and ext4. The signed Debian Trixie archive was dated November 21, 2026. These are two different system configurations. We cannot attribute the differences to one package, kernel setting or filesystem.
- We selected standard system utilities for the Debian console reference and added the LXQt desktop task for the graphical one. The table records all installed `task-*` packages. Both Debian desktops passed a package audit with `task-lxqt-desktop`, `qemu-guest-agent` and `spice-vdagent` installed. We repeated the installations after earlier attempts lacked LXQt or packages for applications and guest integration. Those attempts contribute no samples to the comparison. Blasto OS omits the SSH server and Docker by default. Desktop uses Openbox, Firefox ESR and a small set of utilities. The Debian LXQt task uses Xfwm4 and includes additional applications.
- We verified each local account before timing any boots. All measured boots ran without a network interface or setup media. The timer covers launch through console sign-in and the desktop session check where applicable. Blasto OS used the local keyboard login for LXQt. Debian used SDDM. Its timing includes a four-second pause after the greeter appears as a process, checks for a stable screen and password focus, and 80 ms per key for the password and Enter (about 2.6 seconds). On ARM64 the screen could still be black when the process started. Two attempts timed out before the session was ready. We discarded both, checked sign-in on a separate boot and restarted the five-boot series. A separate untimed amd64 login stopped on a one-level change in a white pixel. We confirmed the form visually and treated gray levels 254 and 255 as white in the username comparison. On subsequent boots SDDM had already filled in the username. We checked the name and left it in place. We shut down each VM after each measurement. QEMU emulation and concurrent host work affect the timings. Do not use them to estimate how long a Mac or PC will take to start.
- Disk use is the sum of used blocks across the relevant filesystems. The measurement includes EFI and counts the shared Btrfs filesystem only once. It excludes virtual disk capacity, host-side disk allocation, downloads and additional apps. Root filesystem compression, file sharing and different package choices all affect the result.

| Guest | Blasto OS packages | Debian packages | Debian tasks found |
| --- | ---: | ---: | --- |
| Core amd64 | 325 | 307 | `task-english` |
| Core arm64 | 324 | 306 | `task-english` |
| Desktop amd64 | 691 | 1,439 | `task-desktop`, `task-english`, `task-lxqt-desktop` |
| Desktop arm64 | 689 | 1,426 | `task-desktop`, `task-english`, `task-lxqt-desktop` |

### Which Desktop packages differ

Both Desktop systems include LXQt, PCManFM-Qt, Firefox ESR and NetworkManager. We compared the installed binary package names in the [preview inventory](release/INVENTORY.md) with the Debian reference. The second numeric column counts a subset of the first. The binary name, version and package architecture must all match for an exact match.

| CPU | Shared names | Exact matches | Blasto only | Debian only |
| --- | ---: | ---: | ---: | ---: |
| amd64 | 600 | 571 | 91 | 839 |
| arm64 | 599 | 570 | 90 | 827 |

These six Debian source packages contributed the most declared space among source packages present in both reference desktops and absent from both Blasto desktops. We ranked them by combined size across CPUs. Each column shows only the binary packages installed on that system.

| Debian source | amd64 binaries | amd64 MiB | arm64 binaries | arm64 MiB |
| --- | ---: | ---: | ---: | ---: |
| `libreoffice` | 28 | 341.9 | 28 | 336.9 |
| `thunderbird` | 1 | 267.9 | 1 | 248.5 |
| `papirus-icon-theme` | 1 | 183.0 | 1 | 183.0 |
| `webkit2gtk` | 2 | 125.6 | 2 | 124.7 |
| `oxygen-icons` | 1 | 37.4 | 1 | 37.4 |
| `ffmpeg` | 9 | 38.3 | 9 | 34.7 |

For each installed Debian binary we matched its name, version and architecture to signed Debian indexes and checked the dpkg `Installed-Size` field in KiB. Summing these estimates by source describes package contents before filesystem compression. Use the measured disk blocks above to judge actual storage. Different kernel versions also produce different package names.

The amd64 Debian installer selected `amd64-microcode` 3.20250311.1 from `non-free-firmware` (698 KiB declared). We checked the package against that signed index separately. The amd64 Blasto Desktop inventory did not include it. Neither VM test establishes the firmware needed on a physical machine.

A smaller image has tradeoffs. For example, [Common Apps](INSTALL.md#choose-common-apps) can add office tools and Thunderbird later. The reference guests also include `qemu-guest-agent` and `spice-vdagent`. Test guest integration separately on the target VM product.

[Input hashes](evidence/input-digests.csv) identify the four private preview ISOs, four earlier ISOs and the four Debian package lists. The Debian list digest covers the output of `dpkg-query -W` with package name, version and architecture separated by tabs on each line and sorted under `LC_ALL=C`. Record the package selections and kernel in addition to the Debian version when repeating this test.

During the first amd64 console installation, Debian Installer selected an extra SSH server task after a package retry. We kept those [five readings](evidence/amd64/extra-ssh.csv) separate and repeated setup from a new disk with the same tasks as ARM64. The extra trial used 303 packages, with package list SHA-256 `1d2fafb2e228f26c38e38d20664da7ff659469478d477de5ba0ca16d88758444`. We also discarded a graphical setup that completed without LXQt after a retry. The two graphical references required the LXQt task, a working graphical sign-in and a running desktop on every measured boot.

The [earlier build comparison](evidence/earlier-installed-boots.csv) uses 20 additional Blasto boots with the **same** 20 Debian readings. The two files contain 60 distinct boots altogether. Do not average them together. Run the [comparison tool](BUILD.md#rebuild-the-comparison-tables) on each file separately.

### Five starts on each VM Check preview

We tested the [four VM Check previews](#private-previews-with-vm-check) in offline QEMU with software emulation. In this run, **16 of 20** starts met both goals. All 20 met the disk goal. The Core x86-64 median was 267,368 KiB and exceeded the 256 MiB goal by 5,224 KiB. See the [earlier memory experiments](#memory-on-the-x86-64-console-edition) before choosing a different kernel setting.

| Guest | Ready, s | RAM, MiB | RAM range, MiB | Disk, MiB | CPU busy, % | Peak sampled swap, KiB | Within both goals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core x86-64 | 55.15 | 261.1 | 247.6–268.1 | 448.7 | 0.35 | 0 | 1 of 5 |
| Core ARM64 | 76.32 | 175.3 | 171.6–176.4 | 470.7 | 0.85 | 0 | 5 of 5 |
| Desktop x86-64 | 88.75 | 391.8 | 386.1–394.9 | 988.2 | 0.50 | 0 | 5 of 5 |
| Desktop ARM64 | 112.04 | 304.9 | 297.7–308.5 | 1071.8 | 1.30 | 0 | 5 of 5 |

The [20 individual readings](evidence/host-samples.csv) use the same units and thresholds as the earlier comparison. Ready time, used RAM, disk use and CPU activity are medians. The test recorded RAM and swap 120 seconds after readiness and CPU activity over the last ten seconds. The disk number counts installed filesystems. It does not describe the space needed to install packages or retain snapshots.

Each fresh installation used Btrfs, two virtual CPUs, 2,560 MiB of RAM and one blank VirtIO disk of 4 GiB for Core or 8 GiB for Desktop. The test signed in from the installed disk before measuring five cold starts. We left Debian's memory settings unchanged. We did not run another VM during these readings. Other build tasks ran on the host, so the elapsed times include scheduling delays.

We used the [single-machine method](BUILD.md#measure-a-single-machine) with the [QEMU harness](tests/measure-installed.py) adapted locally to request numbered samples. Timing included sign-in, sending the script and waiting for the ready marker. On the first x86-64 Core attempt the recorder failed to isolate one complete report. We made the recorder check the full nine-line record, discarded the incomplete series and repeated the test on a new disk. The [host reader](tests/host_samples.py) and the original parser agreed on all five measured fields for each start. The native Blasto program confirmed every budget decision.

This run checks the collection method in QEMU. Repeat measurements on the actual VM product or machine before estimating its performance. The [Debian comparison](#installed-footprints-compared-with-debian) above uses a different build.

### Memory on the x86-64 console edition

The median of 262,152 KiB missed the [256 MiB goal](GOALS.md#what-success-means) by 8 KiB. Three of the five individual boots exceeded the limit. Core occupied 52.0% less disk space than the Debian console installation on this CPU and reported 74.2 MiB **more** memory in use at idle. ARM64 Core occupied 54.9% less disk space and reported 43.0 MiB more RAM.

To investigate, we installed the **same amd64 Core ISO** on a separate, disposable 4 GiB virtual disk. Across [15 more cold boots](evidence/amd64/core-memory.csv), we alternated the Linux transparent huge page (THP) policy, with five runs per setting. Only this trial VM's menu was temporarily changed. We checked both the kernel command line and the active setting in sysfs on every boot. The final boot used the original menu. All samples had zero swap use.

| Linux THP policy | Idle MiB, median (range) | Median KiB | Within 256 MiB | Low watermark KiB | Estimated reserve KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Debian default (always) | 264.1 (262.4–279.0) | 270,488 | 0 of 5 | 56,440 | 77,092 |
| `madvise` | 262.1 (239.0–268.7) | 268,388 | 1 of 5 | 56,440 | 77,092 |
| `never` | 133.7 (132.4–135.3) | 136,948 | 5 of 5 | 8,884 | 20,752 |

Each boot used the standard 120-second idle reading of `MemTotal − MemAvailable`. The extra counters immediately afterward help explain the difference. The low watermark is the sum of the zone low watermarks. The reserve estimate sums each zone's high watermark plus its largest protection value, capped at the zone's managed pages. We converted each 4 KiB page count to KiB. Both columns show medians. The CSV also reports free and available memory, anonymous pages, anonymous huge pages and unreclaimable slab memory. These quantities overlap and should not be added.

The lower readings with `transparent_hugepage=never` reflect the kernel's estimate of memory available for applications. Changing this setting affects the memory allocator. It does not remove software or establish a speed improvement. We kept the Debian default. Check application throughput, memory pressure, package upgrades and recovery on real machines before considering a default change.

In a separate two-boot test on the same image we [edited the selected GRUB entry for one start](INSTALL.md#try-one-memory-setting-for-a-single-boot). Linux reported `[never]` and 136,360 KiB in use (133.2 MiB). A normal restart restored `[always]` and reported 270,704 KiB (264.4 MiB). Both boots had zero swap use. On each, the signed-in owner ran `blasto-status` and verified a new Btrfs checkpoint. The menu checksum matched across the two starts. This short test does not contribute to either five-boot median.

### Core under load during an interrupted upgrade

On December 27, 2026 UTC the [Core test runner](https://github.com/blastoinc/os/blob/d30c18fb501df7b1fb866b9c0a8c966cadad6c27/tests/measure-core-pressure.py) compared the Debian default for transparent huge pages with a one-boot change to `never` in 20 offline Core trials. **All 20 restored the last usable package version and retained the home file.** Each table row gives the median across five independent starts. Parentheses show the full range. The [x86-64 readings](evidence/amd64/core-workload.csv) and [ARM64 readings](evidence/arm64/core-workload.csv) retain every individual result in execution order.

| CPU | Policy | Idle used, MiB | Within 256 MiB | Available with buffer, MiB | Available after failed upgrade, MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| amd64 | Debian default | 267.0 (262.4–272.3) | 0 of 5 | 416.9 (406.1–426.0) | 368.3 (366.6–377.0) |
| amd64 | One boot with `never` | 134.8 (132.1–136.9) | 5 of 5 | 523.1 (514.1–530.2) | 499.7 (495.0–501.6) |
| arm64 | Debian default | 172.6 (166.2–184.9) | 5 of 5 | 497.7 (478.1–506.3) | 463.8 (438.7–484.4) |
| arm64 | One boot with `never` | 114.8 (111.0–117.1) | 5 of 5 | 525.9 (521.6–542.2) | 512.4 (506.4–519.4) |

Each CPU used one fresh [Core preview](#private-previews-with-a-disk-check-indicator) installation on a 4 GiB Btrfs test disk. Each start used its own copy-on-write overlay and fresh copies of the saved UEFI variables. QEMU used software emulation, two virtual CPUs and 2,560 MiB of RAM. We reversed the order of settings after each pair and started the two CPU series in opposite orders. We verified the kernel arguments and active policy on every boot. The [temporary setting](INSTALL.md#try-one-memory-setting-for-a-single-boot) never changed the original boot menu.

After sign-in we took the usual idle reading at 120 seconds. The workload then sampled available RAM again, reserved 1,792 MiB of anonymous memory and wrote a short marker every 4 KiB. With the allocation held, the guest compressed and read back 32 MiB of repeated dpkg status data using gzip level 3. We ran the [package recovery test](tests/installed-update) with a local version 1 package and a version 2 whose setup deliberately fails. The guest checked every marker and took the last memory sample before releasing the buffer.

| CPU | Policy | Allocate and touch, s | Compress and verify, s | Package test, s | Any memory stalls, µs |
| --- | --- | ---: | ---: | ---: | ---: |
| amd64 | Debian default | 10.83 (7.52–11.30) | 6.16 (5.27–6.56) | 22.37 (20.69–26.45) | 242 (0–452) |
| amd64 | One boot with `never` | 10.73 (9.81–14.04) | 6.37 (5.22–6.73) | 24.71 (17.50–25.77) | 248 (0–461) |
| arm64 | Debian default | 5.56 (5.22–6.45) | 3.18 (3.13–5.00) | 26.66 (23.64–39.67) | 0 (0–79) |
| arm64 | One boot with `never` | 13.18 (10.89–20.48) | 3.29 (3.13–5.59) | 23.32 (22.33–31.27) | 0 (0–0) |

The guest timed each step using its monotonic clock. The package interval includes preparing the test packages and the expected failure. Recovery and the subsequent reboot are outside these timings. The last column measures the change in the kernel's `some` counter in `/proc/pressure/memory` during the workload. The largest change was 461 µs for `some` and 461 µs for `full`. The lowest final available reading was 375,384 KiB. There was no configured swap or observed out-of-memory kill.

For each run we booted the same ISO, restored the pre-upgrade checkpoint and signed back in. We checked the original dpkg database digest, version 1 package and payload, a clean package audit, removal of the failed upgrade's marker and survival of the home file. The virtual disks passed their consistency checks. The base disk, UEFI variables and ISO hashes matched their original values.

On amd64, the one-boot setting increased median available memory with the buffer held by 106.2 MiB. Allocating and touching the buffer took 0.9% less time at the median. On arm64, the one-boot setting increased median available memory with the buffer held by 28.2 MiB. Allocating and touching the buffer took 136.9% more time at the median. These timings include variation from other workloads on the emulation host.

#### Core on an accelerated x86-64 guest

We repeated the paired test on December 27, 2026 UTC in a [Linux x86-64 job](https://github.com/blastoinc/os/actions/runs/52049379701/job/160936527563) at [revision 6bb5676](https://github.com/blastoinc/os/commit/6bb5676a36fe6912a609ad48e75657b1d60daed3). **All ten restores passed.** The guest verified the earlier package, the retained home file and the package database. QEMU reported active KVM for all 31 starts in the experiment. These comprised the base installation, ten workload starts, ten starts from recovery media and ten restored systems. The two earlier live media checks ran separately.

The [ten individual readings](evidence/amd64/core-workload-kvm.csv) used a fresh Core ISO with SHA-256 `0f28992c252415e15387121983d0222786df5373b1ea9048c9919a8e3cbc9402`. The workload used the same 2,560 MiB guest, 120-second idle interval, allocation and offline package test. Each result below is the median and full range from five runs with that setting.

| Policy | Idle used, MiB | Within 256 MiB | Available with buffer, MiB | Available after failed upgrade, MiB |
| --- | ---: | ---: | ---: | ---: |
| Debian default | 274.6 (262.0–286.3) | 0 of 5 | 409.4 (403.2–415.2) | 309.5 (294.6–312.8) |
| One boot with `never` | 134.5 (133.2–135.2) | 5 of 5 | 529.0 (526.0–530.4) | 483.2 (467.0–491.5) |

| Policy | Allocate and touch, s | Compress and verify, s | Package test, s | Any memory stalls, µs |
| --- | ---: | ---: | ---: | ---: |
| Debian default | 0.165 (0.163–0.167) | 0.427 (0.425–0.429) | 1.085 (1.013–1.117) | 0 (0–0) |
| One boot with `never` | 0.769 (0.763–0.785) | 0.436 (0.431–0.476) | 1.101 (1.040–1.150) | 0 (0–0) |

On this host, the one-boot setting reduced the median idle reading by 140.1 MiB and left about 120 MiB more available while the guest held the buffer. Allocating the buffer and writing one marker per 4 KiB page took an extra 0.604 seconds at the median. The process reported 1,792 MiB in anonymous huge pages on the default and zero with `never`. Neither policy recorded a change in the kernel's `some` or `full` memory pressure counters during the workload.

This test and the software emulation tests used separate builds and hosts. Compare the policies within each test. The timing difference on this host does not predict the effect on a specific application or physical machine. The accelerated trial covered x86-64 only.

#### Earlier trials and the memory counters

The first [amd64](evidence/amd64/core-workload-pilot.csv) and [ARM64](evidence/arm64/core-workload-pilot.csv) trials completed ten restores per CPU with a development version of the test. The [first checked-in runner](https://github.com/blastoinc/os/blob/99862dbeccc926d9a9f3b332eabbe221c7e23475/tests/measure-core-pressure.py) also completed [ten amd64 restores](evidence/amd64/core-workload-initial.csv). Those measurements are separate from the comparison tables. Their idle readings put all ten earlier amd64 default starts over 256 MiB. All ten one-boot starts on amd64 stayed within budget. Both ARM64 settings met the limit in the pilot.

The first ARM64 run with that checked-in runner stopped during its first workload. The check rejected the change in the memory stall counters. It had discarded the starting values, so the exact cause remains unknown. That attempt produced no complete row.

Linux 6.12 reports each cumulative pressure total in whole microseconds. The difference between two truncated totals can make the change in `full` one microsecond greater than the change in `some`. The [updated check](BUILD.md#measure-core-recovery-under-memory-load) records the starts and deltas, checks both endpoints and allows that one microsecond in the changes. None of the 20 repeat trials needed this allowance. The earlier CSV files contain deltas alone.

**Keep Debian's default for now.** The change affected the guest's estimate of available RAM. The allocating process reported 1,835,008 KiB in anonymous huge pages at the default and none with the one-boot setting. These short intervals cannot establish application performance on hardware. Repeat with ordinary applications and sustained memory pressure on physical systems before changing the default.

#### Smaller anonymous pages in Core

We ran a [three-setting comparison](BUILD.md#compare-anonymous-page-sizes) on each 0.6.4-1 Core preview. The results below are individual observations from QEMU software emulation. Each CPU used one fresh installation with 2,560 MiB of RAM and three independent copies for the workload. The [amd64](evidence/amd64/core-page-sizes.csv) and [arm64](evidence/arm64/core-page-sizes.csv) files contain the complete rows in boot order and the ISO digests. Both runs finished on 2026-12-29 UTC.

| CPU | Anonymous huge pages | Idle MiB | Minimum free MiB | Allocate ms | Compress and read ms | Package test ms | 64 KiB faults | 512 KiB faults | 2 MiB faults |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| amd64 | Debian default | 260.3 | 44.0 | 10354 | 4076 | 26497 | 0 | 0 | 896 |
| amd64 | 64 and 512 KiB | 136.8 | 6.1 | 19559 | 5837 | 32515 | 0 | 3584 | 0 |
| amd64 | Disabled | 132.6 | 6.1 | 11197 | 6562 | 30689 | 0 | 0 | 0 |
| arm64 | Debian default | 170.6 | 22.0 | 8925 | 5569 | 45621 | 0 | 0 | 896 |
| arm64 | 64 and 512 KiB | 119.0 | 6.1 | 9198 | 4794 | 39038 | 0 | 3584 | 0 |
| arm64 | Disabled | 113.5 | 6.1 | 15339 | 6891 | 42516 | 0 | 0 | 0 |

- On amd64 the mixed setting used 123.5 MiB less at idle than the default and met the 256 MiB target. Touching the buffer took 1.89 times the default duration and 1.75 times the disabled duration.
- On arm64 the mixed setting used 51.6 MiB less at idle than the default and met the 256 MiB target. Touching the buffer took 1.03 times the default duration and 0.60 times the disabled duration.

The kernel minimum free setting affects the available memory estimate. Counters cover the entire guest during the allocation. The workload held 1,792 MiB, verified 32 MiB of compressed package metadata and checked its memory after a failed package installation. All six Btrfs restores and subsequent logins passed. The package time excludes the restore.

The mixed setting applied only to the test boot. With one reading per setting and CPU, these results do not justify a new default. See the [x86-64 KVM follow-up](#core-page-sizes-with-x86-64-kvm) for two accelerated comparisons.

#### Core page sizes with x86-64 KVM

Four of the six idle readings met the 256 MiB goal across two x86-64 KVM runs. Each run built Core on a GitHub-hosted Linux runner and installed it in a VM with 2,560 MiB of RAM. Each setting used a separate copy of that installation and applied to one boot.

**Memory in MiB.** Minimum free is the kernel setting `vm.min_free_kbytes` converted to MiB. The last two columns show `MemAvailable` after filling the buffer and after the interrupted upgrade, before recovery.

| Run | Anonymous huge pages | Idle used | 256 MiB goal | Minimum free | Available with buffer | After package test |
| ---: | --- | ---: | --- | ---: | ---: | ---: |
| 1 | Debian default | 267.4 | Above | 44.0 | 418.0 | 306.6 |
| 1 | 64 and 512 KiB | 136.3 | Within | 6.1 | 528.9 | 489.6 |
| 1 | Disabled | 134.9 | Within | 6.1 | 526.3 | 492.5 |
| 2 | Debian default | 275.8 | Above | 44.0 | 407.1 | 304.4 |
| 2 | 64 and 512 KiB | 137.0 | Within | 6.1 | 528.6 | 494.5 |
| 2 | Disabled | 136.2 | Within | 6.1 | 522.7 | 479.7 |

With the 1,792 MiB buffer in use, Linux reported 110.9 MiB more available memory in run 1 and 121.5 MiB more in run 2 with the two smaller page sizes than with the default. The guest kept the buffer allocated through the package test.

**Timings in milliseconds and page fault counts.** The test touched the buffer every 4 KiB, compressed 32 MiB of package metadata and read it back. Package timings exclude recovery. Fault counts cover the whole guest during allocation.

| Run | Anonymous huge pages | Allocate | Compress and read | Package test | 64 KiB faults | 512 KiB faults | 2 MiB faults |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Debian default | 275 | 588 | 1435 | 0 | 0 | 896 |
| 1 | 64 and 512 KiB | 286 | 571 | 1419 | 0 | 3584 | 0 |
| 1 | Disabled | 1120 | 611 | 1462 | 0 | 0 | 0 |
| 2 | Debian default | 186 | 514 | 2349 | 0 | 0 | 896 |
| 2 | 64 and 512 KiB | 198 | 500 | 1218 | 0 | 3584 | 0 |
| 2 | Disabled | 1004 | 535 | 1452 | 0 | 0 | 0 |

[Run 1](https://github.com/blastoinc/os/actions/runs/52831798991/job/163543134689) used [`148f32dcf`](https://github.com/blastoinc/os/commit/148f32dcf44717c99b7bc9e8e0cf8a215940a271). Two samples met the 256 MiB idle target. The default used 267.4 MiB at idle. With the two smaller page sizes, idle use was 131.1 MiB lower and the buffer allocation took 1.04 times as long. With huge pages disabled, idle use was 134.9 MiB. [Raw measurements for run 1](evidence/amd64/core-page-sizes-kvm.csv).

[Run 2](https://github.com/blastoinc/os/actions/runs/52839874282/job/163570521523) used [`606f2724b`](https://github.com/blastoinc/os/commit/606f2724b1d1d3df4b1bfdf675933a14ba442a19). Two samples met the 256 MiB idle target. The default used 275.8 MiB at idle. With the two smaller page sizes, idle use was 138.8 MiB lower and the buffer allocation took 1.06 times as long. With huge pages disabled, idle use was 136.2 MiB. [Raw measurements for run 2](evidence/amd64/core-page-sizes-kvm-repeat.csv).

QEMU confirmed active KVM on all 20 starts, including the two installations. All six interrupted package upgrades passed Btrfs recovery and the following login.

The [manual test](BUILD.md#compare-page-sizes-with-hardware-acceleration) checks the ISO three times per run. Both runs used the same measurement code and setting order. The second commit added a separate Wi-Fi test. Each CSV includes the ISO checksum. Compare settings within each run because the runner and freshly built image can vary.

Kernel reserves affect the estimate of available RAM. The idle reading and the reading just before allocation were taken at different times. Two samples per setting give little information about variability. Debian’s default remains in place. Physical tests and native ARM64 KVM are still open.

### A short workload with less memory

All four [private preview images](#private-previews-with-common-apps) installed with 2,560 MiB of RAM. We signed in as the local owner and shut down. We then gave Core 512 MiB and Desktop 1 GiB for [two more disk starts](BUILD.md#try-a-smaller-guest-after-installation) in QEMU. The guests stayed offline. The disk layout and kernel settings were unchanged.

Each pair shows the first and second starts. We sampled idle memory two minutes after sign-in and CPU use over the last ten seconds of that period. The last column gives the kernel’s estimate of available memory while the buffer was still allocated.

| Edition | CPU | VM RAM (MiB) | Idle RAM used (KiB) | CPU busy (%) | Buffer (MiB) | Available with buffer (KiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Core | amd64 | 512 | 104,580 / 104,092 | 0.60 / 1.71 | 128 | 215,108 / 213,140 |
| Core | arm64 | 512 | 91,952 / 92,076 | 1.25 / 0.55 | 128 | 237,692 / 237,152 |
| Desktop | amd64 | 1,024 | 417,024 / 405,916 | 51.79 / 0.50 | 256 | 316,516 / 339,152 |
| Desktop | arm64 | 1,024 | 304,100 / 305,872 | 0.75 / 1.15 | 256 | 418,644 / 420,368 |

All eight starts passed the package audit, simulated APT install and Btrfs checkpoint check. Each guest wrote data every 4 KiB through a quarter of its configured RAM, read it back, compressed and verified an 8 MiB sample and checked a home file across restarts. After releasing the buffer, Desktop also rendered an offline page in headless Firefox ESR. The tests checked the image dimensions and expected colors.

No guest reported an out-of-memory kill. Swap use was zero at both readings on each boot. We retained the 51.79% CPU reading on the first amd64 Desktop start. These short tests give no minimum RAM recommendation. They do not establish how a graphical browser with multiple tabs, a video call or the installer would perform with the smaller allocation.

### Checking the high Desktop CPU readings

We revisited the Desktop configurations that reached 20% busy or more during the comparison. We used this threshold only to select follow-up tests. We also checked the same Blasto amd64 Desktop at 1 GiB after the [short workload test](#a-short-workload-with-less-memory) showed a similar spike. We made five more cold starts per configuration and kept [all 80 intervals](evidence/desktop-cpu.csv) separate. Each cell reports the median percentage and the range across five starts. Times are measured from the start of sampling after the same LXQt readiness check.

| Guest | RAM (MiB) | 110–120 s | 120–150 s | 150–180 s | 180–210 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blasto OS amd64 | 2,560 | 1.10 (0.85–1.25) | 0.57 (0.49–0.79) | 0.53 (0.43–0.77) | 0.59 (0.45–0.70) |
| Debian 13 arm64 | 2,560 | 1.31 (1.26–2.32) | 0.82 (0.62–1.01) | 0.74 (0.70–0.94) | 0.75 (0.69–1.01) |
| Debian 13 amd64 | 2,560 | 1.30 (1.10–1.56) | 0.62 (0.49–0.75) | 0.50 (0.49–0.89) | 0.58 (0.45–0.64) |
| Blasto OS amd64 | 1,024 | 1.20 (1.00–1.25) | 0.69 (0.62–0.78) | 0.58 (0.49–0.63) | 0.57 (0.49–0.73) |

None of the 80 follow-up intervals reached 20% busy. The highest was 2.32%. For Blasto we used a new installation of the same image and a fresh disk overlay for each RAM setting. For Debian we reused the installed reference. The observer itself used some CPU to read counters. These runs cannot tell us which process or kernel activity caused the earlier spikes.

## Core measurements

Each column summarizes **five** offline cold starts of one provisioned guest. Numbers are medians with the minimum and maximum in parentheses. Both guests stayed within the [Core design targets](GOALS.md). These values apply to Debian Core on an ext4 development disk. See the [installed Btrfs comparison](#installed-footprints-compared-with-debian) for measurements after installation with snapshots.

| Metric | amd64 | arm64 |
| --- | ---: | ---: |
| Memory used after 120 seconds, MiB | 211.11 (209.71–224.74) | 159.58 (155.67–163.20) |
| Disk used, MiB | 798.29 (798.29–798.30) | 904.16 (904.15–904.16) |
| Swap used, MiB | 0 | 0 |
| Guest CPU busy, final 10 seconds | 1.10% (1.10–2.09%) | 0.99% (0.79–2.93%) |
| Emulator launch to checked session, seconds | 128.90 (97.82–139.89) | 143.22 (97.32–165.51) |
| Packages installed | [325](evidence/amd64/packages.tsv) | [324](evidence/arm64/packages.tsv) |
| Local evidence | [Samples](evidence/amd64/measurements.json) · [Checksums](evidence/amd64/SHA256SUMS) | [Samples](evidence/arm64/measurements.json) · [Checksums](evidence/arm64/SHA256SUMS) |

Memory is MemTotal minus MemAvailable. Disk usage includes root, boot and EFI. The checksums identify the local disks, setup media and exported inventories after the last boot. Only the package lists and measurement data are shared.

## Desktop measurements

Five offline boots per CPU used the same measurement method as Core with 2 GiB of RAM. These are the LXQt development images from [the initial Debian guest build](https://github.com/blastoinc/os/commit/aa46ff8a64ea0e1b39dfdccc2ba787291f57427c). They predate the new artwork and installer. Both stayed below the Desktop memory and disk targets in this test. Firefox was closed during sampling.

| Metric | amd64 | arm64 |
| --- | ---: | ---: |
| Memory used after 120 seconds, MiB | 379.86 (372.43–388.82) | 288.05 (284.37–291.30) |
| Disk used, MiB | 1732.54 (1732.52–1732.55) | 1823.64 (1823.62–1823.66) |
| Swap used, MiB | 0 | 0 |
| Guest CPU busy, final 10 seconds | 1.83% (0.84–2.82%) | 1.15% (0.75–4.87%) |
| Emulator launch to checked session, seconds | 137.93 (112.52–171.05) | 133.39 (105.27–212.09) |
| Packages installed | [688](evidence/amd64/desktop/packages.tsv) | [686](evidence/arm64/desktop/packages.tsv) |
| Local evidence | [Samples](evidence/amd64/desktop/measurements.json) · [Checksums](evidence/amd64/desktop/SHA256SUMS) | [Samples](evidence/arm64/desktop/measurements.json) · [Checksums](evidence/arm64/desktop/SHA256SUMS) |

## What the checks established

- Core acquired a DHCP lease and resolved the local gateway on QEMU's restricted network. APT verified Debian's signed release and package index before installing GNU hello and Btrfs tools. The local Blasto package ran as an unprivileged user. The system shut down, then booted from its own virtual disk with no setup media or network device.
- Both offline consoles passed the Debian release, architecture, package, no-SSH-server, Wi-Fi advisory, resource and existing-partition checks. The absence of a Wi-Fi interface tests the diagnostic message. Real radios and firmware need their own trials.
- In the desktop previews, LXQt started the panel and PCManFM-Qt under Openbox. The network service and PipeWire socket were active. Firefox ESR rendered a local HTML file to a nonempty PNG in headless mode. The linked images are QEMU framebuffer captures after the browser closed. Both guests displayed the [official Blasto wordmark and menu icon](branding/README.md) after an offline reboot. We applied the final LXQt panel setting to each provisioned user profile and verified it persisted across the next start. Both systems kept the original Debian ID and Trixie codename.
- The kernel drill uses GRUB to select Debian's older kernel for one boot. It checks the actual running version using `uname -r`. The Debian generic guest disk uses ext4. The Btrfs tools are present for installer work. Restoring system files, the package database and a kernel together requires the [Btrfs recovery test](RECOVERY.md).

Run the [guest test commands](BUILD.md#two-boots-from-disk) to reproduce this work. Serial logs and writable disks stay local because they contain per-VM information. Rebuild the inventory after any change to the disk.

## Limits

The [initial guest tests](#initial-guest-tests) used concurrent software emulation. Separate trials checked [KVM on amd64](#installing-core-and-restoring-a-checkpoint-with-kvm), [online package installation](#install-htop-from-debian-online) and [emulated stereo playback](#desktop-input-and-sound). Each result applies only to the configuration tested.

Physical devices, accelerated graphics, Secure Boot, Parallels, VMware, VirtualBox and Hyper-V still need direct qualification. These timings cannot predict performance on a particular computer. All images remain development builds.
