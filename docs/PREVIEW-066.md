# Offline installation and Btrfs recovery in the 0.6.6-1 previews

**Before the switch to product pages.** We built these images before [PR #290](https://github.com/blastoinc/os/pull/290), when setup still offered trial links. The current installer uses product pages and offers [free products](../APPS.md) without signup. See the [current setup results](../RESULTS.md#product-pages-and-signed-github-downloads).

**All four previews installed offline and restored a Btrfs checkpoint in QEMU.** The version refers to the `blasto-hw` package. Core and Desktop on x86-64 and ARM64 came from [the same source](https://github.com/blastoinc/os/commit/f510495159d5ea081313e930d03862b896469160).

**Unsigned development builds.** Use a disposable VM. Disconnect host drives and shared folders. The default disk is unencrypted. If the host requires signed media, stop. [Full tests on Mac and Windows hosts](VM-TRIALS.md) remain open. Separate Hyper-V runs covered [Desktop installation and recovery](https://github.com/blastoinc/os/pull/306) and [reading space reserved by Windows](https://github.com/blastoinc/os/pull/311). Neither run started a Windows guest.

## Choose a build

For a graphical installer and LXQt, choose Desktop. Use ARM64 on an Apple silicon Mac. Use amd64 on an Intel Mac or an Intel or AMD Windows PC. Use Core for a terminal installer and console.

To build from your own checkout on a [prepared Linux host](../BUILD.md#host-prerequisites), run `scripts/build-iso arm64 desktop --preview-zip` for the Apple silicon test or `scripts/build-iso amd64 desktop --preview-zip` for the x86-64 test. Substitute `core` for `desktop` for a console build. [Check the files and extract the ISO](../DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc). Keep the ISO for [recovery](../RECOVERY.md).

## Check the files

These hashes identify only the four private archives and their ISOs. A fresh build may produce different files. The [0.6.4-1 previews](PREVIEW-064.md#check-the-files) used the same filenames. Compare the ZIP before extraction and the ISO afterward. Save the new values if you build your own copy. These checksums detect changes to the files. They cannot verify the publisher.

| File | Bytes in ZIP | SHA-256 |
| --- | ---: | --- |
| `blasto-desktop-arm64-preview.zip` | 803,222,052 | `74f439cc2e2d3a01ffaa15c667d909dfd3a88f331a7453d463e281ac89aa7e8c` |
| `blasto-desktop-arm64.iso` | — | `b9fbf0417a6c2a5c319545e42470bae857a10f2cafa56010863d0758b888f3ac` |
| `blasto-desktop-amd64-preview.zip` | 797,082,146 | `ca48b482592032ef57504702d07842a3f599a5868dd4133dfd4b7c6e66e7e844` |
| `blasto-desktop-amd64.iso` | — | `e2e284d5010e2a70d72a2b6ed72bf6227f1f96ac147d4b5c38636b737b053fd1` |
| `blasto-core-arm64-preview.zip` | 410,502,194 | `ff2489c70040c133110ed10337ae7d397873f8a6d3d8de0f7cfd3dd56efb60d3` |
| `blasto-core-arm64.iso` | — | `7a11f70d769a3135858ea1ceb01662c8615334f5b32ad1e64291a72247cca267` |
| `blasto-core-amd64-preview.zip` | 390,999,075 | `a9fdace4a4f81db9630eb2b4577688365f17e35796b6d01b08edd4a0f0719dd9` |
| `blasto-core-amd64.iso` | — | `9a5a34c4c7bef7e8a872b947266801430bc5241e77eea46451c082a8e8642b0e` |

### Offline file checks

In headless Chromium 156.0.8078.79 on Linux, we chose each edition under Apple silicon, Intel Mac and x86-64 Windows in the [comparison page](../DOWNLOADS.md#compare-private-files-offline). All six choices matched the expected ZIP and ISO. The page refused a wrong filename, a short ZIP and an ISO of the correct length with different contents. A failed ZIP recheck cleared the earlier ISO result and hid the installation instructions.

The test loaded the exact HTML from memory with networking disabled and used the browser’s file inputs. It checked for horizontal overflow at 375, 832 and 1,184 pixels. Opening local HTML under a particular computer’s security policy and checking the files on a real Mac or Windows PC remain separate steps. The page SHA-256 was `28d35c179b58f11211784b2d6b095dafb316d2195975ce6636caa62fe6551e95`.

## Changes since 0.6.4-1

- Keep one Blasto boot image attached. The [startup check](../BUILD.md#keep-the-live-system-on-the-selected-image) now matches the selected ISO across the bootloader and Linux. On 0.6.4-1, a Core USB could start the Desktop system from an attached DVD. After rebuilding the boot files, [ten QEMU starts](https://github.com/blastoinc/os/pull/228) on both CPUs matched the selected drive. The label cannot distinguish identical copies or establish who built them.

- All four offline images include Debian’s [sudo update](../UPDATES.md#review-sudo-for-a-new-offline-image) `1.9.16p2-3+deb13u9`. The build checks the pinned package on the provisioning drive. Existing installations still need their regular updates.
- The [firmware checker](WIFI-FIRMWARE.md) accepts nine exact Broadcom board names containing spaces. It also checks 39 specified aliases for Broadcom and Qualcomm firmware against signed Debian package records. The collector checks the link text and the target inside the same package. Radio operation still needs [physical testing](../PLAN.md#4-publish-evidence-for-each-machine).
- On an ARM64 VM with an unbound VMware PVSCSI controller and no visible disk, [VM Check](../RESULTS.md#guest-storage-controllers) can suggest NVMe. The kernel still lacks that driver. Use NVMe first in an Apple silicon trial.
- Product setup checked installed build metadata on retries. Base setup worked offline. The images contained no products or services. Installing a product required Core, separate consent to set up services and an on-demand download.
- On a machine where Linux detects no VM, the live report recognizes [eight more Wi-Fi driver names](WIFI-FIRMWARE.md#read-the-live-network-line). The [ARM64 runner](https://github.com/blastoinc/os/actions/runs/52526477557/job/162516810074) checked all 101 driver examples. Both CPUs also passed them in temporary QEMU Core sessions. The examples use simulated devices. Physical Wi-Fi and firmware loading remain unverified.
- The standard installer remains unsigned. Separate tests used [Debian EFI files](../BUILD.md#secure-boot-results-on-temporary-copies) on temporary media. Those results apply to the specific trial images.

## Offline installation and recovery

Each ISO started twice before the installation test. Each installation trial used two virtual CPUs, UEFI, software emulation and an empty NVMe disk. Core used 2,560 MiB RAM and a 4 GiB disk. Desktop used 4,096 MiB RAM and a 24 GiB disk. The [recommended host test](VM-TRIALS.md) uses a 24 GiB disk for either edition.

1. We checked the plan, cancelled setup and verified that the preview stayed the same and the target recorded no writes. Then we confirmed installation. Desktop used the graphical installer. Core used the terminal.
2. The owner signed in on two disk boots. The Desktop welcome step offered Common Apps on the first sign-in and stayed closed on the next.
3. We booted the ISO again, cancelled recovery and then confirmed a restore. The final disk boot checked the reverted system change and the surviving file in the owner’s home directory.

## Measured machine time

The four build jobs and four NVMe trials added up to **294.4 minutes**. The [individual measurements](../evidence/preview-066-runs.csv) are in seconds. Build time includes the two live starts. The NVMe total includes work outside the five guest sessions. Some jobs ran concurrently on the same host. These totals do not measure elapsed project time, hands-on effort or startup speed on other machines.

| Guest | Build | Install | First sign-in | Second sign-in | Recovery | Final boot | NVMe total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Desktop ARM64 | 2780.3 | 2814.8 | 334.9 | 291.6 | 353.9 | 344.0 | 4150.4 |
| Desktop x86-64 | 2640.3 | 1850.3 | 195.8 | 171.5 | 251.0 | 220.3 | 2702.4 |
| Core ARM64 | 1426.2 | 950.1 | 212.9 | 163.7 | 283.3 | 198.0 | 1814.5 |
| Core x86-64 | 1017.9 | 584.6 | 118.0 | 147.4 | 165.9 | 113.6 | 1134.5 |

## Packages and boot files

We compared the package lists with the [previous private previews](PREVIEW-064.md#distribution-review). Two versions changed on each disk. The local `blasto-hw` package moved to `0.6.6-1` and sudo moved from `1.9.16p2-3+deb13u5` to `1.9.16p2-3+deb13u9`. All archived notices matched the previous copies. The boot checks compared the kernel, BusyBox and early driver files against Debian inputs. The installer check used the matching build tree. We reproduced each live EFI program from the Debian GRUB package and the volume ID for that image.

| Guest | Installed packages | Notice texts | Early modules | Staged installer files |
| --- | ---: | ---: | ---: | ---: |
| Desktop ARM64 | 690 | 462 | 48 | 62 |
| Desktop x86-64 | 692 | 462 | 49 | 62 |
| Core ARM64 | 324 | 222 | 48 | 53 |
| Core x86-64 | 325 | 222 | 49 | 53 |

The [guest source check](../release/INVENTORY.md#reproduce-the-blasto-guest-tools) reproduced 23 generated Rust files, 46 native programs and two Debian packages byte for byte with the same toolchain. The source archive SHA-256 was `9f5cf7ed1f5a655fb49e2bc9379c38959d6ff752c606c992e910814d8dcce3cf`. The [existing CLI container archives](../CONTAINERS.md) still matched the 19 selected files and 78 Debian package records per CPU. We also regenerated all 100 inventory files per CPU using the original 0.6.4-1 tool package. Comparing the same container files with the 0.6.6-1 package changed two inventory tables per CPU. Only the reference package version and archive hash changed. The CLI downloads retain their original version.

We ran the Wi-Fi adviser in each of the two private Docker images and compared it with both freshly built programs. All four returned the same text for all 144 combinations of adapter, radio, scan and firmware state, eight cases with invalid values and two cases with the wrong number of arguments. Of the 144 combinations, 94 produced a warning about conflicting observations. Only two combinations indicated a successful scan. Both left internet access unverified. The tests used simulated observations, no network and ARM64 user emulation on Linux x86-64. Physical Wi-Fi remains unverified.

Image redistribution, release signatures and [license review](../LICENSING.md) remain open.

We compared the four OS inventories and two CLI inventories with signed Debian Trixie, updates and security indexes saved on December 28, 2026. All 2,191 Debian binary records matched the highest version indexed for their CPU and package at that time. We counted repeated packages in each image. The 534 Debian source versions cover 1,804 archived files. We checked the sizes and digests of all of them, including two new files for sudo.

We repeated the comparison online and offline on December 31. Of the 2,191 binary records, 2,187 matched the highest indexed version. The signed security index replaced `linux-image-amd64` and `linux-image-arm64` version `6.12.122-1` with `6.12.123-1`. Each appears in Core and Desktop. Each new metapackage requires a matching versioned kernel. The CLI inventories have neither metapackage. The comparison returned status 3 because the older metapackages were absent. All 534 original Debian source versions were still indexed.

On January 1, 2027, we fetched and verified all three signed Debian release files again. The updates and security releases had newer dates. The sizes and SHA-256 digests listed for all nine indexes still matched the December 31 comparison, covering both CPUs and the source packages in each suite.

For the December 31 comparison, we downloaded the two new kernel packages and the two metapackages and verified their sizes, SHA-256 digests and package metadata against the signed security indexes. Those four downloads total 202,501,604 bytes. The unsigned 0.6.6 preview images still contain the earlier kernel. These checks compare package records. Installed files can change, and Debian can publish updates after the comparison.

We rebuilt the [private Debian source archive](../release/INVENTORY.md#preserve-debian-source-files) offline, using read-only local files. The archive contains 2,552,155,995 bytes. A separate checksum pass matched every entry. The SHA-256 of `SHA256SUMS` was `064ffb9c2b58db4f381fc7e4d309f199e35f541a3a14e16d1532ecb45cc79e5b`.

### Release signing rehearsal

We tested the [Linux signing tool](CODE_SIGNING.md) offline with temporary copies of the four installer ISOs, the two 0.6.4-1 Docker archives and the multi-platform OCI archive. A disposable key signed each ISO and the checksum list covering all seven files and the download index. A second run left every file unchanged. The [download verifier](../release/DOWNLOADS.md) accepted the full set and individual files. It rejected an incomplete set requested with `--all` and an incorrect version. We also verified the five signatures independently with `sqv`.

We discarded the temporary key, signatures and copies. The original previews remain unsigned. Release signing with an authorized identity and the firmware checks are separate requirements.

### Drivers for installed systems

The installer stores a separate boot archive for the first start from disk. We compared 35 module files in each archive with the installed root filesystem, including required dependencies. The states of the 18 selected boot drivers and 50 live drivers matched the [previous inventories](../RESULTS.md#storage-drivers-for-the-installed-system).

On x86-64 the archive includes 17 selected drivers. On ARM64 it includes 16. Both kernels have `virtio_pci` built in. The ARM64 kernel package lacks VMware PVSCSI (`vmw_pvscsi`). Choose a different controller for an ARM64 trial. These checks identify driver files. Only a test on the intended host can establish that the guest can use its controller.

The inventories cover [Desktop ARM64](../evidence/drivers/installed-066/desktop-arm64.json), [Desktop x86-64](../evidence/drivers/installed-066/desktop-amd64.json), [Core ARM64](../evidence/drivers/installed-066/core-arm64.json) and [Core x86-64](../evidence/drivers/installed-066/core-amd64.json).

For a new VMware guest, try NVMe first. If Linux provides no disk vendor, setup now checks the exact model, driver and [PCI controller](../RESULTS.md#where-the-nvme-vendor-appears). Run both VM Check and the [read-only preview](../INSTALL.md). Stop if either check refuses the disk. We still need installation and recovery results from [Fusion and Workstation](VM-TRIALS.md).

## Optional apps

These tests cover an earlier installer. Opening its signup page could leave Core setup unfinished. The installer checked for a saved Stack Installer result before downloading any selected desktop apps. If that record was missing, the apps stayed pending. Reusing an existing service installation required confirmation.

Two private QEMU tests used simulated packages and a local HTTPS server. Both the signed amd64 test and unsigned ARM64 development test kept apps pending after signup alone. After a successful simulated installation, retries and Btrfs recovery preserved the result. These tests did not activate a trial or verify a live service.

For each Desktop package list, APT simulated all 31 nonempty client selections after the test installer with sample packages. On x86-64 we also tested 15 choices with four local development builds and 31 with Pulse included. Those simulations installed nothing. They cannot establish release signatures, ARM64 product availability, service setup or a working trial account. See [the open checks](../PLAN.md#work-remaining-for-the-first-release).

### Public download checks on December 30, 2026 (UTC)

The following observations apply to the old download service. The [current GitHub results](../RESULTS.md#product-pages-and-signed-github-downloads) include two more signed Node releases.

The [build host check](../APPS.md#verify-a-published-debian-package) verified the [Node 1.0.3 list](https://downloads.blasto.dev/node-desktop/v1.0.3/SHA256SUMS), the x86-64 Debian package and its signature with a separately checked certificate. The versioned list matched the signed latest list. An unrelated certificate failed. The release had no ARM64 Debian package. We removed the temporary files without running Node.

| Product | CPU | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| Node 1.0.3 | amd64 | 118,500,400 | `b8ee993a10005d36dd423650b5fce61d2e56f8b8b94c99be476bafde87e0fc85` |

The public `latest/SHA256SUMS` requests for Stack Installer, Vibe, Bots, Pulse and Command Center returned HTTP 404. This observation covers only those paths at the time of the test. Publisher approval, direct guest downloads and installation of the selected stack remain open.

We also checked GitHub’s public release metadata. The [Node 1.0.3 release](https://github.com/blastoinc/node-desktop/releases/tag/v1.0.3) listed one Debian package. Its size and SHA-256 matched the x86-64 download above. The public latest-release API returned HTTP 404 for the five other product repositories we checked. This records public visibility at the time. We did not use credentials or download packages through GitHub.

The [public signup check](../APPS.md#check-public-trial-pages) found plan selectors on four pages. At the time, the service returned a fallback catalog with a 14-day default. We did not submit a form or test eligibility or expiry. The current installer skips signup entirely.
