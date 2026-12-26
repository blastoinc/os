#!/usr/bin/env python3
"""Copy the Rust standard library notices from the pinned toolchain without altering them."""
import argparse
import hashlib
from pathlib import Path
import sys

# Same files in the official Rust 1.90.0 x86_64 and aarch64 GNU/Linux rustc archives.
# Keep these hashes independent of any toolchain, package or OCI layer being inspected.
FILES = {
    "COPYRIGHT-library.html": (360726, "025c0dd1236493fcd5b6386b68453852e6528722bd5f8dce5949e94d225e7a60"),
    "licenses/Apache-2.0.txt": (10280, "074e6e32c86a4c0ef8b3ed25b721ca23aca83df277cd88106ef7177c354615ff"),
    "licenses/BSD-2-Clause.txt": (1267, "f32fb3b417a194167cfad068223fc975ba96c5960513a10f66a3c28720aec1df"),
    "licenses/CC-BY-SA-4.0.txt": (20137, "23ee78c8bae49cf08ea2f0c84945c66b987ebe4520881fb51b3dad4fb43d07c2"),
    "licenses/GCC-exception-3.1.txt": (3320, "a3966c9410ef94a1efbfa9ec04e9c1994026a70623fbf0885ce36737bfba3b54"),
    "licenses/GPL-2.0-only.txt": (17642, "54b212ba1f97f6948fa5486239ab505dd820b02e50cbfd296b4062c8609a70af"),
    "licenses/GPL-3.0-or-later.txt": (34795, "05315fce6c35f79b8a35454828995fa26336f235895ac64557abc028f4ffcea2"),
    "licenses/ISC.txt": (730, "0ff61769b238634e042ab759dddfd104a8e69d091e3600ae3410e401a6164381"),
    "licenses/LLVM-exception.txt": (919, "e34c58338bd89d43e709e226610d8f32b3e3c47f4ad9a99a8dc1d4ac7842488e"),
    "licenses/MIT.txt": (1078, "b85dcd3e453d05982552c52b5fc9e0bdd6d23c6f8e844b984a88af32570b0cc0"),
    "licenses/NCSA.txt": (1676, "39cb0234065c92b9e6cee3830cbb52b1aa289aa8fe9ba2e66730fec5cf05c630"),
    "licenses/OFL-1.1.txt": (4016, "8eea8287e5876b539670cadb82e99f9a7afddec6f6730811be1daf25d2e9bcfd"),
    "licenses/Unicode-3.0.txt": (1995, "f5062c9a188d81dfe66b56db4182dcf9e4b17c0d9b0d311a8e20b3a1b075c443"),
}


def checked(folder, *, compiler=False):
    """Read only known, bounded regular files. No code in the supplied tree is run."""
    folder = Path(folder).absolute()
    if not folder.is_dir() or folder.resolve() != folder:
        raise ValueError("Expected a real Rust documentation directory")
    licenses = folder / "licenses"
    if not licenses.is_dir() or licenses.is_symlink():
        raise ValueError("Expected a real Rust licenses directory")
    if not compiler and {p.name for p in folder.iterdir()} != {"COPYRIGHT-library.html", "licenses"}:
        raise ValueError("Unexpected contents of the Rust notice directory")
    if {"licenses/" + p.name for p in licenses.iterdir()} != {p for p in FILES if p.startswith("licenses/")}:
        raise ValueError("Check the Rust 1.90.0 license file list")
    data = {}
    for name, (size, checksum) in FILES.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError("Missing or incomplete Rust notice " + name)
        with path.open("rb") as stream:
            content = stream.read(size + 1)
        if len(content) != size or hashlib.sha256(content).hexdigest() != checksum:
            raise ValueError("Unexpected Rust notice contents in " + name)
        data[name] = content
    return data


def copy(source, destination, *, compiler=False):
    # Work only inside a new directory in the private package or image staging area.
    data = checked(source, compiler=compiler)
    target = Path(destination).absolute()
    if not target.parent.is_dir() or target.parent.resolve() != target.parent:
        raise ValueError("Use a real parent directory for Rust notices")
    target.mkdir()
    (target / "licenses").mkdir()
    for directory in (target, target / "licenses"):
        directory.chmod(0o755)
    for name, content in data.items():
        path = target / name
        with path.open("xb") as output:
            output.write(content)
        path.chmod(0o644)
    checked(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("compiler", "copy", "verify"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if (args.action == "verify") != (args.destination is None):
        parser.error("Supply a destination only for compiler or copy")
    try:
        if args.action == "verify":
            checked(args.source)
        else:
            copy(args.source, args.destination, compiler=args.action == "compiler")
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Rust library notices could not be verified. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
