"""Use real OCI descriptors and in-memory layers for the archive decisions."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from container import archive


def check(target, scenario):
    other = {"amd64": "arm64", "arm64": "amd64"}[target]
    memory = io.BytesIO()
    with tarfile.open(fileobj=memory, mode="w") as output:
        def blob(kind, data, payload=None):
            digest = hashlib.sha256(data).hexdigest()
            info = tarfile.TarInfo("blobs/sha256/" + digest)
            stored = data if payload is None else payload
            info.size = len(stored)
            output.addfile(info, io.BytesIO(stored))
            return {"mediaType": kind, "digest": "sha256:" + digest, "size": len(data)}

        config = {"os": "linux", "architecture": other if scenario == 1 else target,
                  "config": {"User": "0" if scenario == 2 else "65534:65534"}}
        settings = blob(archive.CONFIG, json.dumps(config).encode())
        layer = bytes(10240)
        override = {3: layer[:-1], 4: b"x" + layer[1:]}.get(scenario)
        layers = [blob("application/vnd.oci.image.layer.v1.tar", layer, override)]
        manifest = {"mediaType": archive.MANIFEST, "schemaVersion": 2,
                    "config": settings, "layers": [] if scenario == 5 else layers}
        descriptor = blob(archive.MANIFEST, json.dumps(manifest).encode())
    memory.seek(0)
    with tarfile.open(fileobj=memory) as source:
        try:
            archive.inspect(source, descriptor, target)
        except ValueError as exc:
            for code, prefix in enumerate(("Invalid platform or user", "Bad OCI object size",
                                           "Digest mismatch", "Image has no root"), start=1):
                if str(exc).startswith(prefix):
                    return code
            raise
        return 0
