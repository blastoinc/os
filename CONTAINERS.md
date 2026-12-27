# Blasto OS CLI containers

Build the diagnostic CLI for **linux/amd64** and **linux/arm64** from the [native tools](BUILD.md). The image uses a pinned Debian 13 slim manifest, the Blasto hardware adviser, a shell and a report for the current container. Its default user is UID and GID 65534. It shares the host kernel. Desktop startup, disk installation, Btrfs recovery and the Docker daemon belong in a VM or on a host.

To run Docker Engine **inside** Blasto OS, [choose it in setup](#choose-docker-in-setup) or build the [developer VM](BUILD.md#docker-engine-guest). It includes Compose and Buildx. The [local guest checks](RESULTS.md#developer-vm) require no registry or account.

## Local build and test

Use a Linux amd64 build host, Docker Engine 29 with Buildx and a static `qemu-aarch64` for the ARM smoke test. Only use a trusted local Docker daemon. The Docker client must be able to bind mount that emulator on the daemon's host. Allow access to the official Debian image for the first build. Install the Debian packages `skopeo`, `umoci` and `proot` to verify the offline downloads. PRoot needs permission to trace its own test processes.

```sh
scripts/check
scripts/container
tests/containers
scripts/container-archives
tests/container-archives
scripts/container-inventory
```

The build writes two local tags. The smoke test runs the native adviser and status report with networking disabled, a read-only root, no capabilities and no new privileges. The arm64 test explicitly invokes the static emulator on x86-64. The report shows available cgroup counters. Visibility of a device or a memory limit can differ from the host.

Both smoke tests compare the installed adviser, `blasto-hw` and `blasto-status` byte for byte with the current build. They check seven replies to simulated Wi-Fi observations. With an interface present, a successful scan returns `[scanned]`, a software block returns `[disabled]` and a physical block returns `[switch]`. Without an interface, the adviser explains either block and says that no interface was detected. An open switch alone returns `[absent]`. Claiming a successful scan in that state returns `[conflict]`. These checks require no wireless adapter and leave the host radio alone.

Try the image that matches your CPU.

```sh
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges blasto-os:local-amd64 blasto-status
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges blasto-os:local-amd64 /usr/lib/blasto/adviser present open passed unknown
```

## Offline files

The archive command expects Docker saves containing OCI image manifests. It verifies the target architecture, OS, default user and blob digests, and checks the combined index a second time after writing it. Move an existing `out/containers` aside first.

Run `tests/container-archives` on these freshly created files. It imports each Docker save and each CPU target of the combined image into four independent, empty stores using Skopeo. It unpacks each filesystem with umoci, runs the adviser and report from the imported payload with PRoot, and checks its license files. The import test needs no network or Docker image cache. PRoot is for executing these trusted local builds. It provides no security boundary for arbitrary downloads.

| Local file in `out/containers/` | Use |
| --- | --- |
| `blasto-cli-amd64.docker.tar` | Load into Docker on an Intel or AMD 64-bit machine |
| `blasto-cli-arm64.docker.tar` | Load into Docker on an ARM64 machine, including Apple silicon |
| `blasto-cli.oci.tar` | A two-platform OCI image layout for OCI-compatible tools |
| `SHA256SUMS` | Local integrity check. A distribution requires a signed checksum list. |

```sh
cd out/containers
sha256sum -c SHA256SUMS
docker image load --input blasto-cli-amd64.docker.tar
```

## Check package sources and notices

Run `scripts/container-inventory` as a regular user in the same checkout, with the original tool packages in `out/`. It compares both saved image formats and prepares separate [review folders](release/INVENTORY.md#cli-containers) under `out/inventory-cli/`. These include Debian source versions, copied Blasto file checksums, package notices and common license files. They are for local review. Keep the original images and build inputs until release review is complete.

### CLI image test results

On December 25, 2026 UTC, the local images built with `blasto-hw` 0.5.0-1 passed on both CPUs. The test host ran amd64 directly and arm64 through QEMU user emulation. Both Docker saves and both targets of the combined OCI archive passed the same three Wi-Fi checks after import. The adviser and both scripts matched the build in all six runs. The earlier images with 0.4.0-1 reported an invalid observation for a software block.

Each new archive inventory listed 78 Debian packages and six copied files. No package notice was missing. These local checks cover file content and CLI behavior. Distribution review, signing and Docker Hub publication remain open.

### Standard library notices in the CLI

On December 26, 2026 UTC, we ran both `blasto-hw` 0.6.1-1 CLI images offline with a read-only root and no Linux capabilities. We also checked each architecture after importing its Docker and OCI archives into isolated directories. All four imports passed. Each inventory still had 78 Debian packages. The [19 copied files](release/INVENTORY.md#cli-containers) include the six earlier files and 13 Rust notices. The notices match the compiler distribution and the local tool package on each CPU. The [full checks and limitations](THIRD_PARTY_LICENSES.md#rust-standard-library-notices) apply before redistribution. The test left all images local.


## Choose Docker in setup

Use this option to run containers **inside a Core or Desktop VM**. The standard ISO leaves Docker off. A developer build adds an unchecked option to [graphical and terminal setup](INSTALL.md#optional-docker-engine). The local owner can manage the daemon through sudo. No Docker Hub login, Blasto plan or trial is required. The system service starts on boot only if selected.

Build on the [Linux host](BUILD.md#host-prerequisites) in a fresh checkout. The following example creates a Core ISO, runs a fresh installation on a disposable disk, cancels a recovery and then restores the first checkpoint.

```sh
BLASTO_INCLUDE_DOCKER=1 scripts/build-iso amd64 core
python3 tests/install-vm.py amd64 --install-docker --recover
```

Repeat with `arm64`. To exercise the graphical path, build the matching Core ISO for recovery, then run the following on a separate fresh Desktop target.

```sh
BLASTO_INCLUDE_DOCKER=1 scripts/build-iso arm64 desktop
python3 tests/install-vm.py arm64 --profile desktop --gui --install-docker --recover
```

Choosing Docker never selects a Blasto product. Adding a signup link never selects Docker. Inspect the final summary before confirming.

The build rechecks the signed Debian archives and embeds a package list in the live initramfs. Setup verifies package files against that list, simulates the combined selection without network access and installs the packages before the initial checkpoint. Verify the ISO itself from a trusted source. An inventory on untrusted media cannot establish authenticity.

See the [installed results](RESULTS.md#docker-selected-during-setup).

The seven package files checked on December 25, 2026 total 88.6 MiB for amd64 and 63.4 MiB for arm64. Debian's Installed-Size fields add up to about 374 MiB and 307 MiB respectively. Allow extra space for images, volumes, caches and snapshots. Container data has [separate Btrfs subvolumes](RECOVERY.md#disk-layout) and needs separate backups.

## Offline Docker packages

An image builder can prepare Docker Engine, its CLI, Compose, Buildx, containerd, runc and tini for offline use in a Blasto guest. Use a trusted [Linux build host](BUILD.md#host-prerequisites) with Debian's archive keyring, APT, sqv and e2fsprogs. This step leaves the host's packages and services untouched.

```sh
scripts/fetch
scripts/cache-profile amd64 docker
scripts/docker-packages amd64
python3 tests/check-docker-packages.py amd64
(cd out/docker-packages-amd64 && sha256sum --check --strict SHA256SUMS)
```

Repeat with `arm64`. The cache step needs network access. The exporter works offline with current signed lists for trixie, trixie-updates and trixie-security. It verifies the three signatures and index hashes, selects the newest version from those lists using Debian version ordering and checks the copied bytes against the selected records. The seven packages must all pass before the new directory appears. A changed dependency set needs review. If metadata has expired, refresh the cache and move the previous output aside before rebuilding.

The local checksum file checks for accidental changes during handling. Keep it with the reviewed package set on trusted media. It cannot authenticate a third-party download. The base installation already supplies Btrfs tools. These package files contain no container image or Docker Hub credentials.

## Check container data after rollback

Blasto installs the system, Docker data and containerd data on separate Btrfs subvolumes. Restoring a system checkpoint leaves images and named volumes at their **current** state. Back up databases and other stateful workloads separately. An older engine or application may not understand newer on-disk data.

Use a fresh [Core test disk](INSTALL.md#reproduce-the-checks), a matching ISO and the trusted Docker profile cache. The cache needs a network connection during preparation. The test VM runs offline.

```sh
scripts/cache-profile amd64 docker
python3 tests/install-vm.py amd64 --docker-recover --timeout 4800
```

Repeat with `arm64`. The [test](tests/installed-docker) installs seven Debian packages from read-only media into the guest with APT, checks the automatic checkpoint, then takes a new checkpoint with Docker installed. It makes a new image and named volume **after** that checkpoint. The live ISO restores the root. On reboot the harness compares the package database hash and image ID, starts Compose without pulling, reads the volume and checks that the ordinary account cannot write to the daemon socket. It keeps the test disk for local inspection. Use a new test directory for a repeat run.

The [installed guest results](RESULTS.md#docker-data-after-an-installed-rollback) cover the same Engine version on both sides of a restore. The test does not exercise database consistency during a crash, an engine downgrade, external volume drivers or a registry.

## Docker Hub release procedure

**No public image is advertised yet.** Keep Docker Hub downloads alongside the platform-specific VM downloads. Publish immutable version tags after the [distribution review](LICENSING.md), with source, component notices, signed checksums, package inventories and test evidence for the exact files. Confirm the project controls the destination namespace and repository. Keep registry credentials out of Git and build contexts.

Before any push, enable and confirm [Docker Hub tag immutability](https://docs.docker.com/docker-hub/repos/manage/hub-images/immutable-tags/) for **all tags**, including the version and both architecture tags. Confirm the three proposed names are unused. Stop if immutability cannot be enforced. Issue a new version for any correction. If a partial push fails, check the registry contents before deciding how to complete the release.

The following is a maintainer procedure for an approved release. Set `DOCKERHUB_NAMESPACE` and `VERSION` to the confirmed namespace and release version. Authenticate using the Docker client's credential store first.

```sh
image="docker.io/${DOCKERHUB_NAMESPACE:?}/blasto-os"
version=${VERSION:?}
for arch in amd64 arm64; do
    docker tag "blasto-os:local-$arch" "$image:$version-$arch" || exit 1
    docker push "$image:$version-$arch" || exit 1
done
docker buildx imagetools create -t "$image:$version" "$image:$version-amd64" "$image:$version-arm64"
docker buildx imagetools inspect "$image:$version"
```

Check that the published tag resolves to the intended platforms and record its registry digest. Pull and run that digest independently on both CPU architectures before adding a public link. A registry can compress layers differently from a local Docker save. Compare the actual image configuration and filesystem contents.
