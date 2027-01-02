"""Compare signed Blasto releases with the local installer catalog. Build host only."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import product_release as release


def check(arch, path, keyring, *, require_all=False):
    """Check only fixed publisher paths. Never request the catalog URL."""
    release.require(os.geteuid() != 0, "Use an unprivileged build account.")
    catalog = release.product_feed.Catalog.load(path, arch)
    release.require(not catalog.development, "Cannot qualify an unsigned development catalog.")
    apps = catalog.entries.keys() & release.PRODUCTS.keys()
    if require_all:
        release.require(apps == release.PRODUCTS.keys(), "The catalog must list all six Blasto products.")
    order = ["core", *sorted(apps - {"core"})]
    for name in order:
        release.require(re.fullmatch(release.VERSION, catalog.entries[name].version),
                        f"Expected a numbered release for {release.package_name(name)}.")

    # Use one independently supplied set of authorized certificates for the
    # whole comparison. The catalog cannot select keys or download locations.
    matched = {}
    with TemporaryDirectory() as tmp:
        trusted = Path(tmp) / "authorized.pgp"
        shutil.copyfile(release.regular(keyring), trusted)
        for name in order:
            expected = catalog.entries[name]
            try:
                pin = release.check(arch, name, expected.version, trusted)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise ValueError(f"Could not verify {release.package_name(name)} {expected.version} for {arch}.") from exc
            release.require(pin == expected, f"Catalog differs from the signed release of {release.package_name(name)}.")
            matched[name] = pin
    return matched


def report(matches):
    for name, pin in matches.items():
        print(release.package_name(name), pin.version, pin.arch, pin.size, "bytes", "SHA-256", pin.digest)
    print(f"Matched {len(matches)} of {len(release.PRODUCTS)} Blasto products on the build host.")
    print("No check of the delivery server, Debian libraries, guest installation or recovery.")
