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
