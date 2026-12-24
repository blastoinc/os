# Build a development preview

Use a Linux x86-64 host. Run the build as an ordinary user. Products go to `out/`. The reference host uses Debian 13 with gcc, gcc-aarch64-linux-gnu, libc6-dev-arm64-cross, binutils, dpkg-dev, Python 3, curl, xz-utils and qemu-user. On Ubuntu, install qemu-user or qemu-user-static with a matching command name.

## Native tools

Install [Rust](https://rustup.rs/) and [Blasto 0.7.0](https://github.com/blastoinc/blasto/releases/tag/v0.7.0). The Linux x64 release archive used here has SHA-256 `1ca8a7a9afa05469fb8f91125fc58b3922b23da6edd5c425700b66d4c4ebaa59`. From the repository root run these commands.

```sh
rustup toolchain install 1.90.0 --profile minimal --target aarch64-unknown-linux-gnu
export RUSTUP_TOOLCHAIN=1.90.0
scripts/build-tools
python3 tests/check-tools.py
```

Blasto emits Rust for both targets. The build uses rustc with explicit GNU linkers because the default linker on the build host targets x86-64. On a standard Debian install no sysroot override is needed. For an unpacked cross compiler set `ARM_SYSROOT` to its root and `QEMU_LD_PREFIX` to the target library prefix.

Run `BLASTO_ADVISER="$PWD/out/adviser-amd64" scripts/blasto-hw` to inspect local Wi-Fi interfaces without installing a package. The collector reads sysfs, including per-radio hard blocks when available. It never initiates a scan, guesses at missing firmware or changes the system.

The binary takes four observations for **one** adapter in this order.

| Field | Valid inputs |
| --- | --- |
| Interface | present, absent, unknown |
| Radio switch | open, blocked, unknown |
| Scan | passed, failed, untested |
| Required firmware | unknown, missing, verified-usb |

Try the fixture `out/adviser-amd64 present open failed unknown`. The final field is a simulation input for now. Only use `verified-usb` when the required file is missing and a verified copy of the matching Ubuntu linux-firmware package contains it. The live collector always supplies `untested unknown` for the last two fields. The CLI never installs firmware.

## Resource report

Run `blasto-status` in the guest. The Blasto budget tool compares one sample against the [Core and Desktop targets](GOALS.md). It computes used memory from MemTotal minus MemAvailable and adds the used space on the root, boot and EFI mounts. It assumes the VM's standard partition layout. A browser session or early boot can affect the result. This command alone cannot establish a benchmark.
