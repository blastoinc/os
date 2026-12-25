"""Assemble two local Docker saves into an OCI image layout for offline use."""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile

INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"


def fail(message):
    raise ValueError(message)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def write_file(archive, name, value):
    data = encode(value)
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def read_blob(archive, descriptor):
    digest = descriptor["digest"]
    if not re.fullmatch("sha256:[0-9a-f]{64}", digest):
        fail("Unsupported OCI digest")
    name = "blobs/" + digest.replace(":", "/")
    info = archive.getmember(name)
    if not info.isfile() or info.size != descriptor["size"]:
        fail(f"Bad OCI object size or type for {name}")
    with archive.extractfile(info) as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != "sha256:" + checksum:
        fail(f"Digest mismatch for {name}")
    return name


def as_json(archive, descriptor):
    return json.load(archive.extractfile(read_blob(archive, descriptor)))


def inspect(archive, descriptor, arch):
    if descriptor["mediaType"] != MANIFEST:
        fail("Expected one OCI image manifest per target")
    manifest = as_json(archive, descriptor)
    if manifest["schemaVersion"] != 2 or manifest["config"]["mediaType"] != CONFIG:
        fail("Unsupported OCI configuration")
    config = as_json(archive, manifest["config"])
    if (config["os"], config["architecture"], config["config"]["User"]) != ("linux", arch, "65534:65534"):
        fail(f"Invalid platform or user for {arch}")
    if not manifest["layers"]:
        fail("Image has no root filesystem")
    for layer in manifest["layers"]:
        read_blob(archive, layer)
    return [descriptor, manifest["config"], *manifest["layers"]]


def index(archive):
    if json.load(archive.extractfile("oci-layout")) != {"imageLayoutVersion": "1.0.0"}:
        fail("Expected an OCI image layout. Use Docker Engine 29 or newer.")
    data = json.load(archive.extractfile("index.json"))
    if data["schemaVersion"] != 2 or data["mediaType"] != INDEX:
        fail("Unsupported image index")
    return data["manifests"]


def combine(folder):
    target = folder / "blasto-cli.oci.tar"
    manifests = []
    seen = set()
    with tarfile.open(target, "x") as output:
        write_file(output, "oci-layout", {"imageLayoutVersion": "1.0.0"})
        for arch in ("amd64", "arm64"):
            with tarfile.open(folder / f"blasto-cli-{arch}.docker.tar", "r:") as source:
                descriptor, = index(source)
                for item in inspect(source, descriptor, arch):
                    name = "blobs/" + item["digest"].replace(":", "/")
                    if name in seen:
                        continue
                    seen.add(name)
                    info = tarfile.TarInfo(name)
                    info.size = item["size"]
                    with source.extractfile(name) as data:
                        output.addfile(info, data)
                manifests.append({"mediaType": MANIFEST, "size": descriptor["size"],
                                  "digest": descriptor["digest"],
                                  "platform": {"os": "linux", "architecture": arch}})
        # One tagged multi-platform image. Two unrelated top-level descriptors
        # make a reader ask for a name before it can select the CPU.
        platforms = {"schemaVersion": 2, "mediaType": INDEX, "manifests": manifests}
        data = encode(platforms)
        digest = hashlib.sha256(data).hexdigest()
        write_file(output, "blobs/sha256/" + digest, platforms)
        entry = {"mediaType": INDEX, "size": len(data), "digest": "sha256:" + digest,
                 "annotations": {"org.opencontainers.image.ref.name": "blasto-cli"}}
        write_file(output, "index.json", {"schemaVersion": 2, "mediaType": INDEX, "manifests": [entry]})
    with tarfile.open(target, "r:") as archive:
        ref, = index(archive)
        entries = as_json(archive, ref)["manifests"]
        for item, arch in zip(entries, ("amd64", "arm64"), strict=True):
            if item["platform"] != {"architecture": arch, "os": "linux"}:
                fail("Incorrect image index platform")
            inspect(archive, item, arch)
            print(arch, item["digest"])


if __name__ == "__main__":
    combine(Path(sys.argv[1]))
