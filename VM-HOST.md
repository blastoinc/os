# Run a virtual machine inside Blasto OS

To **install Blasto OS in Parallels, VMware or Hyper-V**, follow the [guest download guide](DOWNLOADS.md) and [installer steps](INSTALL.md). Your Mac or Windows PC supplies the hypervisor.

To **run another OS inside Blasto OS**, start with the read-only checks below. Core and Desktop leave QEMU and the management services out of standard builds. Hosting is optional. A virtual machine running inside another virtual machine may need the outer host to enable nested virtualization.

## Check the running system

Use an ordinary account. Choose the CPU of the guest you want to create.

```sh
blasto-vm-host
blasto-vm-host amd64
blasto-vm-host arm64
```

The default is the running kernel's CPU family. The [collector](scripts/blasto-vm-host) checks Debian program locations, the type and access permissions of `/dev/kvm`, its identity in sysfs and the detected host environment. It reports local `virsh` and `virt-manager` clients independently. It does not connect to a daemon, fetch software, change permissions or start a VM.

| Advice | How to interpret it |
| --- | --- |
| `[emulator]` | Install the system emulator for the guest CPU if you need local VMs. |
| `[candidate]` | Device permissions look suitable for KVM. Confirm acceleration with a test boot and check the running VM. |
| `[cross]` | For an ARM64 guest on an x86-64 host or the reverse, use QEMU's TCG software emulation. Expect longer boot and build times. |
| `[restricted]` | Ask the administrator about authorized local access. Keep system permissions intact. |
| `[nested]` | The outer VM does not expose a KVM device here. Check its CPU and hypervisor support. Running the guest directly on the outer host may be simpler. |
| `[device]` | Check firmware virtualization settings and KVM kernel modules on the physical Linux host. |
| `[unknown]` | Review the CPU, device, sysfs and virtualization information. Keep acceleration unverified. |

## Optional Debian packages

Use a networked installation with administrator access and [signed Debian sources](UPDATES.md). Review available disk space, the package list and the checkpoint before applying changes. Pick the row for the **guest** CPU.

| Guest | System emulator and UEFI firmware | QEMU command |
| --- | --- | --- |
| amd64 | `qemu-system-x86 ovmf` | `qemu-system-x86_64` |
| arm64 | `qemu-system-arm qemu-efi-aarch64` | `qemu-system-aarch64` |

For example, to prepare for an ARM64 guest without a management daemon, run the following commands and review the simulation before installing.

```sh
sudo apt update
sudo apt -s install --no-install-recommends qemu-system-arm qemu-efi-aarch64
sudo apt install --no-install-recommends qemu-system-arm qemu-efi-aarch64
blasto-vm-host arm64
qemu-system-aarch64 -accel help
```

An accelerator in the help output means the emulator supports that option. Whether the current machine can use it is a separate check. A same-CPU test with `-accel kvm` must boot successfully before recording KVM support. An explicit `-accel tcg` boot tests software emulation.

## Verify a native KVM boot

Use a Linux test host with a working QEMU installation and existing, authorized KVM access. This optional [live ISO test](BUILD.md#live-iso) requires a Core or Desktop ISO built for the host CPU. Use the standard optical test first. On an x86-64 host with the Core ISO in `out/amd64/`, run the following as an ordinary account.

```sh
(cd out/amd64 && sha256sum -c blasto-core-amd64.iso.sha256)
python3 tests/boot.py amd64 --profile core --live-kvm
```

On an ARM64 host, use `arm64` throughout. For Desktop, replace `core` with `desktop` and use `out/desktop-amd64/` or `out/desktop-arm64/`. Copy the matching ISO and checksum there first if they were built on a different machine. Verify your source of the files independently.

The [host check](tests/live_kvm.py) requires the matching CPU, an unprivileged process, a KVM character device matching sysfs, and read/write access. It does not change device permissions. The [launcher](scripts/vm) requests only KVM with two virtual CPUs and the host CPU model. The ISO is read-only. There is no network adapter or writable guest system disk. Both starts use fresh firmware variables.

Each boot must pass the [guest checks](tests/guest-check) and report active KVM through QEMU's monitor before shutdown. Look for two `live boot verified active KVM via QMP` lines and a successful exit. A missing device, a permissions error or an inactive accelerator fails the test. Keep using `--live` for software emulation when acceleration is unavailable.

If a live KVM boot times out, the [boot test](tests/boot.py) identifies the first or second start. It reports the last recognized serial marker or a wait for the QEMU monitor or VM exit. A firmware marker after a later startup stage can indicate a restart. The message is a clue. The boot still fails. Keep the local serial log private.

### Install and recover Core with KVM

After both live boots, test the **Core** ISO on a new 4 GiB virtual disk. Allow at least 4 GiB of temporary disk space and enough RAM for a 2,560 MiB guest. Use the same unprivileged Linux account as above. Replace `amd64` with `arm64` on an ARM64 host.

```sh
python3 -IS tests/install_kvm.py amd64
```

This [offline test](tests/install_kvm.py) uses one private temporary directory. For Core, pass only the guest architecture. Every stage requests two native virtual CPUs, UEFI, KVM and no network adapter. It checks the guest architecture, firmware, tagged virtual disk and loopback-only network. Before shutdown it asks QEMU whether KVM is present and enabled. A failed stage stops the trial.

| Stage | Required observation |
| --- | --- |
| `install` | The terminal installer cancels once, then installs from the read-only ISO with a local owner and creates a Btrfs checkpoint. |
| `installed` | The ISO is ejected. The owner signs in from disk, checks the filesystem layout and writes one test file in home and another under `/var/tmp`. |
| `unchanged` | Both files survive a second disk boot and owner sign-in. |
| `recover` | The same read-only ISO restores the original system checkpoint and retains the previous root. |
| `restored` | The owner can sign in from disk. The home file survives and the file on the restored root is gone. |

The [amd64 test results](RESULTS.md#installing-core-and-restoring-a-checkpoint-with-kvm) include the measured stage times and hosted log. Require five stage confirmations with `verified active KVM via QMP` followed by `Core offline KVM installation and recovery passed`. The test checks the QCOW2 disk and compares the ISO checksum again before discarding its temporary disk and logs. A checksum verifies the local copy. Obtain the original media from a trusted source.

### Record a native ARM64 Core trial

Confirm the physical CPU with the machine owner or the host inventory. If Linux runs in a VM, record whether its hypervisor uses ARM hardware virtualization or software emulation. On a systemd host, `systemd-detect-virt --vm` can help identify the parent. In our [ARM64 simulation](RESULTS.md#arm64-core-recovery-under-software-emulation), Linux reported `aarch64` and exposed a working `/dev/kvm` device on an x86-64 computer. Those two observations alone cannot prove native ARM64 acceleration.

Use a clean checkout on an ARM64 Linux host with the [Core prerequisites](#install-and-recover-core-with-kvm), `qemu-system-aarch64`, `qemu-img` and AAVMF firmware. Place a trusted Core ARM64 ISO and its matching checksum in `out/arm64`. For the private 0.6.4-1 preview, compare the [published digests](docs/PREVIEW-064.md#check-the-files) first. Run the whole block from the repository root as an ordinary user.

```sh
(
  set -e
  python3 -IS tests/live_kvm.py arm64
  git rev-parse HEAD
  uname -rm
  qemu-system-aarch64 --version
  (cd out/arm64 && sha256sum --strict -c blasto-core-arm64.iso.sha256)
  sha256sum out/arm64/blasto-core-arm64.iso
  python3 -IS tests/boot.py arm64 --profile core --live-kvm
  python3 -IS tests/install_kvm.py arm64
  (cd out/arm64 && sha256sum --strict -c blasto-core-arm64.iso.sha256)
)
```

Save the host type, kernel and QEMU versions, test revision, ISO digest and result of each start. Check for seven QMP confirmations of active KVM, two from the live boots and five from installation and recovery. Require the final Core recovery pass and both checksum checks. If any command fails or the underlying host is unknown, keep native acceleration unverified. Keep passwords, disk images and raw console logs private.

### Install and recover Desktop with KVM

Use an unprivileged account on a Linux machine with KVM access and the matching CPU. Build a [standard Desktop ISO](BUILD.md#live-iso) on a clean host and keep the checksum beside it. Allow 8 GiB of temporary disk space and enough memory for a 2,560 MiB guest. For an ARM64 host, substitute `arm64`.

```sh
python3 -IS tests/install_kvm.py amd64 --desktop
```

The [test](tests/install_kvm.py) uses two virtual CPUs, UEFI, a new 8 GiB VirtIO disk and no network adapter. It generates a temporary owner password. All five stages require an active KVM report from the QEMU monitor. There is no fallback to software emulation.

1. Start the read-only Desktop ISO. Use the graphical installer to create the owner and the first Btrfs checkpoint.
2. Boot the installed disk, sign in on the console and through the graphical display, check the Common Apps window and write a home file and a system file.
3. Boot from disk again. Check both files and the desktop session.
4. Start the original Desktop ISO with the installed disk attached. Check the occupied disk and read-only media. Cancel a restore from the live terminal, then complete one.
5. Sign in to Desktop again. Check that the home file survived, the later system file disappeared and Common Apps can be reopened.

On the first and restored sign-ins, the owner runs `blasto-vm-host` before administrator authentication. The test records the guest’s `/dev/kvm` access level separately from the outer QEMU monitor result. An absent or restricted device is a valid observation. Even an accessible device needs a separate nested guest boot to prove acceleration.

See the [measured amd64 Desktop run](RESULTS.md#installing-desktop-and-restoring-a-checkpoint-with-kvm). Look for `verified active KVM via QMP` and an elapsed time for each stage, then `Desktop offline KVM installation and recovery passed`. Each interval covers guest launch through shutdown. ISO checksum verification and the final disk check happen outside those intervals. The test rechecks the ISO after every stage and discards its temporary disk, screenshots and console output. Keep any troubleshooting details private. This is a test of Blasto OS as a guest on Linux. Running VMs inside Desktop is a [separate test](#optional-graphical-management).

### Boot Desktop inside an installed Desktop with KVM

On December 26, 2026, the [x86-64 Linux trial](RESULTS.md#two-accelerated-desktop-boots-inside-desktop) reached LXQt twice in the inner guest. Both inner monitors confirmed active KVM. The outer system then passed an offline restore.

Use a disposable Linux host that permits nested hardware acceleration. Allow space for the Desktop build and the new disk. The largest outer VM here uses **4 GiB of RAM**. One setup stage uses the internet for Debian packages. It needs no external account. Leave personal files, shared folders and physical disks disconnected.

Build the same Desktop ISO as above. Run as a regular user who can access KVM. Replace `amd64` with `arm64` on an ARM64 host.

```sh
python3 -IS tests/install_kvm.py amd64 --nested
```

1. The [runner](tests/install_kvm.py) uses the standard graphical installer offline with KVM and a new 8 GiB disk. It saves the first system checkpoint.
2. One **software-emulated disk boot** uses QEMU user networking. The test checks DHCP, DNS, HTTPS, Debian’s signed indexes and the upgrade simulation. The [package step](tests/nested-packages) simulates installing the matching QEMU system emulator and UEFI firmware. It rejects proposed upgrades and removals and installs with recommendations disabled. The ordinary APT checkpoint hook stays enabled. The VM shuts down before either nested boot.
3. Restart the installed system with KVM, no network adapter and the original ISO as a read-only DVD behind the disk in the firmware boot order. The [guest test](tests/nested-desktop) checks the media checksum after copying the DVD and again after both boots. Inside the disposable guest, the administrator authorizes the owner's user ID with the existing device group for the test processes. They run without supplementary groups or capabilities. The test leaves device permissions and account membership unchanged.
4. The owner runs the [live test](tests/boot.py) twice in the installed system. Each inner VM gets two virtual CPUs, 2 GiB RAM, UEFI, a read-only copy of the same Desktop ISO, no target disk and no network adapter. Check the live overlay, LXQt, window manager, first-use icons and shutdown. Require a separate active KVM reply from each QEMU monitor. The test never substitutes software emulation for an inner boot.
5. Boot the original ISO again and restore the initial system checkpoint. Confirm the optional emulator is absent after sign-in, the later system file disappeared and the home file survived. Check the outer QCOW2 file and discard the private trial files.

Look for `offline nested Desktop FIRST`, `SECOND` and `COMPLETE`, plus `two nested KVM Desktop boots and outer recovery passed`. The two durations cover launch, checks and shutdown of the inner VM. No individual marker, device check or monitor reply establishes a pass. This test covers two live sessions inside an installed guest. The [imported Core disk test](#import-a-disposable-core-disk) covers a separate use of Virtual Machine Manager.

### GitHub runner

To try the live and installed Core checks on a disposable GitHub runner, choose **Actions → Test Blasto OS → Run workflow** on `main` with `amd64` and `kvm`. The host downloads build inputs. Both live boots and all five installation and recovery stages run offline. The hosted runner must expose a KVM device. If the ordinary account lacks access, the manual workflow can run the preflight, live and installation commands under the same non-root user with the device’s existing `kvm` group. In that case, non-interactive sudo starts only `/usr/bin/setpriv`. It sets the original user ID and verified device group, clears supplementary groups and capabilities, resets the environment and prevents privilege gains before invoking Python. If this step fails, the test stops. ISO construction and checksum checks run with the usual account. The workflow leaves group membership and device permissions intact. A failed preflight stops the test before the ISO build. Local checks never request a group change.

For [graphical installation](#install-and-recover-desktop-with-kvm), choose `desktop-kvm` in the same manual workflow on `main`. It checks access, builds a fresh standard Desktop ISO and verifies its two ordinary live boots using software emulation. Only the five subsequent stages use KVM. A failed preflight stops the run before building the ISO. No guest files are published.

For the [nested test](#boot-desktop-inside-an-installed-desktop-with-kvm) choose `nested-kvm`. This option connects the installed guest during package setup. The installer, both nested starts and recovery stay offline. All other KVM tests keep the guest offline throughout. An ordinary Desktop installation test on a runner cannot establish nested acceleration. Check per-user libvirt sessions and graphical management on the intended machine separately.

### ARM64 on GitHub

**Native ARM64 KVM acceleration remains unverified.** The [first-pass decision](PLAN.md#first-pass-decision-on-arm64-kvm) accepts the existing evidence for this milestone. In the [December 28 run](https://github.com/blastoinc/os/actions/runs/52208229305/job/161450273896), the native program checks passed and the runner lacked `/dev/kvm`. Keep the [native boot check](#verify-a-native-kvm-boot) for any future claim of ARM64 acceleration.

For a pull request in this repository, choose **Actions → Test Blasto OS → Run workflow**. Select the review branch, **arm64** and **simulate**. Choose a branch you have inspected. Confirm that the run shows the commit you intend to review. The x86-64 job builds the reference. The ARM64 job then builds the compiler, compares the generated Rust and runs the selected BlastoSpec operations with native binaries. Record the run link, commit, operation count and program count in the PR. A skipped job or a different commit leaves that revision unverified.

The ARM64 job also runs [the disk export checks](DOWNLOADS.md#build-and-check-local-disk-formats). Look for `Disk export selector download-arm64 on aarch64` and all ten lines ending in `and checksum match`. The test converts temporary disks with known data.

The review branch check stops before building or starting a guest. The unsigned Windows tests still run. The following guest options require **main**.

Select `tcg` for two offline software-emulated boots on a runner of the selected CPU type. This option needs no KVM device. Selecting `kvm` still requires hardware acceleration. A failed preflight ends the KVM test. Neither option publishes a download.

[Core booted twice inside a software-emulated ARM64 machine](RESULTS.md#core-inside-an-emulated-arm64-machine). That test shows how the guest kernel handles KVM when QEMU supplies EL2. Keep physical ARM64 KVM results separate.

For ARM64, select `arm64` and choose `tcg`, `kvm`, `desktop-kvm` or `nested-kvm` in the same manual workflow on `main`. The ordinary x86-64 checks must pass first. Only a digest of the generated Rust crosses to the [ARM64 runner](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Arm64-Readme.md). The second checkout uses the same commit. No ISO, tool package or compiler output is uploaded.

The [ARM64 test](tests/arm_host.py) has three separate outcomes to check in the job log.

1. The runner builds [Blasto 0.8.0](https://github.com/blastoinc/blasto/tree/dab4e92e431bbdbcca9d6554e8181eace6c724bc) on ARM64 with Rust 1.90.0 and the locked dependencies. It checks the tag against the pinned commit before building and requires an ARM64 compiler executable. All generated Rust filenames and contents must match the reference digest.
2. The runner checks executable headers and runs all **23 Blasto programs** from [the tool build](scripts/build-tools) directly. Across 35 selected BlastoSpec operations, each operation must pass and launch every program on its [fixed list](tests/arm_host.py). The nine VM Check operations cover the general report, [graphics](spec/install-guest-display.blastospec), [disk models](spec/install-guest-model.blastospec), [PVSCSI advice](spec/install-pvscsi.blastospec), [VMware NVMe](spec/install-vmware-nvme.blastospec), [window text](spec/install-guest-window.blastospec), [Windows VM advice](spec/install-guest-windows.blastospec), [driver names](spec/install-physical-drivers.blastospec) and [wireless bindings](spec/install-radio-bindings.blastospec). These tests use simulated devices. The remaining operations cover accounts, home encryption, disk selection, Docker, recovery, kernel menus, [Atheros USB firmware](docs/WIFI-FIRMWARE.md#atheros-usb-adapters), [Broadcom firmware](docs/WIFI-FIRMWARE.md#broadcom-and-cypress-files) and other tool decisions. Look for `Native ARM64 checks passed for 35 operations and 23 programs.` Check the VM boot results separately.
3. With `tcg`, the runner builds Core and checks two live optical boots under software emulation. With `kvm`, the runner first checks device access. When it succeeds, the runner builds Core, checks both ordinary boots and two live KVM boots, then runs the [five-stage installation and recovery test](#install-and-recover-core-with-kvm). With `desktop-kvm`, the runner requires KVM access, builds Desktop and runs its ordinary live boots and the five accelerated stages. With `nested-kvm`, it requires KVM access, builds Desktop, checks both ordinary boots and runs the [nested test](#boot-desktop-inside-an-installed-desktop-with-kvm). Results from the first two steps remain visible even when preflight fails.

The command check observes Python's `subprocess.Popen` events during each suite. It retains only the names of directly invoked build outputs and clears the set between suites. A launch event precedes completion, so every measured BlastoSpec answer must pass separately. The test records no command arguments. Firmware tests use temporary signing keys and local package fixtures. No installation or disk write on the runner's system is requested by a guest command.

See the [test of all 23 programs](RESULTS.md#all-23-blasto-programs-on-arm64) for the command results and separate guest timings. This test uses the same software emulation for the initial guest build as the x86-64 workflow. ARM64 programs running directly on a Linux host do not establish support for a specific Mac or ARM board.

#### Find an ARM64 runner with a KVM device

In **Actions → Test Blasto OS → Run workflow**, select **main**, **arm64** and **kvm-hosts**. The manual check runs the same [device preflight](tests/live_kvm.py) on GitHub’s standard Ubuntu 22.04, 24.04 and 26.04 ARM64 [runner images](https://github.com/actions/runner-images#available-images). Each job checks out only the preflight file. It skips the compiler builds, Windows tests and guest startup. One failed job leaves the others running.

Check each job’s log. A missing `/dev/kvm` stops the test before QEMU. A runner allocation or checkout failure gives no device result. A pass means the job found the expected character device and could access it. A later allocation can differ. GitHub describes [nested virtualization as experimental](https://github.com/github/docs/blob/main/content/actions/concepts/runners/github-hosted-runners.md).

On December 28, [all three jobs](RESULTS.md#arm64-kvm-device-checks-on-december-28) reached the preflight and found no `/dev/kvm`. For the next full trial, use an ARM64 Linux host where `python3 -IS tests/live_kvm.py arm64` succeeds as the account that will run QEMU.

The full **kvm** job still runs on Ubuntu 24.04 ARM64 and repeats its own preflight. A pass on another image needs a separate full trial on that image. On a prepared ARM64 Linux host, use the [live boots](#verify-a-native-kvm-boot) and [installation and recovery test](#install-and-recover-core-with-kvm). Require active KVM in the QEMU monitor on every start.

## Optional graphical management

To manage a VM as a regular user, start with a **per-user connection**. The following Bash example uses Debian's QEMU driver, file storage and an ARM64 guest. For x86-64 replace `qemu-system-arm qemu-efi-aarch64` with `qemu-system-x86 ovmf`. Desktop already has `qemu-utils` for disk images. Review the available disk space, the checkpoint and the simulated package changes before installing. Leave the system-wide management service and default virtual network out of this test.

```bash
sudo apt update
vm_packages=(qemu-system-arm qemu-efi-aarch64 qemu-utils \
  libvirt-daemon libvirt-daemon-driver-qemu libvirt-daemon-driver-storage \
  libvirt-clients virt-manager)
sudo apt-get --simulate --no-install-recommends --no-remove install "${vm_packages[@]}"
```

If the simulation succeeds and you accept the changes, use the same Bash terminal to install the packages and open Connection Details. Run the last two commands as the desktop user without sudo. An empty list is normal for a new account.

```bash
sudo apt-get --no-install-recommends --no-remove install "${vm_packages[@]}"
virsh -c qemu:///session list --all
virt-manager --connect qemu:///session --show-host-summary
```

A session connection uses the owner's file permissions. Keep private files and devices out of the guest. A system connection has different privileges and can give extensive control over the host. For an interactive test of a full guest, use trusted media and record the following results.

1. Run `virt-host-validate qemu` and review each result. Without KVM, expect to run the guest with software emulation.
2. In Virtual Machine Manager, create a guest on the user session connection. Choose local installation media, the intended architecture and UEFI. Attach a **new disposable virtual disk**. Leave networking, shared folders and device passthrough disconnected for the first test.
3. Boot a trusted guest ISO and check the console, keyboard, storage and clean shutdown. Inspect the running guest XML with `virsh -c qemu:///session dumpxml NAME`, replacing `NAME` with its actual name. Record whether the domain type is `kvm` or `qemu`.
4. Reboot the guest from disk and confirm ordinary user login. Keep guest files in a backed-up directory. A Blasto system checkpoint excludes the owner's home directory. It cannot restore a damaged guest disk stored there.

### Import a disposable Core disk

To [repeat the nested Core test](RESULTS.md#running-core-inside-desktop), use a clean installation of Desktop and a **private copy** of a trusted, powered-off Core QCOW2 disk of the same architecture. Use a fresh disposable disk for the test. A copy can contain the original machine identity, account data and files. Protect both disks and never share them as templates. Never run the source and copy together on a network.

1. Install the packages above and open Virtual Machine Manager with `virt-manager --connect qemu:///session`. Choose **Create a new virtual machine** and **Import existing disk image**. Select only the disposable copy.
2. Choose Debian Linux, one virtual CPU and 768 MiB of RAM. Select **Customize configuration before install**. Use UEFI with a separate writable variable store and VirtIO for the disk. Leave network, shared folders, USB redirection and host devices disconnected. Use VirtIO for the display and keyboard. For a local VNC console, keep its listener on loopback. Run this test on an isolated, single-user system.
3. Start the guest. Confirm the console accepts keyboard input. Create a test file in your home directory, shut down normally and wait for the VM to stop. Use `virsh -c qemu:///session list --all` to check its state.
4. Start the same guest again. Read the first file, create a second file and shut down. Record the actual domain type and any warnings from the host checks. The settings here describe an offline experiment with Core. They do not establish a minimum RAM requirement.

For the specific test inside another software-emulated QEMU guest, we kept the manager open and set the inner virtual clock to follow the number of instructions executed. That clock is for an isolated, disposable test. It changes guest timing. For normal hosting, start with the hypervisor’s own clock and verify that configuration independently.

To match the clock in the recorded double-emulation test only, the lab used a single CPU with `type="qemu"` on the domain. It declared `xmlns:qemu="http://libvirt.org/schemas/domain/qemu/1.0"` on that element and used this fixed setting as a child of `domain`.

```xml
<qemu:commandline>
  <qemu:arg value="-icount"/>
  <qemu:arg value="shift=3,align=off,sleep=off"/>
</qemu:commandline>
```

Use only a configuration you trust. Confirm the domain is using software emulation, with no shared folders, host devices or network adapter. Do not use this clock for KVM or performance measurements.

## Verification status

The Debian 13 package names above were checked against the amd64 and arm64 indexes. The [host results](RESULTS.md#native-hosts-and-acceleration) include amd64 Core live boots, KVM installation and rollback for [Core](RESULTS.md#installing-core-and-restoring-a-checkpoint-with-kvm) and [Desktop](RESULTS.md#installing-desktop-and-restoring-a-checkpoint-with-kvm), direct execution of ARM64 programs and two ARM64 live boots under TCG. The separate ARM64 KVM preflight found no KVM device. Each [installed Desktop trial](RESULTS.md#virtual-machine-manager-inside-desktop) opened the local session in Virtual Machine Manager and booted a small UEFI program inside another QEMU VM with software emulation. We then [imported a full Core guest](RESULTS.md#running-core-inside-desktop) and checked keyboard input through the graphical console on both CPUs. The [nested trial](RESULTS.md#two-accelerated-desktop-boots-inside-desktop) ran a full inner Desktop twice using KVM on x86-64 Linux. ARM64 acceleration and the required Mac and Windows hypervisors still need direct tests.
