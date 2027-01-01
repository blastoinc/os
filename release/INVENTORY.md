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

## Export an SPDX package report

Use the completed inventory for one CPU and edition. From the repository root, select the folder that belongs to the image under review. This example refuses to overwrite an earlier report.

```sh
(
    set -C
    umask 077
    python3 -IB release/package_spdx.py out/inventory-desktop-amd64 > desktop-amd64.spdx.json
)
```

Use `out/inventory-cli/arm64` for the ARM64 container. Keep the report with its inventory and original notices. A failed command writes no document. Check its exit status before using a redirected file.

The [exporter](package_spdx.py) reads local records. It checks the source and binary tables, verifies every referenced copyright file by SHA-256 and refuses missing notices. It gives each export a fresh namespace and UTC timestamp. Compare the packages and relationships to check for changes.

| SPDX 2.3 field or relationship | What it records |
| --- | --- |
| Image checksum | SHA-256 of the original disk or uncompressed Docker archive. Use the separate ISO checksum when checking a download. |
| `CONTAINS` | Installed packages on the disk or in the container. The document describes the two extra live boot inputs separately. |
| `BUILD_DEPENDENCY_OF` | Each linked source and its original `Built-Using` or `Static-Built-Using` field. For the CLI, it also identifies the package that supplied the copied tools. |
| `GENERATED_FROM` | The source package and exact version recorded for each binary. Distinct source versions stay separate. |
| `sourceInfo` | Binary scope, architecture and a relative path to the saved notice named by its digest. Only boot inputs and the copied tool package carry an original package archive checksum. |

The report covers package metadata. It does not analyze every file, authenticate the inventory, confirm source availability or infer license terms. The standard `CC0-1.0` data license covers the generated SPDX metadata. The software and original notices retain their own terms. `NOASSERTION` leaves license and copyright decisions with the reviewer. Complete the [signed index checks](#check-binary-versions-against-the-same-signed-release), compare the original notices and follow the [distribution checklist](../LICENSING.md#before-distributing-an-image) before publishing any image.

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
- `blasto-files.tsv` covers the native adviser, its wrapper, the status script, architecture label, both Blasto notice files and the [Rust standard library notices](../THIRD_PARTY_LICENSES.md#rust-standard-library-notices). The new total is 19 copied files. Check the additional 13 files under `rust/` in the report. The reader checks the files against the local tool package, checkout and intended CPU. Review the copied `NOTICE` as well.

On December 25, 2026 UTC, local Docker and OCI builds from [3d74c7e](https://github.com/blastoinc/os/commit/3d74c7eb387841cd7c6e5c1ca93a3624c2f06ffd) used the tools from `blasto-hw` 0.4.0-1. Both local Docker tags ran offline as the unprivileged user. The four independent archive imports passed the adviser, status and license checks.

| CPU | Installed Debian packages | Additional source references | Distinct source versions including the tool package | Distinct notices | Common license names | Missing package notices |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| amd64 | 78 | 71 | 121 | 56 | 26 | 0 |
| arm64 | 78 | 70 | 120 | 56 | 26 | 0 |

On December 26, 2026 UTC, the [CLI checks](../CONTAINERS.md#standard-library-notices-in-the-cli) repeated the inventory for `blasto-hw` 0.6.1-1. The Debian counts and source counts matched the table. Each `blasto-files.tsv` now lists **19 files**. The new `rust/` folder in each report holds the 458,581 bytes of upstream license material. The 13 added files are counted separately from Debian notices. Both archives for a given CPU matched. No archive was uploaded to a registry.


These records do not establish publisher identity, verify every base package against a signed Debian index or supply corresponding source. Keep the reports marked **review required**. Recheck the final archives, license obligations, linked code and distribution rights before publishing to a registry.

## Match Debian sources

After creating the inventories, use the [source review tool](source_review.py) with one or more of their directories. Run it as an ordinary user with Debian's archive keyring, `sqv`, `curl` and Python. Use a new output directory for every review. These examples assume both Core and Desktop editions and both CLI images were built in this checkout.

```sh
scripts/source-review --online out/inventory-{core,desktop}-{amd64,arm64} out/inventory-cli/{amd64,arm64}
scripts/source-review --indexes out/source-review/indexes --output out/source-replay \
  out/inventory-{core,desktop}-{amd64,arm64} out/inventory-cli/{amd64,arm64}
diff -qr out/source-review out/source-replay
```

The first command retrieves Debian metadata for Trixie, updates and security. The second verifies the saved metadata offline. Both check suite signatures and dates, the compressed and expanded source index digests, and the exact versions in the binary and linked-source tables. Expired metadata stops the review. Use trusted local inventories from the actual artifacts. A report cannot prove which archive originally supplied an installed file.

| Output | Use |
| --- | --- |
| `summary.json` | Match each disk or CLI archive, platform manifest and signed release digest. Estimate storage for the source files. |
| `requirements.tsv` | Check each source name and version, including epochs, and every image that needs it. Handle `blasto-hw` as a local source. |
| `source-files.tsv` | Find the exact Debian source description, archives and related files with HTTPS URL, size, suite and SHA-256. |
| `indexes/` | Keep the authenticated metadata with the evidence. It cannot replace the actual source archives. |

Exit code 3 preserves a report with unresolved Debian source versions. A newer version cannot substitute for a missing one. Locate trustworthy archived sources or rebuild and retest affected images before distribution. An exit code of 0 only establishes index coverage. Review local sources, including the Blasto compiler and Rust dependencies, separately.

### Check binary versions against the same signed release

Use `--with-binaries` when preparing a release. Run these commands in Bash from a trusted checkout after building the six inventories. A single inventory works too. Use the same inputs and option for the offline replay.

```bash
inputs=(out/inventory-{core,desktop}-{amd64,arm64} out/inventory-cli/{amd64,arm64})
scripts/source-review --online --with-binaries --output out/release-check "${inputs[@]}"
scripts/source-review --indexes out/release-check/indexes --with-binaries \
  --output out/release-replay "${inputs[@]}"
diff -qr out/release-check out/release-replay
```

The [binary checker](binary_review.py) reads the package indexes for each requested CPU from the same signed Debian releases as the source review. This adds about 20 MiB of compressed metadata for both CPUs. It verifies each compressed and expanded index, matches the exact package name, version and architecture and checks the source name, source version, `Built-Using` and `Static-Built-Using`. A package marked `all` must appear in each relevant CPU index. The BusyBox and GRUB archive hashes must also match their pins.

The new `binary-matches.tsv` records one row per image, scope and package. An indexed row lists every agreeing suite, the signed archive SHA-256 and its size. `summary.json` lists record counts under `binary_records`. Its `distinct_indexed` count groups identical name, version and architecture triples across images. Check `blasto-hw` separately using the [local source rebuild](#reproduce-the-blasto-guest-tools).

A missing exact binary or source version preserves an unresolved report with exit code 3. A contradictory source, a changed boot package checksum or an invalid index stops the review before saving a report. To refresh expired metadata, start a new online review and keep the previous report for comparison. Omitting `--with-binaries` still produces the source-only report.

This checks inventory metadata against Debian. It does not download binary packages, verify the installed files or grant permission to distribute an image.

### Look for newer Debian builds

Run the [version check](version_review.py) before refreshing the image pins. Use fresh metadata for current results. The example reuses the signed indexes saved by the preceding binary review. To fetch all three suites in one pass instead, replace `--indexes out/release-check/indexes` with `--online`.

```bash
scripts/source-review --indexes out/release-check/indexes --check-versions \
  --output out/version-review "${inputs[@]}"
```

This includes the exact binary and source checks. Read `binary-matches.tsv` for the build you have and `binary-versions.tsv` for the highest indexed build. Each row is one package in one image and scope. The highest build can have a different source or architecture. Its suites, SHA-256, size and source fields describe that build. The comparison uses Debian's `dpkg` ordering across stable, updates and security for the image CPU. Architecture-independent builds count only where that CPU's index lists them.

| Exit | Meaning |
| --- | --- |
| 0 | Each Debian entry matches the highest indexed build and exact coverage passed. |
| 3 | An exact source or binary is missing. Check the saved report even if newer builds also exist. |
| 4 | Exact coverage passed and one or more higher versions are available. Review those rows before rebuilding. |

The counts under `binary_records.version_check` in `summary.json` use the same status names as the table. `same` means the version string and architecture both match. `higher` and `lower` compare the highest indexed version with the image. `equivalent` means equal ordering with different text or architecture. An `absent` package has no entry for this CPU. Local Blasto tools stay `local`. Tied highest builds with different identities or conflicting records stop the check before publication.

This check downloads no packages and changes no pins. Dependencies, holds and pin priorities can affect the version APT would install. Simulate the upgrade on a matching guest, review the new sources and notices and repeat boot and recovery tests after a change.

### Compare package notices with Debian archives

After the binary review passes, use the [notice checker](notice_review.py) to check the actual packages. Run this in Bash as an ordinary user. Keep the inventories with their original builds and use a private local cache. The six preview inventories below need about 890 MB of cache and space for one more package plus the signed indexes.

```bash
inputs=(out/inventory-{core,desktop}-{amd64,arm64} out/inventory-cli/{amd64,arm64})
common=(--indexes out/release-check/indexes --cache out/deb-cache)
scripts/package-notices "${common[@]}" --fetch --output out/notice-check "${inputs[@]}"
scripts/package-notices "${common[@]}" --offline --output out/notice-repeat "${inputs[@]}"
diff -qr out/notice-check out/notice-repeat
```

Both commands recheck the saved Debian signatures, dates, source records and binary records. Start with a new output directory each time. Only `--fetch` can download missing files. Each archive name must match the source directory, package, version and architecture in the signed record. The cache uses the archive SHA-256 as the filename. A damaged entry stops the check. Investigate it before setting it aside. An interrupted fetch can leave verified archives for the next run.

The checker verifies size and digest before passing a private copy to `dpkg-deb`. It reads the control fields and the documentation stream without installing a package or running its programs. It follows shared documentation directories by package name within one image and scope. It accepts up to eight packages in a chain and an ordinary copyright file of at most 16 MiB. A missing target, a cycle, an unsupported link or a different copyright file stops the check.

- `archive-notices.tsv` lists the original archive hash and size, the chain of packages providing the notice and the notice hash for each Debian record.
- `summary.json` records the image and signed index identities, report digest, byte counts and direct and shared notice totals. The checker verifies the saved local notice against its inventory hash and counts local records separately. [Rebuild the Blasto tools](#reproduce-the-blasto-guest-tools) to check their origin.

Preserve the notice files themselves, Debian common licenses and any required attribution outside the package database. These reports support the [licensing review](../LICENSING.md). They cannot establish that all installed files are unchanged or grant redistribution rights.

### Group notices for a human review

Use `--group` with either package check above to add two tables to the same report. The checker still checks each Debian package and each inventory copy before writing either table. To run from the local cache, use the same `inputs` and `common` arrays and a new directory.

```bash
scripts/package-notices "${common[@]}" --offline --group --output out/grouped "${inputs[@]}"
```

Start with `notice-groups.tsv`. Each row identifies a distinct copyright file by SHA-256. Rows that occur in more images appear first. Read the file under `notices/<copyright_sha256>.txt` in the example inventory. Match the digest in `archive-notices.tsv` to see **every** affected package. One record means one image, scope and binary package. Two images can use the same archive. The direct source count includes exact versions and excludes additional build references.

Then read `source-groups.tsv`. It lists every indexed Debian source and version. Rows with no direct record appear first. For those rows, use the example package and field in `linked-sources.tsv` to find the build reference. Use `binary-packages.tsv` for direct sources. If both link fields name the same version in one package, the linked count includes that record once. A source may have both direct and linked references. Only direct records contribute to its notice count. A zero there means the source needs separate attention.

The `groups` entry in `summary.json` records the SHA-256 of each table, the total number of Debian source versions and how many appear only in links. Review the local Blasto tools, licenses outside the package database, source obligations, modifications and marks separately. Identical text helps plan the reading. It does not grant permission to distribute any of the packages or establish that their obligations match.

On December 27, 2026 UTC, we tested [grouping](https://github.com/blastoinc/os/commit/664a4f6cbb3da0ff8024e4b7bbee24a076c4cc77) on the [firmware display Desktop previews](../RESULTS.md#desktop-on-a-firmware-display), the [Core previews](../RESULTS.md#private-previews-with-a-disk-check-indicator) and both [CLI containers](../CONTAINERS.md#standard-library-notices-in-the-cli), all with `blasto-hw` 0.6.1-1. The four reports from the download and offline runs matched byte for byte. The detailed notice table matched the original ungrouped check of 2,191 Debian records from 1,270 distinct archives.

| Identical notice text seen in | Distinct notices |
| --- | ---: |
| CLI, Core and Desktop | 55 |
| Core and Desktop only | 166 |
| Desktop only | 240 |
| Total across both CPUs | 461 |

Of 534 Debian source versions, 461 appeared only as direct sources, three appeared both directly and in build references, and 70 appeared only in build references. For example, the kernel package points to `linux` 6.12.122-1 through `Built-Using`. We checked every grouped row against the original inventories and excluded the six local Blasto entries from these Debian counts. The table hashes were `8e5f9cce64abe8003a9fdcb7beedb531991c03f48cdb084974ea0666eab017d4` for notices and `2a7820d30a9e4f2683d38a8199b887676bbd93d90d3eb18becbfb8df87ceb508` for sources.

### Check common license files

Debian package notices can refer to texts in `/usr/share/common-licenses`. Check the names and contents supplied by the exact Debian `base-files` version for each image. [The checker](common_licenses.py) runs offline and rechecks the saved signed indexes. Complete the package notice step first so the cache contains the binary packages.

Use the original build tree with the matching owner tools in `out/`. Keep the trusted Linux build hashes separately from the ISOs being checked. Provide the standard local ISO and the original SHA-256 for each Core or Desktop inventory. The example uses the Bash arrays from the previous step. Set each digest variable from the build record. Use an empty output location and leave space in `TMPDIR` for a copy of the largest ISO and its expanded filesystem.

```bash
scripts/common-licenses "${common[@]}" --output out/license-check \
  --iso out/amd64/blasto-core-amd64.iso "${CORE_AMD64_SHA256:?}" \
  --iso out/arm64/blasto-core-arm64.iso "${CORE_ARM64_SHA256:?}" \
  --iso out/desktop-amd64/blasto-desktop-amd64.iso "${DESKTOP_AMD64_SHA256:?}" \
  --iso out/desktop-arm64/blasto-desktop-arm64.iso "${DESKTOP_ARM64_SHA256:?}" \
  "${inputs[@]}"
```

For CLI alone, use `scripts/common-licenses "${common[@]}" --output out/cli-license-check out/inventory-cli/{amd64,arm64}`. The CLI comparison uses the regular copies captured by the [container inventory](#cli-containers), including copies of link targets. Regenerate that inventory from the exact container archives before review.

For installer media, the checker compares the package database with the inventory and reads each required text and direct link inside the ISO without mounting it. It refuses different contents, missing names, mismatched alias targets and changed package versions. It also checks the Common Apps files against the original build tree. It leaves the images untouched.

- `common-licenses.tsv` records the image, package version and digest, name, alias target if applicable, size and text digest.
- `texts/` stores each distinct original text once, named by SHA-256.
- `summary.json` ties the table to the indexes, inventories and ISO digests. Keep it with the exact media.

A match covers the files supplied by `base-files`. Additional local texts, references in individual notices, separate boot components and the obligations for each work still require review. The supplied disk digest identifies the original build inventory. The checker hashes the ISO directly. It does not reconstruct the original build disk.

### Check references in package notices

Add `--references` to the [common license check](#check-common-license-files) above. Use a new output directory. Complete the [package comparison](#compare-package-notices-with-debian-archives) first. The optional scan verifies the digest of every saved package notice against its own inventory. The archive comparison separately checks the Debian origin of that text.

Read `license-references.tsv` alongside `common-licenses.tsv`. Each row gives an image, scope, package, version, architecture and copyright file digest. Open `notices/<copyright_sha256>.txt` from that inventory. The line number starts at one and counts LF characters. The byte offset starts at zero and points to the word `common-licenses`. Keep repeated references, including identical notices shared by multiple packages. The counts in `summary.json` cover occurrences, plus the total number of package records checked, including notices without a match.

| Status | What to check |
| --- | --- |
| `unlisted` | A literal name is absent from this image’s `base-files` list. Check the exact file, the package notice, the applicable upstream terms and any separate license text. |
| `inspect` | The mention needs interpretation. Check the original spelling, grouped filenames, surrounding punctuation and nonstandard paths. |
| `directory` | The notice names the directory. Read the surrounding text to identify any applicable terms. |
| `file` or `alias` | Read `texts/<text_sha256>.txt` and confirm that the name, version and terms apply. For an alias, check `alias_of` as well. |

The [scanner](license_references.py) looks for the ASCII word `common-licenses` anywhere, ignoring case. It matches a file only for a complete, case-sensitive `/usr/share/common-licenses/` path with a simple name and recognized boundaries. It treats a single trailing period as punctuation when the full spelling is absent. It never follows a path from a notice or replaces the original text. This search can miss other references, including a word split across lines. A name match cannot establish redistribution rights. An unlisted path alone cannot establish missing terms.

### Check Debian programs on the live root

Use the [offline program check](installer_tools.py) after reviewing the [signed binary indexes](#check-binary-versions-against-the-same-signed-release). Keep the original installer sources and compiled `out/common-app-{amd64,arm64}` files for the previews you check. Keep the package cache from the [notice comparison](#compare-package-notices-with-debian-archives). For each standard installer, supply its inventory, ISO and an independently verified SHA-256. Run as an ordinary build user with room for a copy of the ISO and its unpacked root.

```sh
python3 -I release/installer_tools.py out/inventory-core-amd64 \
  --indexes out/release-check/indexes --cache out/deb-cache \
  --iso out/blasto-core-amd64.iso "$CORE_AMD64_ISO_SHA256" \
  --output out/installer-tools-core-amd64
```

The check verifies the Debian indexes again, compares the live package database with the inventory and inspects 30 files in 18 packages. These include the Btrfs, partitioning, mount, account and boot utilities, two shells and the Python interpreter. The check compares each regular file's bytes, owner, group and mode against the authenticated archive. It also checks the three program directories. No guest programs run. A failure stops the check before it publishes a report.

Keep `summary.json` with the ISO checksums. It includes each image, selected path, size, SHA-256, numeric mode, package, version and archive digest. The comparison excludes links, search paths, runtime libraries and files outside the fixed program list. It cannot establish which command ran during setup, cover every installed file or grant redistribution rights. Check the [Blasto installer](#compare-the-staged-installer) separately.

#### Selected Debian programs in 0.6.6-1

Each of the [four private ISO builds](https://github.com/blastoinc/os/commit/f510495159d5ea081313e930d03862b896469160) matched the 30 selected files. On each CPU the selected bytes also agreed between Core and Desktop.

| Guest CPU | Core bytes | Desktop bytes |
| --- | ---: | ---: |
| amd64 | 14,521,423 | 14,521,423 |
| arm64 | 15,433,863 | 15,433,863 |

The comparison used 35 distinct Debian archives across the two CPUs. One script package served both. Each run refused a separate cache copy with the final byte of the Btrfs package changed. A separate test refused a wrong ISO digest. None of those refusals produced a report.

### Check the live kernel and early drivers

Run [the boot file check](../scripts/boot-inputs) after [comparing package notices](#compare-package-notices-with-debian-archives). The default mode checks standard [Core and Desktop media](../DOWNLOADS.md). Use [the dedicated mode](#check-dedicated-dual-boot-media) for Windows kits. Supply the original inventories, the matching checkout and its compiled owner tools in `out/`. Keep the builder's ISO hashes separate. Use the same Bash `common` array, signed indexes and offline package cache as above. Leave room in `TMPDIR` for a copy of the largest ISO and its expanded filesystem.

```bash
scripts/boot-inputs "${common[@]}" --output out/boot-check \
  --iso out/amd64/blasto-core-amd64.iso "${CORE_AMD64_SHA256:?}" \
  --iso out/arm64/blasto-core-arm64.iso "${CORE_ARM64_SHA256:?}" \
  --iso out/desktop-amd64/blasto-desktop-amd64.iso "${DESKTOP_AMD64_SHA256:?}" \
  --iso out/desktop-arm64/blasto-desktop-arm64.iso "${DESKTOP_ARM64_SHA256:?}" \
  out/inventory-{core,desktop}-{amd64,arm64}
```

To check one build, supply one `--iso` pair and the matching inventory. Leave CLI inventories out. The check runs offline. It repeats the signed source and binary checks, verifies each ISO hash and compares the package database on the live filesystem with its inventory. It reads the startup files without installing packages or loading drivers.

- `boot-inputs.tsv` lists BusyBox, the kernel and every module from `modules/load` in load order. It gives the file size and SHA-256, package name and version, package archive SHA-256 and original member path. The module hashes identify the uncompressed bytes passed to Linux. Match the package and version to the source and linked source records in the same inventory.
- `summary.json` records ISO, index and build identities, the kernel release, driver counts and digests of the table, initramfs, module list and local `live/init`. The [reader](early_files.py) checks the init script and BusyBox shell link separately from the Debian file count.

Use a new output directory. Investigate a mismatch before proceeding. A match establishes the origin of these files. The default check does not inspect every driver the hardware might need, prove that any module loaded, rebuild the GRUB executable or cover every installer file. Keep the separate boot, source, licensing and signing checks.

#### December 27 boot file comparison

We checked the [private Core](../RESULTS.md#private-previews-with-a-disk-check-indicator) and [Desktop](../RESULTS.md#desktop-on-a-firmware-display) installation ISOs built with `blasto-hw` 0.6.1-1. Each live kernel matched the copy in the live root and the exact Debian kernel package. All four copies of BusyBox matched the pinned Debian archives. The module list and the bytes for each module agreed across the two editions of each CPU.

| CPU | Live kernel | Early modules per ISO | Matched Debian files across both editions |
| --- | --- | ---: | ---: |
| amd64 | `6.12.122+deb13-amd64` | 47 | 98 |
| arm64 | `6.12.122+deb13-arm64` | 46 | 96 |

The additional x86-64 module was `vmw_pvscsi`. The [controller tests](../RESULTS.md#guest-storage-controllers) record the separate observations about what the guest could read. These 194 file comparisons count the copy on each ISO. There are no firmware packages or installation instructions in the report.

### Rebuild the UEFI boot program

For an independent comparison of the complete EFI application on a standard ISO, add `--uefi` to [the boot file check](#check-the-live-kernel-and-early-drivers). Use the exact checkout and Debian GRUB builder that produced the media. The cache must also include `grub-efi-amd64-bin` or `grub-efi-arm64-bin` for each image. On a Debian 13 build host with `grub-mkstandalone` available, a single-image check looks like this.

```bash
scripts/boot-inputs "${common[@]}" --uefi --output out/desktop-arm64-boot \
  --iso out/desktop-arm64/blasto-desktop-arm64.iso "${DESKTOP_ARM64_SHA256:?}" \
  out/inventory-desktop-arm64
```

The [rebuild](boot_loader.py) checks the package record and pin against the signed Debian index before extracting the archive to a temporary directory. It uses that CPU's GRUB modules and independently generates the [ISO boot commands](../scripts/iso) with the volume ID from the verified copy. The preview reader recomputes the ID from the three live files. Changing just the label or mixing boot files stops review. Use the corresponding source revision when reviewing older images with the shared label. The host builds a new executable and compares every byte with the fallback file from the ISO. Nothing from the ISO is executed. A change to the boot script, build tools or module set may change the executable. Resolve differences without replacing the original checksums.

On success, `images.<edition>-<cpu>.uefi` in `summary.json` identifies the file, size, SHA-256, configuration digest, package, package digest and host builder version. The generated executable stays separate from the Debian file count in `boot-inputs.tsv`. An exact match does not qualify the installed bootloader, validate Secure Boot, sign the ISO or show that the firmware can start it. Test installation and recovery on the target separately.

### Compare the staged installer

Use the original clean checkout and its native builds under `out/`. Record the Git commit, tools, ISO checksums and build inputs separately. The tools package version alone cannot identify the installer scripts. Use [the boot check inputs](#check-the-live-kernel-and-early-drivers) above. For example, to check one standard Desktop ISO and its UEFI application together, use a new output directory.

```bash
scripts/boot-inputs "${common[@]}" --installer --uefi --output out/desktop-arm64-checked \
  --iso out/desktop-arm64/blasto-desktop-arm64.iso "${DESKTOP_ARM64_SHA256:?}" \
  out/inventory-desktop-arm64
```

The [installer comparison](installer_files.py) builds a fresh tree with the checkout's [staging script](../installer/stage) as an ordinary user. It runs no program from the image. It checks a standard blank-disk Core or Desktop archive, including its directory layout, the shell link and the early files. The paths, types, permissions and contents under `install/` must match the new tree. This includes the privileged installer action, its sudoers policy, the selected setup interface and the files copied to the installed system. The 15 native program paths must also match the local builds for that CPU.

Use `--installer` by itself if the separate GRUB rebuild is unnecessary. Under `images.<edition>-<cpu>.installer`, `summary.json` gives the count of staged entries and native paths and a file map with byte lengths, modes and SHA-256 hashes. These files are not added to the Debian rows in `boot-inputs.tsv`. A mismatch stops the report. Check the build revision and inputs before repeating the comparison.

This checks reproducibility against trusted local files. It does not authenticate the checkout or compiler, test the installed system or approve distribution.

### Check dedicated dual-boot media

Use `--windows-installer` with the ISO from a [private Windows kit](../WINDOWS.md#build-one-windows-kit). Keep the ZIP, installer and results private. Use the matching guest inventory and the ISO checksum from the builder. The standard ISO has the same filename but a different installer. Keep the two files in separate directories.

```bash
scripts/boot-inputs "${common[@]}" --windows-installer --uefi --output out/dual-desktop-arm64-checked \
  --iso out/dual-desktop-arm64/blasto-desktop-arm64.iso "${WINDOWS_DESKTOP_ARM64_SHA256:?}" \
  out/inventory-desktop-arm64
```

The command checks every ISO in this invocation against the dedicated installer. It requires the Windows target marker, the three Windows helpers and all 16 native paths, including `windows-action` for the guest CPU. Desktop also requires the correct launcher. See `images.<edition>-<cpu>.installer.target` in `summary.json` for the value `windows`. Either installer check may be combined with `--uefi`. Run the two installer checks separately.

This inspection reads the Linux setup files. It never runs the Windows wizard or opens a disk for installation. The wizard's ISO pairing, signature, [interruption test](../WINDOWS.md#reproduce-the-offline-vm-exercise) and startup of both operating systems still need their own checks.

### Comparing both installer types on 0.6.4-1

We tested both installers for each of the [four guest builds](https://github.com/blastoinc/os/commit/af5ff1974e43bc05a9a40cff7e5454da2641384b). The live setup files came from the same checkout. Each pair used one powered-off guest disk. The private Windows setup executable is separate from the Linux installer.

| Guest | Standard installer files | Dual-boot installer files | Native paths in dual-boot media | Debian startup files per ISO | Six-start VM test, s | Five-start power test, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Desktop ARM64 | 61 | 65 | 16 | 50 | 1,911.1 | — |
| Desktop x86-64 | 61 | 65 | 16 | 51 | 1,385.3 | — |
| Core ARM64 | 52 | 56 | 16 | 50 | 1,026.2 | 462.1 |
| Core x86-64 | 52 | 56 | 16 | 51 | 768.0 | 424.8 |

Both installer checks matched the right files, permissions and native CPU. The Windows target marker changed, four Windows files were added and Desktop used the dedicated launcher. Each ISO also passed the UEFI rebuild. The x86-64 Core check refused each ISO in the other mode. A mismatch produced no report.

The [private handoff checks](../WINDOWS.md#reproduce-the-offline-vm-exercise) used temporary QEMU disks. Each setup executable matched its ISO and refused a one-bit change in a copy. All four guests installed and restored a Btrfs checkpoint. Each Core build also refused existing data and recovered from a simulated interruption. Desktop did not run that separate power test. The timings include emulator startup and checks within each run.

**Real Windows startup remains unverified.** These 34 starts used a test NTFS volume and an independent EFI program in the Windows boot path. The results do not qualify a PC or authorize distribution.

### December 26 preview check

The [four private ISO previews](../RESULTS.md#private-previews-with-a-disk-check-indicator) and both CLI images used `blasto-hw` 0.6.1-1. All six inventories had package notices. The signed online check and offline replay produced identical files.

| Edition | amd64 Debian records | arm64 Debian records | What each column counts |
| --- | ---: | ---: | --- |
| Core | 326 | 325 | Installed Debian packages and two live boot inputs |
| Desktop | 692 | 690 | Installed Debian packages and two live boot inputs |
| CLI | 78 | 78 | Debian packages in the container |

All 2,189 Debian records matched, covering 1,268 distinct binary triples. The six additional local tool records were counted separately. There were no unresolved versions. The SHA-256 of `binary-matches.tsv` was `be381fbfc2d303b790e0ac9cc093f892668341f398a9f1885fa47913228429e8`.

The source review matched all 533 Debian source versions. A [separate archive verification](#preserve-debian-source-files) rechecked all 1,800 Debian source files and 2,551,734,616 bytes. The [local tool source archive](#rebuild-the-tools-with-rust-notices) matched the build inputs and both native package hashes. Keep all six builds private pending the [distribution review](../LICENSING.md).

#### Comparing the actual Debian package notices

A separate check compared the inventories with all 1,268 Debian binary archives. The build cache supplied 696 files. We downloaded the remaining 572 from Debian using the package paths from the same signed indexes. Their combined size was 889,219,892 bytes across both groups. Each file matched its signed size and SHA-256 before we read the package metadata and content. No package installation was needed.

For each inventory record we checked the package name, version, architecture and direct source. We then compared the SHA-256 of the saved copyright notice with the corresponding file inside the authenticated package. For a shared documentation directory, we followed its link to the package that provided the notice within the same inventory. All 2,131 direct references and 58 shared references matched. There were 460 distinct Debian notice files. This count excludes the local Blasto tools.

The [repeatable comparison](#compare-package-notices-with-debian-archives) checked the direct and linked source fields in the packages. Its report matched the independent comparison byte for byte. A second run using only cached packages produced the same report and summary. The SHA-256 of `archive-notices.tsv` was `a7cae7f306f9eb605e4a232c817dd833c7482c88a5eb5406896b4205805c0893`. Keep this separate from the metadata check and the final decision about distribution.

### Six local inventories

On December 25, 2026 UTC, both CPUs used `blasto-hw` 0.4.0-1. The updated Desktop builds included the setup browser dependencies. The online report and offline replay were byte-identical, including the metadata used to verify the indexes.

| Edition | amd64 source versions | arm64 source versions |
| --- | ---: | ---: |
| Core | 292 | 291 |
| Desktop | 531 | 530 |
| CLI | 121 | 120 |

Across these six inventories, 533 distinct Debian name and version pairs matched signed source indexes. One local pair requires the Blasto source. The 1,800 distinct archive paths total 2,551,734,616 bytes. The SHA-256 of `source-files.tsv` was `6b6a16ae8e649df54dc02e2c6391e4dcded18a7bdd9afae09d61e9fc27c31182`. This measurement covers index references. It does not demonstrate file availability, source completeness or permission to redistribute an image.

### Recheck after adding Common Apps

On December 25, 2026 UTC, the [four new ISO inventories](../RESULTS.md#private-previews-with-common-apps) and both CLI inventories used `blasto-hw` 0.5.0-1. The two Docker image archives and the combined OCI archive matched the CLI inventory checksums. The signed Debian index replay again found 533 Debian source versions and one local package version. The Debian file list matched the earlier one byte for byte. A full archive verification checked all 1,800 files and 2,551,734,616 bytes against that list.

The [guest source build](https://github.com/blastoinc/os/commit/59e60689be520bc14536c3c1443883e72fbc0a58) produced a 102,400-byte source tar with SHA-256 `d7330dbe9075512ba4dd8cc614aa70647f5d393eee796a9a9f20812659cf58b4`. Rebuilding from the archive matched 21 generated Rust files, 42 native programs and two Debian packages. The per-CPU native program and package checksums also matched the saved build inputs of both ISO editions.

This establishes the source file match for these local builds. Redistribution still requires [license review](../LICENSING.md), source delivery and release signing.

### Rebuild the Wi-Fi checker

The [0.6.0-1 guest tool revision](https://github.com/blastoinc/os/commit/25d4c62fa151b166a83b8a330c02f995059188c9) includes the [offline firmware checker](../docs/WIFI-FIRMWARE.md). Its 122,880-byte local source archive had SHA-256 `8e03a39bd6aeb6e0601db9a5e5e21df6a476edc3d2de2f64117939642c5fbeef`. On December 25, 2026 UTC, preparation and a second build from the archive each matched all 23 generated Rust files, 46 native programs and both Debian packages. No firmware package is part of this source archive. Treat any separately obtained non-free firmware as a distinct license decision.

### Rebuild the tools with Rust notices

The [0.6.1-1 source archive](https://github.com/blastoinc/os/commit/e092dbf236eb45bf61031886767379b5a3e460b7) was 133,120 bytes with SHA-256 `3a2ed86eb86b7e738987503458e524b7355f37813d3fb9f112c2ccc173f48e05`. Preparation and the independent build from that TAR each matched all 23 generated Rust files, 46 native programs and two Debian packages. The source scripts read [the upstream notices](../THIRD_PARTY_LICENSES.md#rust-standard-library-notices) from the pinned Rust 1.90.0 compiler at build time. Retain that compiler release with the build inputs.

Two new Core development VMs, amd64 and arm64, each booted offline after provisioning. We extracted the 13 notice files from the powered-down root filesystem and checked all 458,581 bytes against the package, the compiler checksums and the CLI inventory. These tests cover the local tools. Keep third-party sources, licensing and signing under separate review.


## Reproduce the Blasto guest tools

The Debian index review labels `blasto-hw` as local. Preserve its inputs separately from the upstream sources. In a trusted checkout, use an ordinary account and the [native toolchain](../BUILD.md#native-tools). Start with a fresh `out/` directory.

```sh
scripts/build-tools
scripts/guest-sources prepare
scripts/guest-sources verify
```

Both commands rebuild the guest tools in a new private directory using the committed Blasto files, packaging scripts and notices. The [source checker](guest_sources.py) compares each generated Rust file, both Debian packages and every native executable for amd64 and arm64 byte for byte with the original build. This includes the Common Apps and installer policies that ship outside the guest package. It also reads the control fields and checks both package versions and CPU labels.

- `prepare` creates `out/blasto-hw-sources.tar` without replacing existing files. Save the reported SHA-256 and Git revision with the package inventory.
- `verify` reconstructs the expected archive from the same trusted revision and compares every byte. It runs the build scripts from that checkout. It never runs files from the supplied archive.
- To reproduce the build independently, check the archive against the trusted digest, review the file list and extract it in an empty directory. Follow `blasto-hw-sources/SOURCE.txt`. Verify `SOURCES.sha256` before building and `REBUILD.sha256` afterwards.

A mismatch can indicate different compilers, linkers or host libraries. Record the build environment and investigate the first difference. Do not replace the expected hashes to make a comparison pass.

The archive contains committed build inputs and hashes. It excludes compiled programs, binary packages, compilers, guest images, user files and installation kits. The checker starts from the committed Blasto files. Each program needs a Rust file and an executable for each CPU in `REBUILD.sha256`. The imported `src/plan.blasto` library contributes to its caller. List any new library modules in `LIBRARIES` in [the checker](guest_sources.py). Keep separate archives for different revisions. Preserve the other OS sources, modifications, toolchain materials and license notices separately. A matching build cannot establish publisher identity or permission to distribute an image.

## Preserve Debian source files

Use the [source archive tool](source_archive.py) on Linux as the same unprivileged account that prepared the inventories. Supply the saved signed indexes and the same inventory directories for every run. The tool checks those inputs again, including expiration, and derives download locations from the signed records. A missing version stops collection. Use a private output directory on the same filesystem as the cache in `out/source-cache`.

For example, to collect the exact versions of eight Debian source packages used by the images, run these commands in Bash.

```bash
inputs=(out/inventory-{core,desktop}-{amd64,arm64} out/inventory-cli/{amd64,arm64})
packages=(--package grub2 --package linux --package busybox --package btrfs-progs
          --package hello --package apt --package lxqt-panel --package qtxdg-tools)
common=(--indexes out/source-review/indexes --archive out/boot-sources)
scripts/source-archive "${common[@]}" "${packages[@]}" --fetch "${inputs[@]}"
scripts/source-archive "${common[@]}" "${packages[@]}" --verify "${inputs[@]}"
(cd out/boot-sources && sha256sum --check --strict --quiet SHA256SUMS)
```

Each package selection includes **all** inventoried versions of that source name. Pass `--all` in place of the package flags to collect every indexed Debian source. Check the size in the source review summary first. A full set for the six inventories above needs about 2.55 GB, plus space for metadata and working files.

Collection checks the length and SHA-256 of every object, writes the exact selected records in `source-files.tsv` and saves a sorted `SHA256SUMS` with relative archive paths. Only a complete checked tree appears at the requested location. Use a new destination for each collection. A failed download may leave verified cache objects that the next attempt rechecks. The output and cache share files through hard links. Keep them read-only and make an independent verified copy for retention. Run `--verify` offline against the original inputs and flags to check the entire file set, including both manifests. The standalone checksum command checks only the listed files.

### Compare source descriptions

Add `--check-descriptions` to either archive command. For example, to check the eight-package archive again without a download, run the following command in the same shell.

```bash
scripts/source-archive "${common[@]}" "${packages[@]}" --verify --check-descriptions "${inputs[@]}"
```

The command first checks every selected file against the authenticated Debian indexes. It then compares each `.dsc` with its own set of index records. The source name, full version including any epoch, component names, lengths and SHA-256 values must agree. The legacy `Files` list must name the same components with the same lengths. The tool reads paths from the verified index. It never opens a path supplied by a description. Two revisions can share an upstream tarball.

This additional check covers Debian source formats 1.0, 3.0 (native) and 3.0 (quilt), with a 16 MiB limit per description. During collection, a disagreement stops the new archive from appearing. Cached objects can remain available for another run. During verification, the existing archive stays in place. Stop and check the matching signed index and source version before trying again.

The signed Debian indexes authenticate the description bytes. This check does not verify individual developer signatures, certify build reproducibility or grant redistribution rights.

### Local Debian archive checks

On December 25, 2026 UTC, all three local sets passed online collection, offline verification from the signed indexes and a separate checksum pass. Rebuilding the eight-package set entirely from cache also produced an identical directory.

| Inventory scope | Distinct Debian files | Total bytes |
| --- | ---: | ---: |
| Eight named packages above | 26 | 172,146,510 |
| Core and CLI on both CPUs | 909 | 886,873,339 |
| Core, Desktop and CLI on both CPUs | 1,800 | 2,551,734,616 |

For the six-inventory set, all 533 indexed source versions had files on disk. The file table was byte-identical to the [online report](#six-local-inventories). The SHA-256 of the resulting `SHA256SUMS` was `4d27d0de672f4846bfb1523c16b30333cc33a21723971ca26fbab2c4c7d177da`.

The files remain private. This set covers the indexed Debian inputs of these builds. Keep local source, modifications, build tools, notices and other required materials alongside the review evidence. Rebuild the inventory for a changed image or optional package set. Do not distribute an archive until its provenance, license terms and completeness have been reviewed.
