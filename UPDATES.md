# Upstream updates

Blasto OS follows Debian 13 **Trixie** on amd64 and arm64. Keeping the Debian kernel, drivers, APT, systemd, LXQt and Firefox ESR as Debian packages lets Debian deliver fixes through its usual repositories. We keep the Blasto tools, desktop defaults and recovery policy in this repository.

## Updating a running system

Both development disks have Debian's signed APT sources for `trixie`, `trixie-updates`, `trixie-security` and `trixie-backports`. The OS uses the Debian archive keyring. The [Btrfs APT hook](RECOVERY.md#apt-transaction-checkpoints) runs on installed systems. Both CPUs passed the [offline package recovery test](RESULTS.md#installed-upgrade-recovery). The ext4 development disks and live overlay do not have this protection. Use backports only for a specific need and test them separately. Keep the codename fixed until a major release migration has passed on both CPUs.

On a disposable, networked installation use the [local administrator](INSTALL.md#local-sign-in) to refresh the index, inspect the proposed changes and apply the ordinary upgrade. The optional preview account has no administrator access.

```sh
sudo apt update
apt list --upgradable
sudo apt -s upgrade
sudo apt upgrade
```

Review the proposed package list before accepting it. Reboot after kernel updates and check `uname -r` and `dpkg --audit`. Back up personal files separately and verify a [recovery point](RECOVERY.md) before updating. A live session discards changes at shutdown. The default QEMU tests intentionally restrict networking. An offline provisioning test alone cannot establish that internet or unattended updates work.

Debian does not update our custom package, themes, firmware loader or recovery policy. The [Blasto APT staging tool](release/README.md) prepares signed updates for our own guest tools. A public endpoint, production certificate, key rotation process and published support dates are still pending. Until then, test those changes in a rebuilt VM. For a version change, [upgrade an earlier Core VM and restore its APT checkpoint](release/README.md#upgrade-a-previous-core-installation) on each CPU. Never disable APT signature checking to install a development build.

## Debian kernel updates

New Btrfs installations use the standard Debian kernel packages. Keep the architecture's `linux-image-amd64` or `linux-image-arm64` metapackage installed. Before updating, check `uname -r`, `df -h /`, `sudo dpkg --audit` and the most recent verified checkpoint. Keep the original [Desktop or Core ISO](INSTALL.md#restore-a-checkpoint) available for a standard VM. Wait for APT, dpkg and initramfs generation to finish. Investigate any error before shutting down.

The installed [Debian hooks](recovery/kernel-hook) check the matching kernel, module index and initramfs with the correct Btrfs driver. The [menu writer](recovery/bootmenu.py) orders the available versions with Debian's package version comparison. It requires a complete running kernel, refuses its removal and replaces `/boot/blasto.cfg` atomically. The EFI loader reads that menu from the active root each boot. This update path applies to new installations using the hooks. Earlier fixed-kernel previews need a fresh test install.

After an update compare the menu with `uname -r` on the next boot. Confirm the new kernel and desktop are healthy before removing an old kernel. Keep at least one working fallback. A failed hook can leave a partially configured package or a changed initramfs even if the menu stays unchanged. Follow the [fallback and recovery steps](RECOVERY.md#installed-kernel-fallback) if boot fails.

## Refreshing build inputs

Our [cloud image manifest](vm/images.sha512) selects one dated revision for both CPUs. The [package manifest](vm/sources.sha256) selects the signed Debian release, both architecture indexes and the exact packages used in the small offline mirror. Seed creation copies only these files, even if the cache contains older versions. Optional profiles resolve additional packages against signed Trixie, updates and security indexes at build time. Their inventories can change between builds.

Use the [build prerequisites](BUILD.md) and an unprivileged Linux account. The refresh command writes a candidate under a new `out/refresh-…/` directory and prints a diff. It never applies the proposal. Exit status 3 with `--check` means the reviewed files differ.

```sh
scripts/fetch
scripts/refresh-inputs --offline --check
scripts/refresh-inputs --online --check
scripts/refresh-inputs --online --cloud 20261217-2695 --check
```

1. Replace the example date and build number with the exact [Debian cloud revision](https://cloud.debian.org/images/cloud/trixie/) under review. A fresh checkout can run the online command directly if the mirror has retired older pinned files.
2. Review the candidate digests. The command verifies Debian's signed InRelease with `sqv`, checks the suite, dates and both index hashes, then reads package names and hashes from those indexes. Cloud SHA512SUMS are fetched over HTTPS. Verify their provenance independently before accepting a different base image.
3. On a focused branch, copy the reviewed files from the printed candidate directory to `vm/`. Recheck the partition layout, installed kernel packages and boot modules for a new cloud revision. The current extraction code expects the ext4 root at sector 262144. A different layout requires a reviewed builder change.
4. Run `scripts/check`, `scripts/fetch` and `scripts/refresh-inputs --offline --check`. Use fresh output directories for the [Core, Desktop and kernel tests](BUILD.md), repeat the [Btrfs tests](RECOVERY.md) and compare package lists before and after the refresh. Retest media, installation, rollback and VM exports affected by the change.
5. Include the input diff, package and size changes, test results and limitations in the PR. Obtain Codex review of the latest commit before merging. If validation fails, keep the previous reviewed revision and its cache. A pinned file on a rolling mirror can disappear, so retain an approved build cache or mirror for recovery.

### Review sudo for a new offline image

The December 17 Debian base includes `sudo` 1.9.16p2-3+deb13u5. The December 28, 2026 signed Trixie security index offers `1.9.16p2-3+deb13u9` for both CPUs. The [separate manifest](vm/security.sha256) pins the two update files. This step covers one package. Use [the ordinary update procedure](#updating-a-running-system) for installed machines.

Run this check from the repository root on a connected build host. It prints the proposed hashes and filenames. It leaves the tracked manifest untouched.

```sh
python3 -I vm/sudo_update.py check
```

The [reader](vm/sudo_update.py) verifies the release signatures, dates, compressed indexes and expanded contents for Trixie main, updates and security. It compares package versions using Debian ordering. The highest version must match across CPUs. A lower version, conflicting digest, proof failure or incomplete rollout stops the check. Exit status 3 means a new version needs review. Compare both rows, the source and the notices. Update the two pins together through a PR, run `scripts/fetch` and test fresh installs on both CPUs before accepting them.

The fetcher rechecks the digest and package metadata of a cached pair offline. If a package is missing, it checks the online proposal against both pins before downloading. A damaged cache stops the build. Keep it aside for investigation and repeat with a fresh cache. Retain verified packages for reproducing earlier development builds after a mirror change. A successful cache check says nothing about newer updates.

## Evidence

On December 25, 2026, the offline reconstruction and online refresh both reproduced the ten architecture-specific index and package records plus InRelease. The cloud refresh matched both reviewed image digests. We built fresh setup media for both CPU targets and checked the selected files. These results establish the input selection and metadata checks for this revision. A future revision still needs its own boot and upgrade evidence.

Both installed Core guests passed the [public Debian checks](RESULTS.md#public-debian-updates) before and after recovery. Separate [upgrade and rollback tests](RESULTS.md#debian-package-upgrade-and-rollback) restored one utility from Debian backports to the stable version on both CPUs. The original executable and dpkg status file matched their saved hashes. [Reproduce the check](INSTALL.md#upgrade-one-debian-package-and-roll-back) in a disposable VM.

The [installed guest test](INSTALL.md#test-a-local-debian-mirror) refreshes the three Debian suites over a restricted virtual network and installs a real Debian package. It checks the guest keyring, native package selection and Btrfs hook independently of public mirror connectivity. See [results for both CPUs](RESULTS.md#signed-debian-packages-on-an-isolated-network). Keep production sources on HTTPS.
