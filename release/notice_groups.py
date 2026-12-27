"""Summarize verified Debian notice references for a human redistribution review."""
from collections import defaultdict

import inventory as inv
from inventory import require

NOTICE = ("copyright_sha256\trecords\tarchives\tdirect_source_versions\timages"
          "\texample_image\texample_scope\texample_package")
SOURCE = ("source\tversion\tdirect_records\tlinked_records\tdirect_notices\timages"
          "\texample_image\texample_scope\texample_package\texample_field")


def table(header, rows):
    return ("\n".join([header, *("\t".join(map(str, row)) for row in rows)]) + "\n").encode()


def images(keys):
    return ",".join(sorted({key[0] for key in keys}))


def summarize(binaries, inputs, notice_count):
    """Count each image/scope/package once per role, even if both link fields refer to one version."""
    by_notice = defaultdict(list)
    direct, linked = defaultdict(set), defaultdict(dict)
    for key, (_, package, _) in sorted(binaries.entries.items()):
        if package.name == "blasto-hw":
            continue
        source = (package.source, package.source_version)
        archive = (package.name, package.version, package.arch)
        digest = binaries.notices[key][1]
        by_notice[digest].append((key, archive, source))
        direct[source].add(key)
        for field, name, version in sorted(package.linked):
            linked[name, version].setdefault(key, field)

    require(len(by_notice) == notice_count and
            sum(map(len, by_notice.values())) == inputs["binary_records"]["indexed"],
            "Incomplete notice groups")
    versions = direct.keys() | linked.keys()
    require(len(versions) == inputs["indexed"], "Incomplete source groups")

    notices = []
    for digest, items in by_notice.items():
        keys, archives, sources = zip(*items)
        notices.append((digest, len(items), len(set(archives)), len(set(sources)), images(keys), *keys[0]))
    # Start with the notices shared across the most images. Keep ties deterministic.
    notices.sort(key=lambda row: (-row[4].count(","), -row[1], row[0]))

    sources = []
    for version in sorted(versions, key=lambda v: (v in direct, v)):
        owners = direct.get(version, set())
        references = linked.get(version, {})
        example = min(owners or references)
        field = "source" if owners else references[example]
        hashes = {binaries.notices[k][1] for k in owners}
        sources.append((*version, len(owners), len(references), len(hashes),
                        images(owners | references.keys()), *example, field))

    return table(NOTICE, notices), table(SOURCE, sources), len(versions - direct.keys())


def write(candidate, binaries, inputs, notice_count):
    notices, sources, linked_only = summarize(binaries, inputs, notice_count)
    (candidate / "notice-groups.tsv").write_bytes(notices)
    (candidate / "source-groups.tsv").write_bytes(sources)
    return {"notice_groups_sha256": inv.sha(notices), "source_groups_sha256": inv.sha(sources),
            "source_versions": inputs["indexed"], "linked_only": linked_only}
