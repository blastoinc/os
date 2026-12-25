# Blasto OS CLI containers

Build the diagnostic CLI for **linux/amd64** and **linux/arm64** from the [native tools](BUILD.md). The image uses a pinned Debian 13 slim manifest, the Blasto hardware adviser, a shell and a report for the current container. Its default user is UID and GID 65534. It shares the host kernel. Desktop startup, disk installation, Btrfs recovery and the Docker daemon belong in a VM or on a host.

To run Docker Engine **inside** Blasto OS, build the [developer VM](BUILD.md#docker-engine-guest). It includes Compose and Buildx. The [local guest checks](RESULTS.md#developer-vm) require no registry or account.

## Local build and test

Use a Linux amd64 build host, Docker Engine 29 with Buildx and a static `qemu-aarch64` for the ARM smoke test. Only use a trusted local Docker daemon. The Docker client must be able to bind mount that emulator on the daemon's host. Allow access to the official Debian image for the first build. Install the Debian packages `skopeo`, `umoci` and `proot` to verify the offline downloads. PRoot needs permission to trace its own test processes.

```sh
scripts/check
scripts/container
tests/containers
scripts/container-archives
tests/container-archives
```

The build writes two local tags. The smoke test runs the native adviser and status report with networking disabled, a read-only root, no capabilities and no new privileges. The arm64 test explicitly invokes the static emulator on x86-64. The report shows available cgroup counters. Visibility of a device or a memory limit can differ from the host.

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
