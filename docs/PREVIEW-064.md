# Blasto OS private VM builds with 0.6.4-1

From December 27, 2026 to December 28, 2026 UTC, we built Core and Desktop for x86-64 and ARM64 from [one commit](https://github.com/blastoinc/os/commit/af5ff1974e43bc05a9a40cff7e5454da2641384b). Each of the **four previews** started from its own ISO in QEMU, installed offline to a blank virtual NVMe disk, started twice from disk and recovered a Btrfs checkpoint. The version in this title refers to the `blasto-hw` package.

**These are unsigned development builds.** Use a new disposable VM with no host drives attached. See [how to build a ZIP](../DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc) and [how to install it](../INSTALL.md). The [host test sheet](VM-TRIALS.md) covers Parallels Desktop and VMware Fusion on Macs and VMware Workstation and Hyper-V on Windows. A QEMU result applies only to the configuration tested.

## What changed

- **Display and network.** Blasto VM Check can now follow a single bound VirtIO GPU below its PCI transport. Both live desktops showed `Graphics | virtio_gpu` where the [previous ZIPs](../RESULTS.md#private-previews-with-vm-check) showed `unknown`. When Linux reports no VM, the standard installer explains how to inspect Wi-Fi from a live session. Physical disk installation stays unavailable. The new [driver labels](../spec/install-physical-drivers.blastospec) identify selected bindings. A name alone cannot confirm a working display or a Wi-Fi connection.
- **Wireless diagnostics.** The [radio adviser](../spec/hardware-wifi.blastospec) distinguishes a blocked switch from a missing interface when the switch can be identified unambiguously. The [firmware check](WIFI-FIRMWARE.md#broadcom-and-cypress-files) recognizes 19 specific Broadcom and Cypress file pairs in the Debian package. No firmware was added to the OS.
- **Product setup.** You can still finish offline. Selecting a Blasto product requires Core, and the installer asks separately before running the full service stack. The [optional product check](../APPS.md) exercises package dependencies before a publisher offers the files. Product downloads, signup and trial decisions remain separate from the base install.

## Check the files

Use the row for the exact edition, CPU and file type. On Apple silicon, choose ARM64. On an Intel Mac or x86-64 Windows PC, choose x86-64. Check the ZIP first and the extracted ISO second. A mismatch is a reason to stop. Keep the matching ISO for recovery.

These values identify these particular files. A new build may have different checksums. Compare its files with its own build record. A matching checksum cannot establish publisher identity.

| Preview file | ZIP bytes | SHA-256 |
| --- | ---: | --- |
| Core x86-64 ZIP | 390,329,383 | `9aa578c075b41e08dfcab12b033f2901489c1e29f9115a065bab86b890c8cc45` |
| Core x86-64 ISO | — | `200a858b727ccb492a023a15b6a1da1febf226303031affbe2c4a8a58da47df3` |
| Core ARM64 ZIP | 410,096,687 | `566806da604aa0ef4b86fc2445fd3b2b0b3427787b0d336ea6b0ac6946d3038e` |
| Core ARM64 ISO | — | `74616721b2414d7cc0c87b8a282345f9efdc38da36340d0e1564d7cf2a469ab1` |
| Desktop x86-64 ZIP | 796,451,363 | `b2707f9cd6baba40e38d8340ffce417f35b0991058263c93b00e86a12a803083` |
| Desktop x86-64 ISO | — | `bc144685ec6bd10e115feeb74f76e73fb4fe0d100ac7d130c20578386987f13b` |
| Desktop ARM64 ZIP | 803,000,872 | `8a3f985171748f35330fb166eba8fa44afa5f946b945d1a586b2d92054d3f8e2` |
| Desktop ARM64 ISO | — | `d01988444005dc724cdcf510805333a769dc71c98938e32c78ad6c0880a846fd` |

## Time to rebuild and test

The last ZIP passed verification at 2026-12-28 01:02:42 UTC, **89 minutes** after the first build started. Install tests for earlier ZIPs ran while later ones were building. The last restored boot and disk check finished about 16 minutes after the last ZIP.

The four ZIPs and their NVMe tests took **105.1 minutes elapsed**, from 2026-12-27 23:33:44 to 2026-12-28 01:18:51 UTC. The eight jobs added up to **156.4 minutes**. Some jobs overlapped. The sum exceeds the elapsed time.

| Guest | Build and ZIP, s | NVMe test, s | Combined, s |
| --- | ---: | ---: | ---: |
| Core x86-64 | 457.3 | 614.9 | 1072.2 |
| Core ARM64 | 750.7 | 792.5 | 1543.2 |
| Desktop x86-64 | 1331.4 | 1557.9 | 2889.3 |
| Desktop ARM64 | 1778.8 | 2102.9 | 3881.7 |
| **All four** | **4,318.2** | **5,068.2** | **9,386.4** |

The build job used a local Debian cache. It included provisioning, an offline disk start, two live ISO starts, packaging and file checks. The NVMe job included five starts, checks of the installer and review of the temporary disk. The two detailed tables below break down the guest phases. File handling and setup outside those phases account for the remaining time within each job.

The ARM64 Desktop build time includes a pause and a repeat of the graphical test. Our local test driver initially missed a new argument. We corrected the driver and repeated that check on the same ISO. For this row we measured from the initial source record to the final archive receipt. The remaining rows use uninterrupted job timings.

Use these numbers to budget for another run on a comparable Linux machine with QEMU software emulation. The wall clock includes other activity on the machine and waits between jobs. The table excludes source checks, application simulations, separate Windows kit preparation and code reviews. Any of that work done between the first and last jobs contributes to elapsed time. Neither figure measures hours of human work or gives a public release date.

## Offline installation and recovery

We started each test with one blank virtual NVMe disk, 4 GiB for Core and 24 GiB for Desktop. We checked the report and installation plan, cancelled setup and checked both again. The same plan appeared after cancellation. There were no partitions, completed writes or discards on the target at either check. The Desktop test reached the review screen with all optional products skipped and the Install control disabled until confirmation. The Core test cancelled at the terminal prompt.

We then confirmed the install. The owner signed in from disk twice. On Desktop, Common Apps opened on the first sign-in and stayed closed on the next. We booted the same ISO to cancel a recovery, then confirmed a restore. The final boot showed that the system change had reverted and the owner's home file had survived.

The table gives elapsed seconds under QEMU software emulation. Setup includes the first check, cancellation and actual installation. Each column includes guest startup, test steps and shutdown. The totals exclude the image build and optional downloads. For hands-on effort see [time and budget](../PLAN.md#time-and-budget).

| Guest | Setup | First sign-in | Second sign-in | Recovery | Restored start | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core x86-64 | 294.1 | 77.8 | 71.1 | 84.4 | 84.0 | 611.4 |
| Core ARM64 | 406.4 | 88.9 | 84.8 | 121.6 | 86.0 | 787.7 |
| Desktop x86-64 | 1043.5 | 131.0 | 122.5 | 131.1 | 119.8 | 1547.9 |
| Desktop ARM64 | 1468.1 | 168.6 | 139.4 | 171.8 | 145.0 | 2092.9 |

## Build checks

The package lists matched the [earlier private previews](../RESULTS.md#private-previews-with-vm-check) apart from the version of `blasto-hw`. We used the offline Debian package cache. Each row shows the package count and regular installer files, followed by seconds for four separate starts before the NVMe test.

| Guest | Packages | Installer files | Provision | Offline disk | Live 1 | Live 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core x86-64 | 325 | 52 | 187.2 | 42.5 | 57.5 | 62.1 |
| Core ARM64 | 324 | 52 | 364.3 | 68.5 | 94.9 | 94.4 |
| Desktop x86-64 | 692 | 61 | 534.9 | 109.4 | 140.7 | 137.0 |
| Desktop ARM64 | 690 | 61 | 711.5 | 127.1 | 170.8 | 203.5 |

- We checked every ZIP member and re-read the enclosed ISO. We compared the installer files, modes, paths and native tools with a fresh staging directory. All four EFI loaders matched independent GRUB builds. The kernel, BusyBox and 49 x86-64 or 48 ARM64 modules matched the Debian archives. The [inventory notes](../release/INVENTORY.md) describe the limits of those checks.
- In the live Desktop we opened VM Check, copied the seven-line report, refreshed it, copied it again and closed the window. We exercised keyboard and pointer input, screen resizing and stereo output in QEMU.
- The APT solver checked Stack Installer and all 31 nonempty combinations of five sample clients against each new Desktop. On x86-64, it also checked 15 combinations with four private development clients, then 31 combinations including Pulse. This was a package simulation. No commercial application was installed and no account or trial was created. Publisher identity, ARM64 products and the live service still require verification.

### Rebuilding the Blasto tools

We ran [both guest source checks](../release/INVENTORY.md#reproduce-the-blasto-guest-tools) in separate clean build directories. The 23 generated Rust files, 46 native programs and two Debian packages matched the original 71 files byte for byte. This comparison used the same compiler toolchain. It does not establish reproducibility of an entire ISO.

The four installer inventories retained their earlier Debian package records, linked source references and notice texts. The [CLI images](../CONTAINERS.md) kept 78 Debian packages each. We compared all 19 copied Blasto files on each CPU against the rebuilt packages. The hardware command and its adviser changed since 0.6.1-1. The remaining 17 files matched. Redistribution review is still open.

## Direct ARM64 checks

The [ARM64 Linux job](https://github.com/blastoinc/os/actions/runs/52187427253/job/161383318028) matched the reference Rust output and ran 23 Blasto programs directly. All 902 examples across the 30 selected operations passed. The operations include the six VM Check reports, the radio adviser and Broadcom firmware checks. The driver examples use simulated devices.

The [same workflow](https://github.com/blastoinc/os/actions/runs/52187427253) also built a separate ARM64 Core image. Under QEMU software emulation, provisioning took 800.7 seconds, the offline disk start took 146 seconds and the two live starts took 224 and 230.5 seconds. The job used a native ARM64 processor for the compiler and program checks. See the [ARM64 KVM test options](../VM-HOST.md#arm64-on-github).

The [December 28 ARM64 KVM attempt](https://github.com/blastoinc/os/actions/runs/52208229305/job/161450273896) ran on [a later revision](https://github.com/blastoinc/os/commit/9f18eea6fc72a5432090f38eeba2665dc9b49746). Again, all 902 examples across 30 operations and 23 native programs passed. The next step failed while opening `/dev/kvm` because the device was absent. The build and accelerated boot steps were skipped. Run [the preflight](../VM-HOST.md#verify-a-native-kvm-boot) on a host that exposes KVM. A guest started in software emulation cannot supply this evidence.

### ARM64 checks after the preview

On December 28, [the ARM64 job](https://github.com/blastoinc/os/actions/runs/52272607441/job/161660048252) for [the VMware disk guidance](https://github.com/blastoinc/os/pull/199) ran all 23 programs directly on ARM64. The generated Rust matched the x86-64 reference. All 944 examples across 31 operations passed, including 42 new cases for PVSCSI detection and disk advice. This run skipped image building and VM startup.

A [later KVM retry and three device checks](../RESULTS.md#arm64-kvm-device-checks-on-december-28) found no `/dev/kvm` on the allocated ARM64 runners. No accelerated guest started. The [preview files and checksums](#check-the-files) are unchanged.

The [disk comparison](../RESULTS.md#vm-check-with-a-pvscsi-controller) used separate QEMU boots of Core on both architectures. The downloadable 0.6.4-1 media still have the original VM Check message.

## Windows setup on a disposable disk

The [Windows Server 2022 job](https://github.com/blastoinc/os/actions/runs/52187427253/job/161378974433) tested the setup code from this revision on a new 96 GiB VHDX. It refused an altered installer image and left the initial disk layout unchanged when the requested space was unavailable. The [test harness](../tests/windows/test.ps1) then shrank its own 91 GiB NTFS volume by 34 GiB. Setup reserved 32 GiB in two partitions, including 128 MiB for boot files. The test file survived. The [Linux reader](../tests/windows/InspectVhdx.py) accepted both GPT copies, the NTFS volume and the handoff code.

The job checked that the setup executable was unsigned. A separate test used a temporary certificate. Neither test booted Windows after installation or authorized a public installer.

For the paired builds, [the separate installer comparison](../release/INVENTORY.md#comparing-both-installer-types-on-064-1) included six starts for each of the four guests. Each Core guest also made five starts during a separate interruption and refusal test. That gives 34 starts, all on disposable disks with a test EFI program in place of Windows. A real Windows installation still needs to boot after setup and interruption.

## Optional software and trial service

On December 28 the [build host checker](../APPS.md#verify-a-published-debian-package) verified the [signed Node 1.0.0 list](https://downloads.blasto.dev/node-desktop/v1.0.0/SHA256SUMS), its amd64 Debian package and package signature. The independently obtained public certificate matched the website copy. The package was 118,377,000 bytes. Its SHA-256 was `72ed964ab4a093d1b6021428052e8d25aa435b9763f3ba8949c2e3ffa5cbab64`. A different certificate failed. That list did not contain a Debian package for ARM64.

The build host used an HTTPS proxy. The stricter installer could not reach this list in the test environment. The package was never run. Keep publisher authorization, guest downloads, selection of individual clients and [separate consent for the full stack](../APPS.md) in the release test. The offline OS includes no commercial clients or services.

We also ran the [offline APT simulation](../APPS.md#check-every-client-combination) against the 692 installed packages in the amd64 Desktop image. A private development feed combined the signed Node package with checksum-pinned development builds of Stack Installer, Vibe, Bots and Command Center. The feed as a whole was **unsigned**. APT accepted Stack Installer with `libnotify4` and `libnss3`, followed by each of the 15 nonempty combinations of the four clients. The simulation installed nothing. It did not cover Pulse, ARM64, service provisioning or trial enrollment.

At 03:41 and 07:43 UTC the [public trial page check](../APPS.md#check-public-trial-pages) found Vibe, Bots and Pulse in the catalog and a plan selector on all four signup pages. The service identified a **fallback catalog** with a 14-day default. No account was opened. This observation cannot establish eligibility or duration for any user. The service decides the terms. Use an approved non-billable test account to check actual signup, denial, expiry and recovery.

## Distribution review

The private review set covered the four installer inventories and the two CLI container inventories. The [notice review](../release/INVENTORY.md#group-notices-for-a-human-review) included 2,197 package entries and 462 distinct notice texts. The [reference check](../release/INVENTORY.md#check-references-in-package-notices) found 5,082 mentions of `common-licenses` at 807 distinct positions in those texts. A notice can occur in more than one image. Of these mentions, 4,658 name files, 374 name aliases and 34 name the directory. The remaining 16 come from four notices that need review.

| Package | Reference in the original notice | Text available for review |
| --- | --- | --- |
| `gzip` 1.13-1+deb13u1 | `/usr/share/common-licenses/GFDL-3` | All six images include `GFDL-1.3`. The four OS images also include the gzip manual with its GFDL 1.3 section. Both CLI images omit the manual. |
| `python3-debianbts` 4.1.1 | `/usr/share/common-licenses/MIT` | The notice includes the upstream MIT text after normalizing whitespace. Check the separate packaging terms too. |
| `libffi8` 3.4.8-2 | `/usr/share/common-licenses/{MPL-1.1,GPL-2,LGPL-2.1}` | All three texts were present. Read the surrounding paragraph to determine which terms apply to each file. |
| `libpcsclite1` 2.3.3-1 | `/use/share/common-licenses/MIT` | The original notice says `/use`. The upstream XML declares MIT. Neither Desktop library package includes that XML. |

Neither `GFDL-3` nor `MIT` appeared among the 26 shared names. We checked the four notices against seven Debian binary archives and reviewed the relevant source files. The original notices remain unchanged. These findings guide the distribution review. They grant no permission to redistribute an image.

Of 535 source versions, one is the local Blasto tool package. We checked all **1,804 Debian source files** against the saved inventory for the other 534 versions, including 70 versions present only in build references. The files totaled 2,552,135,452 bytes. These checks apply to that snapshot. Keep the sources, scripts, notices and signed metadata. Recheck the actual release artifacts and complete the [licensing review](../LICENSING.md#before-distributing-an-image).

The [enrolled firmware trial](../BUILD.md#secure-boot-results-on-temporary-copies) refused all four original DVDs. The eight successful starts used separate temporary DVDs with Debian’s signed shim and optical GRUB. **The original ZIPs and ISOs are still unsigned.** No test here authorizes public distribution.

In a [separate installation trial](../BUILD.md#results-on-disposable-nvme-disks), we updated three installer files on temporary copies and added Debian’s signed shim and disk version of GRUB for the installed system. All 20 starts in QEMU confirmed Secure Boot, enrolled firmware and kernel integrity lockdown. Each guest installed offline, started twice without a DVD, recovered its Btrfs checkpoint and started again from disk. The original unsigned previews lack this test path.

## Earlier previews

For separate trials on the 0.6.2-1 tools, see the [five idle readings per guest](../RESULTS.md#five-starts-on-each-vm-check-preview) and [forty starts of independent exported copies](../RESULTS.md#two-independent-copies-of-every-planned-format). Those results describe the previous media.

## What these checks leave open

The [first-pass checklist](../PLAN.md#work-remaining-for-the-first-release) still requires Mac and Windows hypervisor trials, physical USB and controller tests, hardware and firmware checks, installed performance measurements, Windows dual boot, product and service validation, and release review. [ARM64 hosting was accepted for this milestone](../PLAN.md#first-pass-decision-on-arm64-kvm). Native ARM64 KVM acceleration remains unverified. Keep the Windows dual-boot kits private. The [CLI archive tests](../CONTAINERS.md) cover a separate container image. The installer and desktop ISO cannot run as Docker images.
