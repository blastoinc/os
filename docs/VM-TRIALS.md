# Mac and Windows VM test sheet

Use this sheet for one exact [Blasto OS build](../DOWNLOADS.md#move-one-file-to-a-mac-or-windows-pc). Run each combination on the named host product. Record QEMU results [separately](../RESULTS.md). An imported virtual disk, a booted ISO and a working installed system answer different questions.

## Estimate the work

For a first budget, allow for **six host and product combinations**. Testing Core and Desktop twice each gives 24 fresh installs across the six rows. That assumes both editions will be offered on each host and the [second test uses a clean VM](../PLAN.md#6-mac-and-windows-vm-release-gate). It excludes retests, release signing, hardware trials, Windows dual boot and optional product services.

| Physical host | VM product | Guest CPU | Core A | Core B | Desktop A | Desktop B |
| --- | --- | --- | --- | --- | --- | --- |
| Apple silicon Mac | Parallels Desktop | arm64 | — | — | — | — |
| Apple silicon Mac | VMware Fusion | arm64 | — | — | — | — |
| Intel Mac | Compatible Parallels Desktop | amd64 | — | — | — | — |
| Intel Mac | Compatible VMware Fusion | amd64 | — | — | — | — |
| Intel or AMD Windows PC | VMware Workstation | amd64 | — | — | — | — |
| Intel or AMD Windows PC | Hyper-V Generation 2 | amd64 | — | — | — | — |

Copy the sheet before testing. A dash means untested. Use **passed**, **failed** or **blocked** and link each cell to a private test record. If a product version is unavailable, leave that row blocked. A passed cell covers only its exact build and configuration.

For each product, time a first run of both editions. Track hands-on minutes separately from downloads, builds and unattended restarts. Double the sum of those first-run hands-on minutes to estimate two passes, divide by 60 for hours, then add time for failed cases. Parallel testing can shorten elapsed time. Record additional licenses, machines and hosted runner costs separately. The [automated NVMe trials](../RESULTS.md#desktop-on-an-nvme-disk) include system startup, installation and recovery. They cannot predict manual effort on these hosts.

On the Linux build host you can [rehearse cancellation, two sign-ins and rollback in QEMU](../INSTALL.md#check-cancellation-and-two-sign-ins) before testing the same ISO on a Mac or PC. Keep those results separate from this table.

On a hosted Windows runner, [two graphical Desktop installations](#desktop-results-on-hosted-windows) passed the sign-in and recovery checks. The [separate disk reservation test](#reading-windows-test-disks) covers a different stage of Windows setup. Neither result fills a cell in the physical host table.

## Check the host before moving the ISO

From a reviewed source checkout with Python 3.10 or later, run the command for the product you want to try. Use a regular account. The checker does not launch the app, change any settings, list VMs or start a guest.

| Host | Product | Command |
| --- | --- | --- |
| Mac | Parallels Desktop | `python3 -IB tests/preview_host.py parallels` |
| Mac | VMware Fusion | `python3 -IB tests/preview_host.py fusion` |
| Windows | VMware Workstation | `python -IB tests/preview_host.py workstation` |
| Windows | Hyper-V | `python -IB tests/preview_host.py hyper-v` |

Use `media=arm64` for Apple silicon and `media=amd64` for Intel Macs and x86-64 Windows. `media=none` means stop and check the host. The Mac check accounts for Rosetta. The Windows check asks for the native system CPU. Windows on ARM remains outside this test matrix.

Read `next` and the line below it. Exit 0 means continue with the manual checks below, 1 means investigate a prerequisite and 2 means check the command. For example, a Mac app in a custom folder can produce `next=app` even when installed. Confirm the path, version and license yourself.

On Macs the [checker](../tests/preview_host.py) looks for an application marker under `/Applications` and checks `kern.hv_support`. On Windows it looks for Workstation under the usual Program Files folders on the system drive and asks Windows about virtualization. A running hypervisor can make that feature test inconclusive. For Hyper-V it checks the local management service and reads the local host with the system PowerShell module. If access is restricted, consult the administrator. Keep security settings intact.

Leave the table unchanged until you have tried an installation. Keep host paths, serial numbers and machine names out of shared reports.

## Try a Generation 2 DVD on the Windows runner

For a private preview on your own Windows PC, follow the [VM setup steps](#before-the-first-boot). The optional GitHub job below is a smaller test of the UEFI boot path and the driver for a Hyper-V virtual DVD. It never attaches a hard drive, changes a physical device or runs the Windows installer.

In **Actions → Test Blasto OS → Run workflow**, choose **amd64**, **simulate** and **skip** for `preview_hosts`. Leave `hyperv_dvd` on **skip** for ordinary runs. The two other choices use a Windows Server 2022 runner after the usual Linux checks.

| Selection | Expected result |
| --- | --- |
| **prepare** | On a reviewed branch or `main`, assemble and hash the DVD and check access to the local Hyper-V service. Stop before creating a VM. |
| **boot** | On `main` only, start one temporary Generation 2 VM with 1 GiB of RAM, no network adapter and just the test DVD. Verify the driver, media and shutdown, then remove the VM. The normal `main` package simulation also runs separately on Linux. |

The Linux job passes an empty ISO layout with the [guest check](../tests/hyperv-init) and no Debian package contents. The [assembler](../tests/hyperv_media.py) on Windows fetches three Debian packages, checks their sizes and SHA-256 values, then inserts the optical GRUB loader, the same amd64 kernel used for the 0.6.4 previews, selected kernel modules and BusyBox. No ISO or installer kit is uploaded.

**The diagnostic is unsigned.** The [test script](../tests/windows/hyperv-dvd.ps1) switches off Secure Boot only in the new disposable guest and uses its first serial port. Keep host security settings intact. A missing service, unavailable virtualization, a failed download or a missing driver leaves the boot unverified.

A successful boot must report x86-64 UEFI, find the DVD on the Hyper-V storage driver and read back this run’s value from the mounted read-only ISO. The guest must shut down by itself, and the ISO hash must stay unchanged. A result from a QEMU SATA DVD cannot count as a Hyper-V read.

This small test ends in the initial filesystem. It omits the normal live root, installer and desktop. Keep the four Windows PC Hyper-V cells open until both full editions pass the [installation and recovery checks](#test-each-installation) in fresh VMs.

## Rehearse a private test transfer

The manual [Hyper-V test transfer](../.github/workflows/hyperv.yml) on `main` defaults to exchanging **one MiB of synthetic data** between GitHub-hosted Linux and Windows jobs. It starts no VM. Do not supply an ISO, a Windows installer kit, personal data or a release key.

1. In Actions, select **Hyper-V test transfer** on `main` and run the sample.
2. Check that the Linux job sealed the sample. In the Windows job, look for confirmation that all 1,048,576 bytes matched and the temporary key was removed.
3. If either job fails, rerun both together. A different run or attempt uses a fresh recipient and separate artifact names.

Anyone with repository read access can download the two temporary Actions artifacts for one day. One contains a public certificate. The other contains an encrypted sample and public checksums. The Windows job creates a temporary private key outside both upload directories. Only that job opens the sample. This assumes both hosted runners, the reviewed workflow, pinned actions and GitHub artifact service are trusted. The certificate identifies this test recipient only. It cannot authenticate an OS publisher or approve redistribution.

## Boot a new Core ISO on its Windows build host

In **Actions → Windows build check**, choose `main` and **core-live** to run this optional test. The default **probe** checks the tools. **core** ends after the two [software-emulated boots](../BUILD.md#check-the-windows-build-prerequisites) inside WSL. Every choice uses a single runner and uploads no media.

**This development ISO is unsigned.** Only the new Generation 2 guest has Secure Boot turned off. The test does not change host security settings or start the Windows installer.

1. Build the standard x86-64 Core ISO as an unprivileged Linux user. Copy that file to a new local Windows directory. Match its size, volume label and SHA-256 to the inspected build. Remove the WSL distribution before starting the Hyper-V guest.
2. Check the run, commit, attempt and ISO again. The [Hyper-V test](../tests/windows/hyperv-live.ps1) starts a new VM with 2.5 GiB of memory, two processors, a read-only DVD, no hard drive and no network adapter. Confirm UEFI, the Hyper-V storage driver and the live system from inside the guest.
3. Require a normal shutdown, VM removal and an unchanged image. Remove the temporary Windows copy. A forced shutdown during cleanup cannot pass.

A successful run checks a diskless Core boot on the selected Windows Server runner. Keep the Windows PC, Desktop, installation and recovery tests open. The separate [transfer workflow](#rehearse-a-private-test-transfer) exchanges files between two runners.

## Import a fresh Core VHDX on Hyper-V

Choose **core-import** in **Windows build check** on `main`. This manual job creates a private disk for the test. It accepts no disk path, external ISO or URL. The runner does not publish or retain a disk for download.

1. Build the x86-64 Core ISO inside the temporary WSL distribution and boot it twice. Install Core offline with the non-owner test account on a new 4 GiB QCOW2 disk. Shut down before starting the installed system.
2. Run [the Linux exporter](../DOWNLOADS.md#check-a-vhdx-on-windows). Compare the guest sectors, recheck the source and match the Linux hash to the private Windows copy. Remove the WSL distribution before using Hyper-V.
3. Run the native Windows detached disk check on the original. Make two copies in succession. Attach only the copy to a new offline Generation 2 VM with no DVD, one SCSI disk and Secure Boot off for this unsigned test.
4. Start each copy twice. Require the installed Btrfs mounts, a non-administrator account, the Hyper-V SCSI driver, an independent machine identity, a new home marker and the same marker and identity on restart. Compare temporary values only in the serial worker. Keep the identifiers and console private.
5. Require guest shutdown on every start. Remove each VM and its disk, check the original again and delete the temporary export. Forced cleanup after a failure cannot establish a pass.

This trial covers the Core conversion and import path on the named Windows runner. Record Desktop, Windows PC models, other hypervisors and Windows dual boot separately. Use a clean second installation for the [host matrix](#estimate-the-work). Two copies of one installation cannot fill both cells.

## Install an app on offline Hyper-V Core

In **Windows build check** on `main`, choose **core-app**. This optional test needs one temporary Windows Server runner and no Windows setup kit. It repeats [all five Core starts](#install-and-recover-core-on-hyper-v) on a second empty VM. Keep using the regular Core check to test first boot without any DVD.

**Unsigned development media.** Secure Boot is off in these two Generation 2 guests only. Neither guest has a network adapter or access to a physical disk. Each writes to its own new 4 GiB VHDX.

1. Build the standard Core ISO. As the WSL build user, fetch three Debian 13.8 files over HTTPS for a separate temporary DVD. Check the pinned release file, amd64 index and `htop` package. Verify both images after copying to Windows and remove the temporary distribution.
2. Cancel and repeat the Core installation. Detach the live ISO. Attach the read-only Debian DVD for the first owner login and start from disk.
3. Check the installed source list. Use a temporary bind mount to point the app picker at the DVD. Keep the Debian keyring, APT verification and automatic Btrfs checkpoint hook. Cancel once, verify that the app is absent, then pick it again and confirm.
4. Verify the new checkpoint, installed package, executable, cache cleanup and restored source list. Save test files in home and under `/var/tmp`. Shut down, detach the DVD and check the package and files on another disk boot.
5. Start the live ISO, cancel recovery, then restore the checkpoint recorded immediately before package installation. After restarting without a DVD, verify that the app and temporary file are gone and the home file survived. Check the unchanged images and cleanup after each VM.

The app checks and picker send one byte every 100 ms to give the guest time to read each key. A stale result or an unexpected shell prompt stops the check immediately. A fixed step such as `CANCELLED-reply-order` identifies a reply that arrived out of order. A wait ending at `CANCELLED-reply` alone cannot establish whether cancellation succeeded. The worker keeps the terminal text private.

The test exercises the CLI and offline package recovery. It cannot qualify an Internet mirror, a signed Blasto release, the Desktop app picker, Windows dual boot or a physical PC. If Debian replaces any of the three inputs, update the [reviewed pins](../tests/hyperv_app_disc.py) together before another trial.

## Read Windows reservations in installed Core

Choose **core-reservation** in **Windows build check** on `main`. The manual job builds a new amd64 Core ISO inside WSL. It installs on a fresh 4 GiB Hyper-V disk with networking disconnected and no Windows disk attached. The worker keeps the temporary owner's password in memory. It removes the DVD before the next two starts.

On the same Windows runner, [the NTFS exercise](../WINDOWS.md#developer-checks) creates two temporary 96 GiB VHDX files one at a time. Each goes through a real NTFS shrink and the Windows reservation code. One layout aligns the boot reservation with a virtual disk payload block. The other shares a block with the last NTFS sector. The original stays detached while Core reads a separate copy.

Each owner boot starts with the 4 GiB system disk alone. Core checks the installed filesystem and the primary driver before the host rechecks the copy hash, attaches the copy at SCSI 0:1 and confirms the new layout. Linux has up to 36 polls to discover the six partitions. Reject a missing, extra, mounted or swapped disk. If the job stops, the last named step identifies the check in progress. It does not establish the cause.

After the host confirms attachment, leave the serial port idle for five seconds. Send the short terminal setup command at 100 ms per byte. Require each printable key to echo before sending the next one during the public disk checks. Verify the challenge and prompt for every check. Require echo to be off again before requesting administrator access. A reply out of sequence ends that attempt. The original 32-minute limit for each start includes these waits.

The `preflight` step sends the full installed-system check with each key acknowledged. The worker saves the check as a read-only Bash function in the guest shell and runs it after attachment. During the same preflight it prepares a second read-only function that repeats the check and prints the result for this test. The terminal must confirm that echo is off and return a fresh prompt. At that point, the only input for this check is the function name `blasto_recheck` and a newline (15 bytes). It must produce the exact current challenge response followed by a new prompt. Unexpected output, a changed layout or an attempt to reuse the preparation stops the test before the access request.

The worker sends private commands at 100 ms per byte, requests administrator access once and verifies persistence before sending the reader. The last step name identifies the system check (`owner`), access question (`request`), private response (`answer`), confirmation (`privilege`) or persistence check (`state`). The suffix `-reply` or `-prompt` identifies the response still required. The worker stops on an unexpected reply or data buffered after a prompt. It never publishes terminal text.

If the installed-system check stops at `owner-reply`, look for a more specific label before the access request. The first conflict ends the run even when the expected reply arrives later. These labels describe the serial exchange only. None proves the Windows space is safe to use.

| Last step | What the worker observed |
| --- | --- |
| `owner-failure` | The guest reported a failed check. |
| `owner-abort` | The console signaled a kernel panic or a return to firmware. |
| `owner-link` | The stream ended, a read failed or the console limit was reached. |
| `owner-shell`, `owner-more` | A shell prompt or continuation prompt arrived too soon. |
| `owner-challenge`, `owner-ending` | The owner reply was wrong, or the correct challenge had a broken line ending. |
| `owner-early` | An unexpected protocol message arrived. |
| `owner-clock`, `owner-output` | A known clock notice or unclassified text interrupted the check. |
| `owner-echo` | The terminal returned the short function name. Check the echo setting. |
| `owner-command`, `owner-bash` | Bash reported an unknown command or another shell error. |
| `owner-tool` | A message started with the name of a package, mount or terminal tool. |
| `owner-space`, `owner-control` | A line contained only spaces or tabs, or included a control character. |
| `owner-console`, `owner-framing` | A timestamped console line appeared or the reply had extra text before its label. |

These labels describe the first rejected response. They cannot establish its cause. The worker stops before asking for access and keeps the response private.

Open only the second disk for reading. The guest acknowledges each block of the test program and compares its SHA-256 digest to the reviewed source before running it. The reader drops administrator privileges after opening it. It checks the GPT and NTFS records against the detached image before and after running the [installer's scan](../installer/target.py) across the 128 MiB boot area and the remaining 32,640 MiB. Require every progress interval, sufficient read traffic, no writes or discards, a clean shutdown and an unchanged original. Stop on any nonzero data. A different volume can leave old data after a shrink.

This trial checks access to the reserved space. It has no Windows operating system, boot manager or user data. It does not install on the second disk. Keep [dual boot](../WINDOWS.md) open until both systems start and Windows survives interrupted setup in a backed-up disposable guest. The job uploads no disks, installer kits or credentials.

### Reading Windows test disks

**Both 32 GiB scans passed on January 1, 2027.** The [Hyper-V run](https://github.com/blastoinc/os/actions/runs/53173360557/job/164660328619) used [amd64 Core ca25e6ab8](https://github.com/blastoinc/os/commit/ca25e6ab80d0a5c1998a5eca9fc04d60073922c2). Core installed on a separate 4 GiB disk before the host attached either test disk. For each of two subsequent starts, Windows supplied a copy of a disposable 96 GiB VHDX after shrinking its NTFS volume.

- On the aligned copy, the boot area started at a VHDX payload block boundary.
- On the shared copy, the boot area shared a payload block with the last NTFS sector.

Core read all 32 GiB on each copy, including the 128 MiB boot area. Both scans found only zeroes. Neither second disk recorded writes or discards. The original files retained their SHA-256 hashes. Shutdown and cleanup passed.

Neither disk contained a Windows installation. This result leaves dual boot and Windows recovery after interrupted setup unverified. The new diagnostic labels distinguish more kinds of unexpected replies. The successful run does not explain the two earlier stops below.

The [January 1 reservation run](https://github.com/blastoinc/os/actions/runs/53144853421/job/164570611160) installed [Core from 0f85d5079](https://github.com/blastoinc/os/commit/0f85d507927482a66dc41f90c5fb1f2e8ce44a1b) before attaching a Windows fixture. It stopped at `aligned owner-output` after attachment, before the access request. The first response contained unexpected output. The label alone cannot identify the cause. That run completed neither layout.

The [follow-up run](https://github.com/blastoinc/os/actions/runs/53156620678/job/164607575289) tested [Core from 922645a9f](https://github.com/blastoinc/os/commit/922645a9f4c3090d40d961bd7b5bae687106ff2f). Core installed on the separate disk. The run stopped at `aligned owner-output`. Unexpected output interrupted the repeat installed-system check before the worker requested administrator access. The cause is still unknown. The run confirmed neither reservation scan. The runner removed the temporary Core VM.

## Test DHCP, DNS and HTTPS on a private Hyper-V switch

Choose **core-services** in **Windows build check** on `main`. This trial installs Core once on a new 4 GiB VHDX. For a transfer test without disks, choose [core-link](#check-ethernet-between-two-private-hyper-v-guests).

1. The Windows runner builds and verifies a standard x86-64 Core ISO in WSL. After WSL cleanup it creates two temporary Generation 2 guests with two CPUs and 2.5 GiB RAM each. Secure Boot is off only in the unsigned test guests.
2. The runner attaches both DVDs at SCSI 0:1, leaving 0:0 for the new server disk. It verifies the server slots before starting, during setup and after shutdown. The first VM installs offline without a network adapter, shuts down and loses its DVD. The test attaches both guests to a new private switch. The server boots the installed disk. The same worker signs in with the temporary owner password, checks the installed filesystem and verifies administrator access.
3. The owner starts a temporary test service. A networkd rule under `/run` offers one DHCP lease, one DNS server and no router. The server answers only for its per-run test name. Its HTTPS private key stays in that VM.
4. The second VM starts from the standard live DVD with no disk. The live account has limited installer access. The client must get its IPv4 configuration automatically, resolve the test name through the system resolver and reject the temporary certificate under ordinary trust settings. One further curl request uses the test certificate explicitly. Both peers verify the exchange. The system trust store stays unchanged.
5. Check for normal shutdown of both guests, VHDX validation, guest and switch removal, and an unchanged ISO. Both network adapters must stay on the same new private switch. The job never connects the switch to the Windows host or to a physical adapter.

A pass covers this isolated Ethernet test on the hosted runner. Record physical Wi-Fi, Internet access and tests on a Windows PC separately.

The server and client receive separate test programs. Each ordinary guest account verifies the complete source and its session challenge before launch. The command reads the same verified bytes from a read-only shell variable. Only the installed server uses sudo to start the service. The temporary private key stays in that guest.

If the service check stops, `Last service step` identifies the host operation that failed. A cleanup error takes precedence. A missing or unrecognized step produces `No service step received`. The host prints only fixed messages. Run `pwsh -NoProfile -File tests/windows/hyperv-service-test.ps1` for isolated drive checks without a VM.

## Check Ethernet between two private Hyper-V guests

Choose **core-link** in **Windows build check** on `main`. The hosted Windows runner builds and inspects one standard x86-64 Core DVD. After the Linux build environment has been removed, it creates a **new private Hyper-V switch** for this test. It uses no physical uplink or management adapter.

- Start two new Generation 2 VMs with the same read-only DVD. Each gets two CPUs, 2.5 GiB RAM, one synthetic adapter and no hard disk. Secure Boot is off only inside these unsigned test guests.
- Read both serial consoles concurrently during startup. Wait for both guests before exchanging any test traffic.
- Copy the fixed link test into each guest once. Check each block, then unpack it and verify its SHA-256 digest before the first launch. The address check, listener and client use the same read-only shell variable.
- Check UEFI, the live optical source, package state, the `hv_netvsc` driver, carrier, distinct IPv6 link-local addresses and the absence of a default route in each guest.
- In each direction, send 32 KiB of temporary test data over TCP and compare the entire reply. Require normal shutdown and remove both guests and the temporary switch. Verify the unchanged ISO before deleting the local copy.

A kernel clocksource diagnostic can arrive between a typed byte and its echo. On the two private link consoles, the reader accepts up to 16 complete timestamped notices per guest about a delayed timer read or a skipped clock check. Each line must fit in 160 bytes and match a known timer and message format. The reader still requires the original byte. An unstable clock warning, unexpected echo or invalid record stops the input. Fixed failure labels identify the type of interruption without printing terminal data.

Only the two diskless link guests turn on terminal echo after the silent login check. `TYPING` disables interactive line editing and selects canonical input. The worker writes one printable byte to the unbuffered pipe, flushes it and waits for its exact echo before sending another. Only startup and the final newline retain fixed inter-byte delays. Fixed labels distinguish unexpected brackets, terminal escapes, other control characters and bytes outside ASCII without recording their values. If an echo differs, the worker stops before submitting that line. A missing byte can also end the test at the worker timeout. Each command still needs its own reply and prompt. Console text stays private. The link trial uses synthetic data and collects no account credentials.

The two guests check their Core sessions separately before receiving the transfer program. `KIND` checks the blank target policy. `INSTALLER` and `REPORT` check the two CLI tools. `CORE` checks that the graphical installer is absent. `AUDIT` requires a successful, empty Debian package audit. `LIVE` checks the live storage status. A `-reply` or `-prompt` suffix shows which response the worker was waiting for.

On failure, look for `Last private link steps` to see where each console stopped. A `-reply` or `-prompt` suffix means the runner was waiting for that response. The `listen-data` and `dial-data` stages wait for transfer completion. After both exchanges, `Last private link step` identifies the last confirmed shutdown or cleanup step. These labels omit addresses, temporary identities and console text. No label substitutes for either exchange, normal shutdown, removal or ISO verification.

After removing both VMs, the runner waits until neither VM is registered and no network adapter uses the switch. It checks the original switch ID, generated name and private type again before requesting removal. The test fails if it still finds the switch by ID or name. Each wait allows 20 checks half a second apart. The runner never detaches an unexpected adapter.

Run `pwsh -NoProfile -File tests/windows/hyperv-switch-test.ps1` to simulate delays, identity changes and removal errors without Hyper-V.

The test keeps addresses and console logs out of the report. A pass covers the link between the two guests. The [host checks](#test-each-installation) still need DHCP, DNS, HTTPS and Debian updates.

## Test installed Desktop sign-in on Hyper-V

In **Windows build check** select **desktop-session** on `main`. This adds a virtual keyboard test to the [two graphical installations](#test-the-graphical-installer-on-hyper-v) on the same disposable Windows runner. Use **desktop-install** to exercise the installer and serial sign-in without generating keyboard events.

- On the installed system, open Common Apps in the terminal and choose the Firefox ESR shortcut. Cancel first. Check that the shortcut is still absent, approve it on the next attempt and compare it to the bundled launcher.
- Check the guest, virtual disk, active console and login prompt before typing. The test uses only the new VM's virtual keyboard. It sends the fixed owner name and the temporary test password after their respective prompts. The worker keeps the temporary value out of command arguments, files on the host and the report.
- Start LXQt as the owner. Confirm that Common Apps appears once, stays closed at the next login and can be reopened after recovery. Check the shortcut in the owner's home directory on all three starts.
- Open a local page in a temporary Firefox profile on the first and restored desktops. Check the foreground window's process and the unique title set by the local page. The test guests have no network adapter.

The [first sign-in trial](https://github.com/blastoinc/os/actions/runs/52957660385/job/163962521690) finished installation and stopped at `installed LXQT-reply`. This tells us which reply was missing. It does not tell us whether the serial input arrived intact or the desktop started.

After submitting the password on the virtual keyboard, the test now leaves the serial port idle for 15 seconds. It spaces the LXQt check by 100 ms per byte and the welcome and Firefox commands by 30 ms per byte. A prompt or stale reply out of order stops the check. The suffix `-order` identifies that case without printing any guest text. The existing 13-minute limit includes these delays.

The [next run](https://github.com/blastoinc/os/actions/runs/52969564449/job/164001927228) verified the installed session and the Firefox shortcut. It stopped at `unchanged PROMPT-reply` on the following boot. The two checks shared a label, so the log cannot tell which prompt was missing.

The test now uses `TTYNAME` for the login prompt and `TTYPASS` for the password prompt. It checks the active console and the text of each prompt on tty1 before sending the corresponding keys. Both serial commands use 100 ms per byte within the same boot limit. A reply for the wrong step, a stale nonce or an early prompt stops the test. The suffix `-pending` means the test could not confirm an empty receive buffer and pipe before the check or after its shell prompt. It checks the Windows pipe without consuming data or waiting for a new byte. The log omits that data and all keyboard input.

The [product menu run](https://github.com/blastoinc/os/actions/runs/53115314841/job/164478145607) installed Desktop. Its final label was `installed ABSENT-prompt`. That label covered the prompt after checking for an existing shortcut and the first Common Apps menu. It does not identify which operation stopped.

The worker now reports the cancellation and approval steps separately. For example, `decline-activity` waits for the first activity list and `apply-confirm` waits for the second confirmation question. It spaces the menu input and shortcut checks by 100 ms per byte, as in the Core package test. A conflicting reply or early shell prompt stops the test. Only fixed step names enter the log.

Each guest must complete the two sign-ins, the offline restore and the restored sign-in. The job discards the disks and local ISO. It does not test an online package download, audio, physical input or VM integration on a Windows PC. Record those in the [host trials](#test-each-installation).

### Desktop results on hosted Windows

The [January 1 Desktop run](https://github.com/blastoinc/os/actions/runs/53139597036/job/164554106485) built [amd64 Desktop from 08a09d308](https://github.com/blastoinc/os/commit/08a09d308b8fbb71998597ec675032c05c94bf48) in WSL 2. It passed both offline boots and both graphical installations on Hyper-V. All six LXQt sessions retained the Firefox ESR shortcut. Firefox opened the local test page on the first and restored desktops. Both VMs passed the disk check after recovery and were removed.

The [host measurements](https://github.com/blastoinc/os/blob/08a09d308b8fbb71998597ec675032c05c94bf48/tests/windows/hyperv-install.ps1#L55-L84) include preparation, checks and shutdown for each phase. The ISO build and initial offline boots are outside these times. The two VMs took 23.7 and 23.6 minutes respectively. These are elapsed times. They do not measure operator time.

| Phase | First VM (s) | Second VM (s) |
| --- | ---: | ---: |
| Install | 150.9 | 143.7 |
| First sign-in | 444.9 | 443.7 |
| Second sign-in | 296.2 | 296.7 |
| Restore | 129.8 | 132.9 |
| Sign in after restore | 398.7 | 398.4 |

The private image was 795,277,312 bytes with SHA-256 `ff19d73753bf4a05e847b15339ef1ce4c06b431af2dc2efa4593200f1b8bf94a`. This result applies to GitHub’s hosted Windows runner. The [physical host checks](#estimate-the-work) remain open.

## Test the graphical installer on Hyper-V

Select **desktop-install** in **Windows build check** on `main` to run two offline installations from a fresh standard Desktop ISO. The same runner builds and inspects the ISO inside WSL, checks a local Windows copy and removes the temporary Linux environment. It then creates one new Generation 2 guest at a time with 4 GiB RAM, two virtual CPUs and a new 24 GiB dynamic VHDX. It leaves networking disconnected. Secure Boot is off for these unsigned test guests. The normal Windows setup kits are never part of this test.

Before each Desktop setup probe, wait for the banner and login prompt. Let the shell settle for five seconds. Disable echo, select a plain terminal and ask for the session challenge in three short commands. Require a distinct reply and another prompt after each one. If the job stops at a mute, term or silent step, it has not yet checked the disk on this boot. The installer controller logs the step name without the terminal text.

For the four commands that turn on echo, the Desktop test waits 100 ms after each byte. The same delay applies to both restore commands and both answers while echo is off, including Enter to cancel. This gives the guest more time to read the virtual serial port. A successful write only confirms that the pipe took the byte. The controller still checks every response and stops on a mismatch without retrying.

Desktop recovery cancels the first restore offer and confirms the second. Before listing checkpoints, `ARMCANCEL` requests echo and `CANCELKEYS` verifies the mode and the current challenge. The worker checks the echo of each printable byte in `blasto-install --checkpoints`. It expects one `/dev/sda` header, the original checkpoint with a kernel version and a shell prompt. The Desktop test runs the unmodified listing command in an unprivileged child. It captures up to 4,096 bytes in memory and sends a marker containing the current session token only after a successful, newline-terminated reply. Linux can report a loop capacity change, a two-partition scan or Btrfs discovery on the same serial console. The reader accepts at most 32 complete loop and Btrfs notices before the output marker. A disk notice after the marker stops the test. The filesystem label is `BLASTO_SYSTEM`. The partition name uses a hyphen. Clock messages share a separate limit of 16 across key echo and the listing.

The [Desktop run for #286](https://github.com/blastoinc/os/actions/runs/53060365593/job/164303631483) installed the system and signed in twice. Recovery stopped on a bracketed line before the marker. The log withholds guest text, so the specific cause is unknown.

An ARM64 QEMU recovery exposed a reproducible case. The [installer](../installer/rollback.py) opens the offline filesystem with `ro,rescue=nologreplay`. Linux 6.12 prevents transactions by setting `fs_error` to `-EROFS` for this mount. Btrfs can then print `state E` on informational lines even when the read succeeds. This flag can also signal a real error.

The test recognizes that flag only as part of a complete read-only scan. The loop partition, first mount, CRC32C notice, disabled log replay, optional asynchronous discard, free space tree and final unmount must agree. The filesystem ID must match the installer’s listing. A different state, a diagnostic outside the allowed messages or an incomplete group stops the test before any restore command. This check cannot establish disk health. The installer still validates the checkpoint independently. Only the Enter echo can be empty. Rows use LF with up to two preceding carriage returns and at most 256 bytes before LF. An unexpected record, early prompt or malformed row stops recovery before either restore command. Fixed labels identify the failed stage without printing the listing. The worker keeps echo on through the public checks, waits for udev at `WAITDISK` and verifies the retained checkpoint ID at `HOLDKEY`. `CANCELQUIET` turns off echo and checks the terminal settings before starting the restore command. The second offer requires fresh `ARMCONFIRM`, `CONFIRMKEYS`, `WAITAGAIN`, `VERIFYKEY` and `CONFIRMQUIET` replies. A missed echo, a stale reply or a failed handoff stops the test before the affected restore command. The worker keeps both restore commands and responses outside the echo check. For this new single-checkpoint disk, both listings must show the same device, filesystem UUID, verified checkpoint and kernel release. The instructions and challenge must match before the worker answers.

The last `restore-cancel` or `restore-confirm` step identifies the attempt. The suffix `-disk`, `-key`, `-instructions` or `-challenge` indicates the reply being checked. A label records progress only. An error stops the trial without retrying the restore. A successful recovery still requires the retained root, completed sync, shutdown and a separate boot of the restored system.

Check the new Desktop disk before opening the first window and again after cancellation. `BLANK` and `NOCHANGE` check the partition list. Desktop checks the terminal settings before opening each window. If data is still buffered after a public prompt, the controller stops before the next key. A label such as `KEYS-pending` identifies the preceding prompt. It does not identify the data or the cause. The controller uses `setup-pending` if the prompt is unknown.

A short command at `ARMGUI` enables echo. The worker checks each printable key of the `KEYS` command and verifies the terminal mode and current challenge. It checks every public keystroke during the report, disk checks and test program transfer. `PRIVATE` turns echo off and verifies the terminal flags before any password or installer response. The second window uses `ARMRETRY`, `REKEYS` and `REPRIVATE` so a reply from the first window cannot authorize it. A `setup-` failure label describes a transport problem without printing guest data. A `-reply-order` or `-prompt-order` suffix means a reply or prompt arrived out of order. Stop there even if a matching response follows. `BEFOREIO` and `AFTERIO` read the 17 Linux block counters. A `-checksum` suffix means the serial reading failed its integrity check. A `-format` suffix means the fields were invalid. Any write or discard activity stops the run at `-writes` or `-discards`. Only the fixed stage label reaches the log. A stopped run leaves installation unverified.

Before sending the temporary password, the worker compares the complete GTK test program with the expected SHA-256. It sends the compressed program once in labeled blocks, checks each reply and verifies the decoded text. The guest keeps the text in a read-only Bash variable. After cancellation the worker checks the full text again before opening the second window. The password and confirmation travel separately. A failed transfer stops the test. It cannot authorize installation.

1. Verify the read-only DVD, storage model, empty SCSI disk, display, LXQt session and VM Check report.
2. Open the graphical installer. Check that every optional product starts unselected. Skip products, choose a local password and cancel at the final confirmation. Require zero disk writes and discards.
3. Repeat the preview and the graphical setup. Confirm the same disk and record the initial Btrfs checkpoint inside the serial worker.
4. Sign in at the serial console twice with the DVD detached. Check the installed applications, administrator access and persistence across the two starts.
5. Recover from the Desktop DVD. Cancel the first restore and confirm the second one. Start from the disk again. Check that the later system change disappeared and the home file survived.

Look for all five shutdowns, VHDX validation, removal of the VM and unchanged ISO on both passes. The test drives GTK through its controls. It uses the terminal for owner sign-in and recovery. Run **desktop-input** separately for virtual input. Test graphical owner login, integration with a physical PC and rollback after an application change on the host sheet.

## Check the Desktop DVD on Hyper-V

Choose **desktop-live** in **Windows build check** on `main`. The runner builds the standard x86-64 Desktop ISO in WSL, boots it twice in QEMU and checks its contents. It compares a local Windows copy to the SHA-256 from the build. After removing the temporary Linux environment, it starts a new Generation 2 guest with 4 GiB of RAM, two virtual CPUs, one read-only DVD, no disk and no network adapter. Only this test VM has Secure Boot turned off. The workflow uploads no files.

Look for the Desktop result. The guest must report Hyper-V, UEFI, the live optical source, a clean package state, an active X display, LXQt, Openbox and the Hyper-V graphics driver. The test opens **Blasto VM Check**, verifies the missing-disk warning, refreshes the report, compares both readings to fresh terminal output and closes the window. The guest must shut down normally. Check the VM removal, unchanged ISO and cleanup messages too.

Choose **desktop-input** to repeat these checks and test the virtual mouse and keyboard. Only this choice sends input. It opens a test entry inside the guest. Hyper-V moves the synthetic mouse, clicks the entry, types the fixed test word and presses Return. The guest has to confirm the click and each character in order. The Windows helper uses the ID of this VM to select its [mouse](https://learn.microsoft.com/en-us/windows/win32/hyperv_v2/msvm-syntheticmouse) and [keyboard](https://learn.microsoft.com/en-us/windows/win32/hyperv_v2/msvm-keyboard). It does not use the host clipboard or send keys to a host window.

The [first input run](https://github.com/blastoinc/os/actions/runs/52686103566/job/163051487854) checked the Windows copy of the Desktop DVD and removed the temporary VM. It returned an incomplete result. The log did not establish which guest operation failed.

The [second input run](https://github.com/blastoinc/os/actions/runs/52696962651/job/163086971888) reached the first shell prompt. Its last recorded step was `SILENT`, which covered both sending a command and waiting for its reply and prompt. It stopped before testing graphics or input. The log cannot tell which part stalled.

For **desktop-input**, the worker waits five seconds after the first prompt. It sends one short line at a time to disable echo, set the terminal type and check the session challenge. Each line requires its own acknowledgement and a fresh prompt. On failure, `mute`, `term` and `silent` identify those three exchanges. A `send` step means the write started, a `read` step means the worker is waiting for the reply and a `prompt` step means it received the reply. `SILENT` starts the challenge write. The runner keeps the console text and challenge out of the report.

The [third input run](https://github.com/blastoinc/os/actions/runs/52710098449/job/163129932077) reached `WINDOW` after the login settings, LXQt and the command-line report passed. It timed out before the mouse test. The last marker covered the entire VM Check command and both replies, so the exact cause is unknown.

For the input run, the worker now sends the same VM Check program in four parts (`VMA` through `VMD`). It verifies the decoded program against the local SHA-256 digest (`VMSOURCE`) before launching it (`WINDOW`). A `-read` marker means the command was written and a `-prompt` marker means its reply arrived. The worker must see the next prompt before continuing. `vm-read` and `vm-prompt` cover the window test itself. The separate **desktop-live** run still sends its original command.

The [next run](https://github.com/blastoinc/os/actions/runs/52730397372/job/163198192907) confirmed all four assignments. It stopped at `VMSOURCE-read` without confirming the digest. That result does not isolate a cause. An assignment can succeed even if its contents changed on the way to the guest.

Before each assignment the input worker now reads back up to 128 Base64 characters at a time. A `-copy` marker identifies the current block. Only a well-formed reply for the current session, block, slot and attempt followed by the shell prompt can confirm a write. If the characters differ, `slot-retry` means the worker will replace the same slot from the local copy, at most twice. Missing or malformed replies stop the test. No append, digest check, window command or input event is retried. Both complete programs still need the independent digest check. Failure hints exclude the session token, source, serial replies and window contents.

The [December 30 input run](https://github.com/blastoinc/os/actions/runs/52744230154/job/163244825846) built Desktop and booted it twice in WSL. The last Hyper-V stage reported was `VMB-copy`. This identifies the second VM Check block. It does not tell us why the transfer stopped. The VM was removed without confirming pointer or keyboard input.

In **desktop-input**, allow an extra 20 ms for each byte of a slot assignment and its readback request. This adds to the standard 10 ms per byte. The normal commands, number of retries and 540-second worker limit stay the same. On a transfer error the worker reports a fixed stage for writing, reading a reply, checking its tag or contents, waiting for the prompt or exhausting both replacements. If the supervisor stops a blocked worker, the last marker can still name only the current block. No session text is published.

The input worker now sends the reviewed GTK test in small pieces. It checks each reply and compares the SHA-256 of the complete program before opening the entry. No input goes to a window until it reports a valid target. On failure, look for `Last virtual input step`. This identifies the latest attempted step, which may still be waiting for a reply. Only the final guest and cleanup messages can confirm a pass.

The test runs without a VM connection window. Check that window, a physical keyboard and pointer, and Desktop installation separately on a Windows PC. Record those results in the host sheet.

## Install and recover Core on Hyper-V

Choose **core-install** in **Windows build check** on `main`. This optional trial needs one disposable Windows Server runner. It makes the same [local Core image](#boot-a-new-core-iso-on-its-windows-build-host), then runs the five starts below on **two new VMs**. Its ISO, VM directories and virtual drives stay on that runner.

**This trial writes only to new, disposable 4 GiB virtual disks. The development image is unsigned.** Secure Boot is off in each test VM. There is no guest network, physical disk, existing Windows installation or Windows installer.

| Start | Required result |
| --- | --- |
| Install | Recognize the Hyper-V DVD and a blank Microsoft SCSI disk. Cancel, check the unchanged disk, preview again and install Core. |
| First sign-in | Boot from disk with the DVD detached. Sign in as the new owner, verify administrative access and create files in the home directory and under `/var/tmp`. |
| Second sign-in | Check both files and the installed storage again. |
| Recover | Start from the DVD, find the installation checkpoint and restore it. |
| Restored | Boot from disk again and check that the home file survived while the change under `/var/tmp` was rolled back. |

The [serial test](../tests/hyperv_install.py) keeps a different temporary owner password in memory for each VM. It prints no credentials in the build log. Each start requires a normal shutdown. Check the VHDX after recovery, remove the VM, verify the ISO and remove the guest files before starting again. Delete the ISO after the second guest. Keep the separate Windows PC and dual-boot checks open.

### If the installation test stops

The [first Windows Server 2025 attempt](https://github.com/blastoinc/os/actions/runs/52611482782/job/162802577969) built Core and verified its Windows copy. The log reported that the first temporary VM was removed. It contained no completed installation phase. The available messages could not distinguish a slow install from a missed console response.

The [second attempt](https://github.com/blastoinc/os/actions/runs/52630102648/job/162865980001) reached the login banner. The last step was `install SILENT`. No completed installation was reported before the worker timed out. The banner comes from [a login script](../vm/provision) that runs before Bash finishes starting. The log alone cannot tell us why the reply was missing.

The [third attempt](https://github.com/blastoinc/os/actions/runs/52639762941/job/162898365435) passed the first shell prompt, platform, disk and controller checks. The last step was `install OPTICAL`. The worker did not report a completed installation. That label alone cannot distinguish lost input, a missing response or a stalled check.

The worker now waits for the `blasto` shell prompt before the first command and between commands. It sends one byte at a time with at least 10 milliseconds between writes. It never repeats a command automatically. The initial `prompt` step identifies Bash startup. During `SILENT` the worker disables terminal echo, then waits at `quiet-reply` for a response matching this boot and at `SILENT-prompt` for Bash to return.

The installer trial checks the read-only DVD device (`DVD`), the mounted live ISO (`SOURCE`) and the overlay root and Hyper-V storage driver (`OPTICAL`) separately. A bare check name such as `DVD` identifies the send operation. At `DVD-reply` the worker is waiting for a matching response. At `DVD-prompt` it has seen the response and is waiting for the shell. All three checks must pass before the live system check.

The [fourth attempt](https://github.com/blastoinc/os/actions/runs/52649942011/job/162932494591) confirmed the first installation and shutdown in 99.6 seconds. The installed guest signed in and shut down twice, in 70.0 and 70.3 seconds. During recovery the worker saw the restore completion message and a Bash prompt, then stopped at `recover SYNC-reply`. The log cannot tell us whether the final flush ran. The restored boot and the second VM remain unverified in that run.

The confirmed restore now starts `sync` in the same shell command after the installer exits successfully. Cancelling the first prompt still leaves the disk unchanged. The worker checks the restore messages, a separate `HV_SYNC` reply for this boot and the return of the live account prompt. It sends no more commands after the confirmation. A missing or incorrect reply fails the trial. Never retry a restore automatically.

In the [next Windows Server run](https://github.com/blastoinc/os/actions/runs/52660550254/job/162967553123), the installer printed its checkpoint and shutdown instructions. The live shell returned, but the test timed out at `install SYNC-reply`. This run did not verify the first shutdown or reach recovery.

After the initial cancellation and checks for an unchanged disk, the second install command now also queues `sync` on success. The test still compares the target, confirms it and enters the password twice. From there it only reads. It requires the checkpoint, the shutdown instructions, a matching flush response and a fresh shell prompt before the host can turn the VM off. A missing response fails the trial. Never repeat the installation automatically.

On a failed install, look for **Last installation step**. The first word after it identifies the boot. The second identifies the last check or event. The worker reports a check before writing to the serial port or looking for a response, even when the previous read already returned the response. For example, `install checkpoint` means the worker was waiting for installation to finish. It gives no assurance that a checkpoint was created.

If no label arrived, verify the worker and its connection before repeating the test on fresh disks. Keep raw console output, the temporary password and disk details private. A label cannot replace a confirmation. Each guest must still complete all five boots and pass the disk and cleanup checks.

## Boot Core on a hosted Hyper-V guest

Run **Hyper-V test transfer** on `main` with **core-live** to test a fresh Linux Core ISO. The default **sample** never builds an image or starts a VM. The live trial uses the same two hosted jobs and private transfer as the sample. Allow up to 105 minutes per job. Rerun both jobs together if either fails.

1. Linux builds the standard x86-64 Core image from the selected commit, without product or dual boot options. It runs two QEMU live boots, checks the file against its digest, inspects the optical layout and installer, then encrypts it for the current Windows job.
2. Windows checks the run, recipient, byte count, SHA-256 and volume ID. It removes the temporary key before starting a new Generation 2 guest on Windows Server 2022. Only this disposable guest has Secure Boot disabled for the unsigned test DVD. It has no hard drive or network adapter.
3. Check for successful serial responses from Blasto Core, UEFI and the Hyper-V storage driver, followed by a normal guest shutdown, removal of the VM and verification of the unchanged image. The last step removes the ISO even on a test failure.

GitHub stores a public certificate and the encrypted Core image with public checksums as one-day Actions artifacts. This uses the trust assumptions of the sample. Never put a private Windows installation kit into this workflow. A pass checks one live guest. It does not qualify an installed system, the Desktop edition, or a Windows 11 workstation. Keep the separate host trials below.

## Before the first boot

- Use [private VM media](../DOWNLOADS.md#make-a-private-vm-test-folder) for an unsigned test. Check the ZIP and ISO against the original builder’s SHA-256 values. Keep the original ISO for offline recovery.
- Use a **new disposable VM** with UEFI, two virtual CPUs, 4 GiB RAM and a blank 24 GiB virtual disk with 512-byte logical sectors. Start offline with shared folders and physical disk passthrough off. For ARM64 try NVMe first. The current ARM64 kernel lacks VMware PVSCSI.
- In a VMware guest with NVMe, compare VM Check and `blasto-install --preview` from the same live boot. Record the outcome of each and whether the kernel attached the NVMe driver. If the model is unconfirmed or either check refuses the disk, stop. Keep serial numbers, machine names and raw device reports out of the record.
- Keep host security settings intact. If the VM requires signed media, record a blocker for this unsigned test. Do not change host firmware, alter disk identifiers or attach a real drive.
- Install from the ISO. Leave optional vendor integration tools out of the first run. Try them separately and record the version and any changes.

A [native ZIP transfer check](../DOWNLOADS.md#test-mac-and-windows-zip-handling) uses small samples only. Keep the table above for installations using the full, independently verified preview.

## Test each installation

1. **Live session.** Verify the expected CPU and UEFI boot. Run `blasto-guest` and `blasto-install --preview`. Compare the guest’s controller, model, disk size and layout with the VM settings. [Stop on an unrecognized target or any mismatch](../INSTALL.md#inspect-a-vm-before-setup).
2. **Cancel.** Start the terminal installer on Core or the graphical installer on Desktop. Cancel before confirmation. Repeat the read-only preview and confirm the same blank disk is still offered.
3. **Install offline.** [Install](../INSTALL.md#use-graphical-or-terminal-setup) only on the new VM disk, using a local owner. Skip all optional products. Shut down, eject the ISO and start from the virtual disk. Sign in, reboot and sign in again.
4. **Use the system.** Check keyboard input, console output, time and shutdown. On Desktop check pointer, screen resizing, sound and Firefox with a local page. Try [Common Apps](../INSTALL.md#choose-common-apps) once, add an offline Firefox shortcut and reopen the guide from the menu. Record behavior before and after guest tools separately.
5. **Test networking.** Connect only to a trusted test network. Check DHCP, DNS and HTTPS. Refresh Debian’s signed indexes and [review the proposed upgrade](../UPDATES.md#updating-a-running-system). Record the actual package versions if applying an update. Verify reboot and `dpkg --audit`. A successful simulation alone does not verify an upgrade.
6. **Test rollback.** In Common Apps, confirm htop on Core or Calculator on Desktop was absent. Install that app, verify it runs and note its pre-install checkpoint privately. Create a new, nonsensitive text file in home **after** installation. Disconnect the network and shut down.
7. **Restore offline.** Boot the same verified ISO used for the standard installation. On Desktop, open a terminal in the live session. Follow [Restore a checkpoint](../INSTALL.md#restore-a-checkpoint) and use only the verified checkpoint immediately before the app installation. Stop on any ambiguity. Eject the ISO and restart. The package should be absent and the new text file should still open. Shortcuts in home can survive their applications.
8. **Repeat steps 1–7 on B.** Use a fresh VM with its own new disk. A clone of an installed VM skips the part of setup being tested. Use the [release checklist](../PLAN.md#5-release-and-recovery-checks) for signing, Secure Boot and separate failure drills.

## Optional checks inside the installed VM

For a standard VM with one new writable disk and the default unencrypted home, copy [preview_installed.py](../tests/preview_installed.py) from the tested revision into the guest. You can bring it on a separate read-only data disc. Run it from the local owner's terminal, without sudo. For example, on Apple silicon using Parallels Desktop and the ARM64 Desktop image, run this after step 3.

```sh
python3 -IB preview_installed.py arm64 desktop parallels fresh
```

Use the CPU and edition you installed. Choose `parallels` for Parallels Desktop, `vmware` for VMware Fusion or Workstation and `microsoft` for Hyper-V. QEMU trials use the VM family reported by the guest, `qemu` or `kvm`. The family alone cannot confirm acceleration.

| When to run | Last argument | Expected guest state |
| --- | --- | --- |
| After installation, before adding an app | `fresh` | htop on Core or Calculator on Desktop is absent |
| After step 6 | `app` | The package for this CPU is installed and its command is executable |
| After step 7, back on the installed system | `restored` | The package and command are absent again |

Copy the four lines into the private trial record and compare them with the host settings. A failed check prints a short reason and exits without a report. This check reads the guest's system information, package database and mounts. It ignores read-only devices when counting installation disks. It installs nothing and sends nothing over the network.

The two absent states look identical to this tool. Keep the original sequence of observations, check your home file yourself and complete the boot, app, input and networking steps above. Only the full trial on each required host counts toward compatibility.

## Private record for one cell

| Field | Observation |
| --- | --- |
| Test date, build commit, edition, CPU, run A or B | |
| ZIP, installation ISO and recovery ISO SHA-256 | |
| Host model family, host OS and version | |
| VM product, exact version and guest tools | |
| UEFI, VM Secure Boot state, virtual CPU count and RAM | |
| Disk controller, logical sector size, capacity and storage driver | |
| Network adapter, graphics and display resolution | |
| Live session, read-only preview and cancellation | |
| Offline installation, first sign-in, second sign-in and shutdown | |
| Keyboard, pointer, resize, audio and browser where applicable | |
| DHCP, DNS, HTTPS, signed indexes and update result | |
| Selected app, checkpoint, offline restore and home file | |
| Result, first failing step, repeatability and next test | |
| Hands-on minutes, unattended minutes and extra costs | |

Keep raw logs, prompts, disk IDs, network addresses, invitation codes, credentials and account details out of public reports. A public summary can include versions, settings, artifact hashes and sanitized results. Never upload private builds or Windows installer kits. [Dual boot inside a disposable Windows guest](../WINDOWS.md#prepare-the-disposable-windows-guest) is a separate test.
