# Review the packages behind a live image

Use this report to plan source delivery and notice review for **one specific powered-down build**. It covers the installed package database and two additional Debian packages used to start a live ISO. It does not authorize publication.

## Collect the report

Use the [Linux build environment](../BUILD.md#host-prerequisites) with Debian dpkg, e2fsprogs, QEMU image utilities and GNU tar. Build the guest, shut it down and create the [local package manifest](../scripts/manifest). Cache the matching [boot inputs](../live/boot.sha256). Run the following commands in the repository root.

```sh
scripts/cache-boot
scripts/release-inventory amd64 core
scripts/release-inventory amd64 desktop
```

Repeat with `arm64`. Keep enough temporary space for a sparse copy of the guest partition. Use the original build directory. The [reader](inventory.py) holds the VM lock, checks the disk and package inventory against the local hashes, and reads the copy without mounting it or executing guest code. It compares dpkg's installed set with `packages.tsv` and verifies each extra boot input against its pinned digest.

The result for an amd64 Desktop build is under `out/inventory-desktop-amd64/`. Keep it with its matching build evidence. Move the output directory aside before reviewing another build.

| File | Review step |
| --- | --- |
| `summary.json` | Match CPU, profile and disk digest. Investigate every missing package notice. |
| `binary-packages.tsv` | Check scope, binary, architecture, binary version, source and exact source version. The last column records the original archive digest for a pinned boot tool. A blank value means the original package archive was not verified here. |
| `linked-sources.tsv` | Include additional source versions declared in `Built-Using` and `Static-Built-Using`. Debian's signed Linux package can refer to a separate kernel source. |
| `source-packages.tsv` | Match each name **and version** with the corresponding source files. Retain epochs and binary rebuild distinctions. |
| `notices/` | Check the original copyright file contents by SHA-256. Identical files share one copy. Preserve Debian's common license files and all other required notices separately. |

## Measured development builds

The December 25, 2026 review used the local Debian 13 images with `blasto-hw` 0.2.0-1 and the matching pinned GRUB and BusyBox inputs. Counts are per image. A package appearing in both Core and Desktop is counted in each report.

| Profile | CPU | Installed entries | Extra boot inputs | Additional source references | Distinct source and version pairs | Distinct notices | Missing package notices |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core | amd64 | 325 | 2 | 83 | 292 | 222 | 0 |
| Core | arm64 | 324 | 2 | 82 | 291 | 222 | 0 |
| Desktop | amd64 | 688 | 2 | 83 | 530 | 460 | 0 |
| Desktop | arm64 | 686 | 2 | 82 | 529 | 460 | 0 |

Every report is marked **review required**. A package name in dpkg identifies the installed record. Confirm origin against signed archive metadata and retain corresponding source, build scripts and notices for the exact release. Review the ISO overlay, separately compiled Blasto tools and Rust dependencies, artwork, generated boot media, firmware, desktop defaults and any optional product bundles separately. Review containers and VM exports against their own file sets. Repeat on the final sanitized, signed candidate and complete the [distribution checklist](../LICENSING.md#before-distributing-an-image).

## CLI containers

Run the [local container checks](../CONTAINERS.md#local-build-and-test) on trusted, freshly built files. Use the same build tree as the two native packages and the Docker and OCI archives. The report uses Python, dpkg and rootless umoci. It needs neither a running daemon nor a registry connection.

```sh
scripts/container-inventory
```

The [reader](cli_inventory.py) checks the local SHA-256 list, verifies both Docker saves and the OCI archive and requires identical image manifest digests for each CPU across formats. It unpacks the verified layers into a temporary directory for inspection. No program from the image is executed. The report covers the shared OCI filesystem. The [separate import test](../tests/container-archives) also exercises Docker save compatibility. Run both checks.

Review `out/inventory-cli/amd64/` and `out/inventory-cli/arm64/` together. Move existing reports aside before another run. A failed run publishes neither folder.

- `summary.json` identifies the archive pair and image manifest. Review missing notices even if the command succeeded.
- `binary-packages.tsv` separates Debian packages installed in the container from the local package used as the source of copied files. The image only contains selected files from `blasto-hw`. Its dpkg database has no installation record for that package.
- `source-packages.tsv`, `linked-sources.tsv` and `notices/` follow the disk report format. Check `common-licenses/` for the Debian texts referred to by individual packages.
- `blasto-files.tsv` covers the native adviser, its wrapper, the status script, architecture label and both Blasto notice files. The reader checks the files against the local tool package, checkout and intended CPU. Review the copied `NOTICE` as well.

On December 25, 2026 UTC, local Docker and OCI builds from [3d74c7e](https://github.com/blastoinc/os/commit/3d74c7eb387841cd7c6e5c1ca93a3624c2f06ffd) used the tools from `blasto-hw` 0.4.0-1. Both local Docker tags ran offline as the unprivileged user. The four independent archive imports passed the adviser, status and license checks.

| CPU | Installed Debian packages | Additional source references | Distinct source versions including the tool package | Distinct notices | Common license names | Missing package notices |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| amd64 | 78 | 71 | 121 | 56 | 26 | 0 |
| arm64 | 78 | 70 | 120 | 56 | 26 | 0 |

These records do not establish publisher identity, verify every base package against a signed Debian index or supply corresponding source. Keep the reports marked **review required**. Recheck the final archives, license obligations, linked code and distribution rights before publishing to a registry.
