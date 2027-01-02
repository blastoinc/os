# VM downloads and release checklist

**Development builds only.** The [project page](https://blasto.dev/os/) and [GitHub Releases](https://github.com/blastoinc/os/releases) are the intended starting points. The table describes filenames for a future release. A project milestone, a successful file conversion or a passing QEMU test does not qualify a download for a different hypervisor.

**Installing alongside Windows in a disposable guest?** Use a [paired Windows kit](WINDOWS.md#build-one-windows-kit). It contains `BlastoSetup.exe` and the dedicated ISO. Ordinary preview ZIPs expect a blank VM disk and cannot use the Windows reservation. No Windows kit is approved for a personal PC or public release.

## Choose the guest CPU first

Use **arm64** on Apple silicon and **amd64** on an Intel Mac or an Intel or AMD Windows PC. Check **Apple menu → About This Mac** for the chip. On Windows use **Settings → System → About → System type**. Windows on ARM and physical Apple silicon are separate targets.

| Host and VM | Planned Desktop file | How to use it |
| --- | --- | --- |
| Apple silicon Mac, Parallels Desktop | `blasto-desktop-arm64.iso` | Create an ARM64 Linux VM and attach the installer ISO |
| Intel Mac, compatible Parallels Desktop | `blasto-desktop-amd64.iso` | Create an x86-64 Linux VM and attach the installer ISO |
| Apple silicon Mac, VMware Fusion | `blasto-desktop-arm64.iso` | Create an ARM64 Linux VM with the ISO |
| Intel Mac, VMware Fusion | `blasto-desktop-amd64.vmdk` | Attach the existing disk to a new UEFI VM |
| Windows x86-64, VMware Workstation | `blasto-desktop-amd64.vmdk` | Create a UEFI VM with the existing disk |
| Windows x86-64, Hyper-V | `blasto-desktop-amd64.vhdx` | Create a Generation 2 Linux VM and attach the disk |
| Windows or Linux x86-64, VirtualBox | `blasto-desktop-amd64.vdi` | Create a 64-bit Debian VM, enable EFI and use the existing disk |
| Linux, QEMU or KVM | `blasto-desktop-amd64.qcow2` or `blasto-desktop-arm64.qcow2` | Match the CPU, firmware and storage controller |
| Mac, UTM | `blasto-desktop-arm64.qcow2` or `blasto-desktop-amd64.qcow2` | Choose the matching CPU and import the disk |

Use `core` in place of `desktop` for the console edition. Also offer both ISO architectures as the common installation and recovery path. An ISO boots a live environment. A virtual disk contains an installed machine. A native Parallels bundle requires an actual Parallels export and a second-Mac import test. Never change a filename extension to mimic another product's disk format.

For Docker, see [CLI containers](CONTAINERS.md). A release should include the two Docker saves, a multi-platform OCI archive, an immutable Docker Hub tag and the published digest. A container uses the host kernel.

After local owner sign-in, [Common Apps](INSTALL.md#choose-common-apps) offers optional Debian software and desktop shortcuts. You can skip it, keep the VM offline and reopen it from the Desktop menu or with `blasto-apps`.

## Verify a signed download

The [download index](release/DOWNLOADS.md) supports a separate publisher signature over the file checksums. Each ISO and VM image also carries a detached signature named `<file>.asc`. When a qualified version is available, obtain its version and trusted release keyring independently. Download `downloads.json`, `SHA256SUMS`, `SHA256SUMS.asc`, `blasto-release-key.asc` and the file you want. You can verify just one ISO without downloading the other VM or container images. See [code signing](docs/CODE_SIGNING.md).

There is no official signed release yet. The local [private VM test folder](#make-a-private-vm-test-folder) below is unsigned. A local hash alone cannot establish who built the image.

## Move one file to a Mac or Windows PC

Use this for a **private, unsigned VM test**. Build on a [prepared Linux host](BUILD.md#host-prerequisites). Pick one row. A fresh build checks the native tools, assembles standard media, boots the ISO twice in QEMU and verifies the archive.

Check the [0.6.6-1 ZIPs and ISOs](docs/PREVIEW-066.md#check-the-files) built before the product page change, the [0.6.4-1 files](docs/PREVIEW-064.md#check-the-files) or the [previous VM Check files](RESULTS.md#private-previews-with-vm-check). For earlier builds, see the [Desktop ZIP and ISO checksums with firmware display support](RESULTS.md#desktop-on-a-firmware-display) and the [Core and earlier Desktop checksums](RESULTS.md#private-previews-with-a-disk-check-indicator). Use the hashes for your exact files. If you build a new copy, save the values printed by that build.

| Target computer | Fresh build command | File in `out/previews/` |
| --- | --- | --- |
| Apple silicon Mac | `scripts/build-iso arm64 desktop --preview-zip` | `blasto-desktop-arm64-preview.zip` |
| Intel Mac or x86-64 Windows PC | `scripts/build-iso amd64 desktop --preview-zip` | `blasto-desktop-amd64-preview.zip` |

Already built the ISO? Run `scripts/preview-kit arm64 desktop --zip` or `scripts/preview-kit amd64 desktop --zip` in the original checkout. For the console edition, substitute `core` for `desktop`. Keep all build inputs in place and reserve space for two additional ISO copies plus temporary filesystem inspection. Use standard images without additional packages or a product feed. The [archive writer](release/portable.py) checks each file again after compression and refuses to replace an existing ZIP.

1. Save both SHA-256 values printed by the Linux build host. Keep them separate from the transferred file. Copy only the ZIP to a private folder on your other computer.
2. Check the archive **before opening it**. On an Apple silicon Mac, open Terminal in that folder and run `shasum -a 256 blasto-desktop-arm64-preview.zip`. Use `amd64` on an Intel Mac. On x86-64 Windows, use PowerShell and run `Get-FileHash -Algorithm SHA256 .\blasto-desktop-amd64-preview.zip`. Stop if the value differs from the Linux ZIP digest.
3. Double-click the ZIP in Finder or choose **Extract All** in Windows Explorer. Open the folder containing `README.txt`. Check the ISO using the command printed in that guide and compare it with the Linux ISO digest. A local checksum cannot verify the publisher.
4. Create a new UEFI Linux VM with [one empty virtual disk](INSTALL.md#prepare-a-virtual-machine). Choose the extracted `.iso` as the virtual DVD. Start with networking and shared folders disabled. Try the live desktop, then use **Install Blasto OS** if the guest recognizes the correct blank drive. Shut down and eject the ISO before booting from disk.

For a local [file comparison page](#compare-private-files-offline), save the ZIP and ISO hashes from the original build.

The same ISO can be kept for recovery. These are manual test steps. [Parallels Desktop](#parallels-setup-to-qualify), VMware and Hyper-V require direct testing before support can be claimed. Keep the preview private.

## Compare private files offline

The optional [comparison page builder](scripts/preview-check-page) creates one HTML file for **private unsigned previews**. It works with standard Core and Desktop ZIPs. It never publishes them or changes their contents. For public media, follow the [signed download procedure](#verify-a-signed-download). Do not use this comparison if signature verification fails.

### On the Linux build host

Use your own completed preview build. Take the two SHA-256 values from the original build output, in the order ZIP then ISO. Keep that record separate. Replace the two example values below.

```sh
scripts/preview-check-page \
    --kit out/previews/blasto-desktop-arm64-preview.zip \
      ORIGINAL_ZIP_SHA256 ORIGINAL_ISO_SHA256 \
    --output out/Check-Preview.html
```

Repeat `--kit` with each distinct ZIP and its two hashes to cover up to four builds. Supply lowercase hexadecimal values. The builder checks the ZIP against the original digest, then checks the ISO and inventory against the checksum list and the ISO digest. It reads the archive without extracting it. It refuses unexpected files, duplicate entries, changed hashes, Windows kits and existing destinations. It does not repeat the initial media inspection or boot tests.

The HTML contains the standard filenames, byte counts, hashes, artwork and comparison code. It contains no ZIP, ISO or local path. Transfer it privately and send its printed SHA-256 through a separate trusted channel. A page supplied with a replacement download can lie about its contents.

### On a Mac or Windows PC

1. Before opening the HTML, **compare its SHA-256 with the trusted builder’s value**. On macOS, use `shasum -a 256 Check-Preview.html`. In Windows PowerShell, use `Get-FileHash -Algorithm SHA256 .\Check-Preview.html`. Stop on any mismatch.
2. Open the local HTML in a browser. You can disconnect first. Choose the computer and edition explicitly. For Apple silicon use arm64. Intel Macs and x86-64 Windows PCs use amd64. Windows on ARM needs separate testing.
3. Select the original ZIP. Wait for a match before extracting it to a new folder. Select the ISO inside. The page compares the filename, byte count and SHA-256 locally. Stop on any difference. Changing the host or edition clears both results.
4. Follow the [VM test sheet](docs/VM-TRIALS.md). Use a disposable VM. A match cannot identify the publisher or establish compatibility with the host.

Web Crypto needs the entire file in memory. The tool accepts ZIPs and expanded kits up to 1 GiB each and checks one file at a time. If the browser lacks Web Crypto, runs short of memory or cannot open local HTML, use the terminal commands in [the transfer steps](#move-one-file-to-a-mac-or-windows-pc) and compare both files with your original record.

## Test Mac and Windows ZIP handling

To check the transfer path after changing the ZIP writer, open the [Test Blasto OS workflow](.github/workflows/ci.yml). Choose a reviewed branch, `amd64`, `simulate` and `verify` under `preview_hosts`. The default is `skip`. Use a review branch to avoid the guest tests that run on `main`.

The [transfer test](tests/preview_transfer.py) uses the standard [Linux ZIP writer](release/portable.py) to package four small samples. Each contains 13 files, including a nonbootable marker in place of the ISO. No real installer or guest data crosses jobs.

| Host | Files checked | Native tools |
| --- | --- | --- |
| Apple silicon macOS | ARM64 Core and Desktop | `ditto`, `shasum` |
| Intel macOS | amd64 Core and Desktop | `ditto`, `shasum` |
| x86-64 Windows Server | amd64 Core and Desktop | `Expand-Archive`, `Get-FileHash` |

Each host checks the ZIP digest, extracts into a temporary path with spaces, compares the directory tree and contents, and checks the media digest. The host must detect a changed media file and a shortened ZIP. A separate step [checks local VM prerequisites](docs/VM-TRIALS.md#check-the-host-before-moving-the-iso). It reports both products for the runner OS without starting a guest. A missing app is an observation. A mismatched host OS or CPU fails this step.

Still verify the actual ZIP and ISO from your own build and record [VM installation and recovery](docs/VM-TRIALS.md) on the intended product.

## Make a private VM test folder

Use a [Linux build host](BUILD.md#host-prerequisites), a fresh standard build and a private transfer method. Pick one guest CPU. This example prepares an Apple silicon Desktop test. Use `amd64` for Intel Macs and x86-64 Windows PCs or `core` for a console guest.

```sh
scripts/build-iso arm64 desktop
scripts/preview-kit arm64 desktop
(cd out/previews/desktop-arm64 && sha256sum --check --quiet SHA256SUMS)
```

If the standard ISO already passed its two live boots, start at the second command. Keep the original powered-off build guest, local package cache, installer sources and compiled tools in place. The transfer check compares each Common Apps file in the ISO with that build, including the native catalog for the chosen CPU. Rebuild from one revision if the files differ. Allow space for a second copy of the ISO and several GiB of temporary storage. Use an ordinary account. The [tool](release/preview.py) leaves any previous folder untouched.

Copy **only** `out/previews/desktop-arm64/` to the second computer. Keep the SHA-256 value printed on the build host for comparison. The folder contains the ISO, a plain-text setup guide, package list, [notice inventory](release/INVENTORY.md) and checksums. It excludes the source disk, seed, machine logs and optional product packages. Standard Desktop media can still offer [opt-in product page links](APPS.md).

On a Mac, open Terminal in the copied folder and run `shasum -a 256 -c SHA256SUMS`. On Windows x86-64 open PowerShell in the matching amd64 folder and run `Get-FileHash -Algorithm SHA256 .\blasto-desktop-amd64.iso`. Compare the ISO digest with the trusted build output before attaching the ISO in a [disposable test VM](INSTALL.md#prepare-a-virtual-machine). A checksum copied beside the image cannot authenticate the publisher.

The [network check](release/network_defaults.py) reads the unmounted live image. It verifies that Core uses DHCP on Ethernet and Desktop selects NetworkManager. It requires the default host name, an empty machine ID, the D-Bus link and the expected Netplan file and permissions. It rejects extra Netplan entries, the persistent interface naming rule, saved NetworkManager connections and leftover data in the checked lease and radio directories. A clean image still needs a networking test on each intended host.

The tool checks the local source manifest, standard ISO file list, UEFI CPU, installer entries, filesystem, kernel and package database. It rejects extra files such as an app bundle and checks for leftover build identity. Use it only with untouched project builds. It cannot sanitize personal disks, establish provenance or certify host support. The [four test folders](RESULTS.md#private-vm-test-folders) are unsigned. Do not redistribute them.

## Parallels setup to qualify

Use the [Mac and Windows test sheet](docs/VM-TRIALS.md) to record the exact host versions, CPU, controller, installation, recovery and repeat run for each product.

These steps are for a test release after the ISO and installer have been validated on the intended Mac.

1. Install [Parallels Desktop](https://www.parallels.com/products/desktop/) from the vendor. Download the Desktop ISO for the chip in your Mac. Verify the publisher's signature on the checksum file and check the ISO with `shasum -a 256` on macOS.
2. Create a new VM from the ISO. If detection fails, select Linux and the matching Debian architecture. Use UEFI and a new empty virtual disk. Start testing with 2 virtual CPUs, 4 GiB RAM and a 24 GiB dynamically allocated virtual disk. Leave physical disks and shared folders disconnected.
3. Boot the ISO and run [Blasto VM Check](INSTALL.md#inspect-a-vm-before-setup). Try the desktop, terminal, network controls and display resizing. Stop if the installer cannot identify the new virtual disk or the CPU is wrong.
4. Check the proposed layout and confirmation phrase. After installation, shut down, disconnect the ISO, and boot from the virtual disk. Confirm a local sign-in and successful network connection. Keep the [standard Desktop ISO](RESULTS.md#one-desktop-iso-for-setup-and-recovery) for offline checkpoint recovery. Follow the [restore instructions](INSTALL.md#restore-a-checkpoint) to run the terminal commands on the live system.
5. Verify a checkpoint, update, rollback and a later boot with new files preserved in the home directory. Record the Mac model, host OS version, Parallels version and image checksum.

A **Model unconfirmed** result means the live session could not match the manufacturer's disk attributes. Confirm the guest is using a new virtual hard disk. If the separate setup preview refuses it, stop there. Treat an unrecognized virtual device as a compatibility issue. Record it and use a qualified host. Avoid enabling disk passthrough or disabling security settings on the physical computer.

## Build and check local disk formats

Use a trusted, powered-off, standalone QCOW2 created by the project. Never export personal files or a disk containing credentials. The exporter accepts only an ordinary QCOW2 under the checkout's `out/` directory. It obtains the VM lock, checks the source and writes private files to `out/exports/`. Existing exports stay in place.

On the [Linux build host](BUILD.md), install `qemu-utils`, then run the following checks.

```sh
scripts/check
out/download-amd64 parallels arm64 desktop
out/download-amd64 hyper-v amd64 desktop
python3 tests/exports.py
```

The [Blasto selector](src/download.blasto) prints the planned local name or a reason for refusal. The suffix identifies the host. The argument selects the guest CPU. On the reference x86-64 host, the Parallels example prints `blasto-desktop-arm64.iso`.

On an ARM64 Linux host with [the native tools built](VM-HOST.md#arm64-on-github) and `qemu-utils` installed, run `out/download-arm64 parallels arm64 desktop` and `python3 tests/exports.py`. The exporter and disk boot test select `download-arm64` on this host even for x86-64 guests. If the native tool is missing, run `scripts/build-tools` on a configured build host.

The conversion test checks ten temporary 16 MiB disks. For each edition, it checks QCOW2 on both guest CPUs and VMDK, VHDX and VDI for x86-64 guests. It compares sectors and checksums without starting a VM. Follow the [host test sheet](docs/VM-TRIALS.md) to check an actual installation.

For a local amd64 Desktop disk, use the following examples. Replace the source path with the actual shut-down disk. A label supplied to the tool does not prove which software or CPU is inside the file. Check the guest inventory and architecture first.

```sh
scripts/export-vm out/desktop-amd64/desktop.qcow2 amd64 desktop vmdk
scripts/export-vm out/desktop-amd64/desktop.qcow2 amd64 desktop vhdx
scripts/export-vm out/desktop-amd64/desktop.qcow2 amd64 desktop vdi
scripts/export-vm out/desktop-amd64/desktop.qcow2 amd64 desktop qcow2
(cd out/exports && sha256sum -c blasto-desktop-amd64.vhdx.sha256)
```

The exporter checks virtual sizes and compares every guest-visible sector with `qemu-img compare`. Local checksums identify those files only. On December 25, 2026 the conversion tests passed on patterned disks and on offline Debian kernel-test guests with 8 GiB virtual disks. The amd64 source matched all four formats and the arm64 source matched QCOW2. Source digests remained unchanged. The BlastoSpec tests also exercise the VM launcher lock and inject a changed sector before comparison to verify that a mismatch blocks publication. These guests contain per-VM state and must stay private.

### Check a VHDX on Windows

Use this step on a detached copy before trying Hyper-V. Keep the original private and shut the VM down. From the Linux builder, record both the SHA-256 and the **virtual bytes** printed by `scripts/export-vm`. The smaller file size on disk is a different number. Get these values directly from the trusted builder.

Copy the exported file to an uncompressed local drive without links or junctions. Keep its original x86-64 Core or Desktop name. From the same reviewed source checkout on the Windows PC, open 64-bit Windows PowerShell. Supply the full path and the builder's values.

```powershell
$hash = Read-Host 'SHA-256 from the builder'
$size = Read-Host 'Virtual bytes from the builder'
.\scripts\check-vhdx.ps1 -Path 'C:\VMs\blasto-desktop-amd64.vhdx' -Sha256 $hash -VirtualBytes $size
```

The [script](scripts/check-vhdx.ps1) uses [Windows virtual disk information](https://learn.microsoft.com/windows/win32/api/virtdisk/nf-virtdisk-getvirtualdiskinformation) to check for a detached dynamic VHDX with 2 MiB blocks and 512-byte logical sectors. It requests read-only information without opening parent disks, attaching the file or changing a partition. Stop on a mismatch. Keep Windows security settings intact.

For a development trial, use the [private Core import check](docs/VM-TRIALS.md#import-a-fresh-core-vhdx-on-hyper-v). It builds its own disk, starts two copies on the same Windows runner and removes the files. It cannot check your local disk.

A match checks the transfer and the reported disk geometry. It cannot establish the source of the file, the actual guest architecture or a successful Generation 2 boot. Record a real [Hyper-V trial](docs/VM-TRIALS.md) separately.

### Boot the converted disks in QEMU

On the [Linux build host](BUILD.md#host-prerequisites), build the native tools and the matching [standard ISOs](INSTALL.md). Leave each ISO and its checksum together. Desktop also needs the matching Core ISO. Run the [offline conversion trial](tests/export_boot.py) as a regular user. Reserve space under `out/` for a temporary installation, one conversion and its writes.

```sh
python3 tests/export_boot.py amd64
python3 tests/export_boot.py arm64
python3 tests/export_boot.py amd64 --profile desktop
python3 tests/export_boot.py arm64 --profile desktop
```

Each command creates one blank disk and installs with a locked disposable account. The test converts that installation to each planned disk format for its CPU. It starts each conversion with fresh UEFI variables, no ISO and no network. A temporary overlay receives all writes. Two disk boots must find the installed system and verify that files in the home directory and root filesystem survive a restart. The test checks the original, each base disk, each overlay and the ISO digests. Temporary VM files are discarded. The test never accepts a user disk.

The [four installed guest trials](RESULTS.md#booting-exported-disks) passed 20 boots across ten conversions. QEMU reads these files through its own drivers and presents a VirtIO disk to Linux. This checks file conversion and bootability under QEMU. Direct import, boot, networking and recovery checks on the [target hypervisors](docs/VM-TRIALS.md) remain separate.

### Check two copies of a VM disk

The [logged results](RESULTS.md#two-independent-copies-of-every-planned-format) cover 40 QEMU starts from the four VM Check previews. Native imports still need separate trials.

Start with the same standard media and prerequisites as the conversion test above. Run each trial on the build host as an ordinary user.

```sh
python3 tests/export_boot.py amd64 --check-identity
python3 tests/export_boot.py arm64 --check-identity
python3 tests/export_boot.py amd64 --profile desktop --check-identity
python3 tests/export_boot.py arm64 --profile desktop --check-identity
```

This mode checks just the QCOW2 export. It installs a fresh system, shuts it down and converts the disk before the first installed boot. Two independent copies share that read-only disk. Each gets its own writable overlay and UEFI state. The test starts and shuts down each copy twice without networking.

To repeat the copy test across **all planned formats** from one installation, use this option in place of `--check-identity`.

```sh
python3 tests/export_boot.py amd64 --check-all-identities
python3 tests/export_boot.py amd64 --profile desktop --check-all-identities
```

An amd64 trial covers QCOW2, VMDK, VHDX and VDI. Each gets two fresh overlays with two offline starts each. All eight copies must have distinct machine IDs, including across formats. The two boots of each copy must match. Each ARM64 trial still covers only QCOW2. The test runs the converted files under QEMU with VirtIO storage. It cannot qualify another product's actual import, boot firmware or storage controller.

The [guest check](tests/export_identity.py) requires a well-formed Linux machine ID and the D-Bus link to that file. The same VM must keep its ID and home test file across both boots. The second VM must have a different ID and start without the first VM’s file. The test compares temporary values in memory. It never prints the IDs or retains the consoles from the disk boots. If a Desktop copy reports a VirtIO GPU warning during shutdown, the test stops even if both IDs matched and QEMU exited successfully. Keep the result open and repeat the full trial after investigating.

[All 16 disk boots](RESULTS.md#two-independent-copies-of-each-qcow2-disk) passed in QEMU. This checks one piece of [release preparation](LICENSING.md#before-distributing-an-image). A reusable disk still needs a separate review of accounts, first sign-in, host keys, random seeds, logs, filesystem identifiers and user data. Keep all test disks private.

## Inspect a local kernel

The [kernel inventory](tests/kernel_inventory.py) checks 50 Linux driver names on a standard ISO. It reads the kernel and files without booting the guest or loading a driver. Run it on the [Linux build host](BUILD.md) with the original checkout, matching native Common Apps binary, ISO and its checksum. Allow space for extraction in a private temporary directory.

```sh
python3 -I tests/kernel_inventory.py amd64 core
python3 -I tests/kernel_inventory.py amd64 desktop
python3 -I tests/kernel_inventory.py arm64 core
python3 -I tests/kernel_inventory.py arm64 desktop
```

For example, look up `vmw_pvscsi` and `nvme` before choosing the disk controller on an ARM64 guest. The [measured files](RESULTS.md#kernel-driver-files) explain why NVMe is the better first test on that kernel.

| JSON value | What was verified |
| --- | --- |
| `built-in` | The matching kernel lists the driver in `modules.builtin`. |
| `early` | The live initial RAM filesystem lists the module for early loading. Its bytes match the module on the root filesystem. |
| `module` | The root filesystem has the module. The live early loader does not list it. |
| `absent` | Neither kernel index lists this name. |

An unreadable or inconsistent indexed file stops the command. The report includes the ISO digest, kernel version and installed package names starting with `firmware-`. Device tests are a separate step. An empty firmware package list does not establish which firmware files a device needs or whether they are available.

### Check the drivers copied to disk

The live ISO and the installed system start with different files. To check the copy of Debian’s `/boot/initrd.img` that the installer uses, install `zstd` on the build host and add `--installed` to the inventory command. For example, run this command for Desktop on Apple silicon.

```sh
python3 -I tests/kernel_inventory.py arm64 desktop --installed
```

Read `installed_boot.drivers` for the 18 selected names. Keep the ISO and initramfs digests with your test record.

| Value | Meaning for startup from disk |
| --- | --- |
| `included` | The module and its listed dependencies match the installed files, CPU and kernel. |
| `built-in` | Both indexes identify a driver compiled into the kernel. |
| `omitted` | The installed kernel has the module, but the boot archive omits it. |
| `absent` | Neither installation index lists the driver. |

The check reads the current Debian 13 layout of a plain archive followed by a Zstandard archive. It stops on an inconsistent index, a changed driver or an unsupported archive layout. It never loads a module. The [four preview reports](RESULTS.md#storage-drivers-for-the-installed-system) cover the files available before the first update. Confirm the controller, actual driver binding and installed boot on the target machine.

## Storage controller tests

After building the two [Core ISOs](BUILD.md#live-iso), run the following checks as an ordinary user on the Linux build machine. The fixture creator uses `mkfs.ext4` on new regular files. The host checks require `blkid` from util-linux.

```sh
python3 tests/controller_probe.py amd64
python3 tests/controller_probe.py arm64
```

Each QEMU guest boots its verified optical image with seven labeled 24 MiB test disks. The [guest check](tests/guest-controllers) follows the sysfs path for each label to its driver. It requires distinct, unmounted disks and a separate result for each controller. On ARM64 the guest can report unavailable PVSCSI only after confirming an unbound PCI device, no kernel module and no disk label. The test attaches no host disks or network adapters. Writes go to temporary overlays. The runner checks the original disk hashes after shutdown.

| Model in QEMU | Expected Linux driver |
| --- | --- |
| VirtIO block | `virtio_blk` |
| VirtIO SCSI | `virtio_scsi` |
| NVMe | `nvme` |
| SATA | `ahci` |
| LSI 53C895A | `sym53c8xx` |
| LSI SAS1068 | `mptsas` |
| VMware PVSCSI | `vmw_pvscsi` on amd64. Unavailable on this arm64 kernel. |

The emulated SAS controller and its disk have distinct nonzero addresses. Boot the guest from the normal optical device. These tests read the additional disks after Linux starts. See the [per-CPU results](RESULTS.md#guest-storage-controllers). On Apple silicon, test an NVMe disk first. The current ARM64 kernel cannot use VMware PVSCSI. These tests cover device discovery and reading ext4 labels. Verify installer authorization, writing, booting from the installed disk, recovery and guest tools on each target hypervisor separately. For separate [firmware, installation and rollback checks](INSTALL.md#test-a-storage-controller), try QEMU NVMe or VirtIO SCSI on either CPU. The reference UEFI firmware stopped at the shell on arm64 AHCI and amd64 PVSCSI. These combinations remain unavailable to the installer test.

## Virtual Ethernet tests

Use the [standard Core ISO](BUILD.md#live-iso) to test virtual Ethernet adapters without installing the guest. Run each command on the Linux build host with its matching local media.

```sh
python3 tests/ethernet_probe.py amd64
python3 tests/ethernet_probe.py arm64
```

The [test](tests/ethernet_probe.py) boots the live ISO without a virtual hard disk. It attaches five adapters to five separate QEMU user networks. Each network permits local DHCP and blocks outbound traffic. There is no forwarding rule or bridge to the host. For each adapter, the [guest](tests/guest-ethernet) checks the expected test device, carrier and dynamic IPv4 address on its subnet. The host checks the bound kernel driver and requires all five results.

Use the [results](RESULTS.md#emulated-ethernet-adapters) to pick a model for further testing. The test does not measure throughput, DNS, internet access, Wi-Fi or guest tools. Test an actual VM product separately with its own Ethernet implementation and host network settings.

## Release gate

- Build new, sanitized images. Verify architecture, profile, bootloader and package inventory against the [compatibility table](README.md#compatibility).
- Require a full boot, installation or import, shutdown, second boot and [Btrfs rollback](RECOVERY.md) on the named product. Repeat from the downloaded bytes on a clean second VM. Check disk and video drivers, networking, time, clipboard opt-in, power controls, display scaling and recovery media.
- Publish the validated downloads together with the tested host and VM versions, exact sizes, signed checksums, source and notices, a package inventory, known issues, support dates and a security contact. Complete the [license review](LICENSING.md) first.
- Include a versioned download index and immutable container references. Leave unqualified combinations marked pending. Retest before adding native VM bundles or promoting any preview.
