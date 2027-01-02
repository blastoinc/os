# Prepare the Blasto APT channel

This is a **local staging workflow**. There is no public update endpoint, production certificate or automatic enrollment. Debian continues to supply the kernel, drivers and the rest of Debian through the [existing sources](../UPDATES.md).

The [builder](channel.py) accepts only the first-party `blasto-hw` package for amd64 and arm64. Both files must have the same version, matching architecture fields and valid `Installed-Size` values for [Btrfs checkpoints](../RECOVERY.md#apt-transaction-checkpoints). The builder also checks that dpkg can list the data archive of each captured package. The signed metadata binds the package indexes to exact SHA-256 digests. The indexes bind the package names to the approved bytes. This channel excludes Blasto product installers, service accounts and Debian mirrors.

## Build and review

On the [Linux build host](../BUILD.md#host-prerequisites), use a reviewed checkout and a synchronized UTC clock. Use a new Debian package version for changed bytes. Keep the prior archive and version ledger available to detect accidental reuse or downgrades.

```sh
scripts/check
dpkg-deb --info out/blasto-hw-amd64.deb
dpkg-deb --info out/blasto-hw-arm64.deb
sha256sum out/blasto-hw-*.deb
scripts/apt-channel prepare >out/Release
```

Review the changes, control fields, payloads, notices, test evidence and both package hashes. On a separate trusted checkout, have the release operator compare the proposed metadata with the approved packages using `scripts/apt-channel check out/Release`. This step checks the contents before signing. Keep the build inputs unchanged through assembly.

## Sign outside the build

The authorized release operator signs the approved `Release` file with the Linux GPG key described in [code signing](../docs/CODE_SIGNING.md). The same key writes clear-signed `InRelease` and detached `Release.gpg`. Use a supported modern OpenPGP signature. Obtain the **public** certificate through an independent trusted channel and verify its fingerprint with the operator.

```sh
scripts/sign-linux apt out/Release
scripts/apt-channel assemble --inrelease out/InRelease --release-gpg out/Release.gpg \
    --keyring /trusted/blasto-archive.pgp
```

The command invokes `sqv` with the explicit keyring, checks both `InRelease` and `Release.gpg`, and compares the verified text with a new calculation from the two local package files. It rejects future dates, expired metadata, a changed package, a changed origin or suite and a previous output directory. The validity window is seven days. Plan signed refreshes before expiry even when there is no package change.

A successful build produces `out/apt-channel/` containing the pool, compressed and uncompressed indexes, by-hash paths, `dists/trixie/Release`, `dists/trixie/InRelease` and `dists/trixie/Release.gpg`. Keep existing package versions and their by-hash indexes available to clients of earlier signed releases. Promote new package data first and the signed metadata last. The tool never uploads anything or manages old releases.

## Before enabling a client

1. Approve the actual HTTPS endpoint, key custodians, rotation and revocation procedures, update cadence, access controls, source obligations and support window. Record those decisions in [open questions](../QUESTIONS.md).
2. Ship the independently verified public certificate through trusted media or an existing authenticated update. Scope the certificate to this source with `Signed-By`. Keep Debian's own keyring and sources intact. Restrict the archive to the intended packages with a reviewed APT preferences file.
3. On fresh test guests check the origin and version with `apt-cache policy blasto-hw`. Inspect `sudo apt -s install --only-upgrade blasto-hw` before applying a candidate. Verify checkpoint creation, reboot, rollback and an expired or invalid repository on both CPU families. Do not weaken signature, time or TLS checks.
4. Publish installation instructions only after those tests and the [distribution checks](../LICENSING.md). A private test certificate cannot authorize a public update.

## Reproduce offline tests

Install `gnupg`, `sqv` and APT 3 on the Linux build host. Run as an ordinary user. The guest tests also need the [QEMU inputs](../BUILD.md) and a functioning local GnuPG agent.

```sh
scripts/check
python3 tests/check-channel.py
scripts/fetch
tests/apt-vm amd64 --channel
tests/apt-vm arm64 --channel
```

The [local test](../tests/check-channel.py) creates a temporary signing identity, uses isolated APT directories and a local file source, and compares the downloaded packages byte for byte. It checks a damaged package, untrusted publisher, edited metadata, expired release, unexpected origin, changed build and repeat assembly. It installs no packages on the host. The [guest test](../tests/apt-guest) receives only the public test certificate and verified repository, installs the tool inside an isolated Btrfs system and verifies it again after a separate failed upgrade and restore. Keep test media private.

## Test offline firmware on a disposable Core guest

Build the [Core live ISO](../BUILD.md#live-iso) for the test CPU and retain its verified SHA-256 file beside it. Use a regular user account, QEMU software emulation, UEFI firmware, xorriso and enough temporary storage for a new 6 GiB virtual disk. Do not attach hardware. The test uses only freshly created virtual disks.

Start with a separate [Atheros USB kit](../docs/WIFI-FIRMWARE.md#atheros-usb-adapters) for each CPU. This repeatable test is pinned to the signed Debian 13.8 index from 21 November 2026 and `firmware-ath9k-htc` version `1.4.0-110-ge888634+dfsg1-0.1` from Debian main. Each folder must contain exactly these three regular files.

- `InRelease` from `dists/trixie/`
- `Packages.xz` from `dists/trixie/main/binary-amd64/` or `dists/trixie/main/binary-arm64/`
- `firmware-ath9k-htc_1.4.0-110-ge888634+dfsg1-0.1_all.deb`

A newer mirror may already differ. Use the retained signed inputs that match the [test hashes](../tests/firmware_trial.py). Keep the checks enabled. The CPU names refer to the guests.

```sh
python3 -EB tests/firmware_trial.py amd64 "$PWD/kit-amd64"
python3 -EB tests/firmware_trial.py arm64 "$PWD/kit-arm64"
```

The five starts cover installation, first login, reboot without the kit, recovery and login after recovery. Only the first login has the second, read-only drive. The [guest](../tests/firmware_trial_guest.py) checks that a damaged copy is refused and verifies both AR7010 and AR9271 names. The offline VM uses empty APT sources to simulate and install just this package. Debian 13 also prevents local staging when `--no-download` is set. After reboot it checks all seven files and the package database. Recovery must use the new pre-installation checkpoint, leave the home marker intact and restore the original package state.

This exercise cannot demonstrate that an adapter loads firmware, finds an access point or associates with it. Record that separately on physical machines.

## Upgrade a previous Core installation

Use a trusted earlier **Core** ISO for each CPU and keep its original SHA-256 record. Build the newer guest tools on the [Linux build host](../BUILD.md#host-prerequisites) with `scripts/check`. The new `blasto-hw` version must sort after the installed version according to dpkg. Run this test as an ordinary user. It needs QEMU with software emulation, UEFI firmware, xorriso and the local channel test prerequisites.

In a clean build directory, place a copy of the earlier ISO and its matching checksum file at `out/amd64/blasto-core-amd64.iso` and `out/amd64/blasto-core-amd64.iso.sha256`. Use `arm64` in both names and the folder for the other CPU. Each checksum file contains the trusted SHA-256, two spaces, the ISO filename and a newline. Compare the digest against your independently retained record before running. A checksum supplied with an unknown ISO cannot establish who made it.

```sh
python3 tests/tool_upgrade.py amd64
python3 tests/tool_upgrade.py arm64
```

The [runner](../tests/tool_upgrade.py) creates a temporary publisher and a new virtual disk with no network adapter. It verifies the disk structure with `qemu-img check` after each of five boots.

1. Install the earlier Core system with a temporary local owner.
2. Attach a read-only test archive. [Inside the guest](../tests/upgrade_guest.py), require refusal with the Debian keyring alone. Scope the temporary certificate to this local source under `/run`. Simulate the upgrade and require exactly one package change. Upgrade, record the APT checkpoint and compare the installed files, modes and link destinations with the new package.
3. Eject the update archive, reboot and check the package database and tools again.
4. Boot the same previous Core ISO, cancel recovery once, then restore that APT checkpoint.
5. Boot from disk. Require the previous tools and package database, the original owner file and the absence of the post-upgrade root marker.

See the [0.6.1-1 to 0.6.2-1 results](../RESULTS.md#signed-tool-upgrade-on-an-earlier-core-installation). The test removes its temporary guest and publisher files on exit. A pass checks the local upgrade path only. Production signing, publisher ownership, online enrollment and key rotation need separate evidence.

## Verification on December 25, 2026

On the Linux build host, isolated APT clients for amd64 and arm64 accepted the test certificate, fetched their matching guest packages byte for byte and rejected modified payloads. A client with only Debian's public keyring refused the test archive.

In both disposable QEMU guests, APT installed the guest tool from the signed local source after a verified Btrfs checkpoint. The new VM hosting report ran in the chroot. A deliberately oversized package stopped before its install script. A subsequent failing package upgrade was rolled back offline. The package status checksum matched the pre-failure copy, the audit was clean, a home marker survived and the guest tool still ran. The test covers a local repository and an isolated filesystem. Production HTTPS delivery, rotation and upgrades between published tool versions are pending.
