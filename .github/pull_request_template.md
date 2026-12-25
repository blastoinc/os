## Purpose

Describe the change and its scope.

## Verification

List commands, results and tested architectures. Identify any untested cases.

For AI features, identify the numbered checklist item and the `blastoinc/core` interface used. Include evidence for an approved request, cancellation before sending, denied access and offline operation.

## Risks and recovery

Describe data, boot and compatibility risks and how to undo this change.

## Before merge

- [ ] Codex reviewed the latest commit. Link the review or record findings and the commit SHA in the PR.
- [ ] Findings are resolved and relevant checks passed.
- [ ] Required repository checks pass and the PR is mergeable.

## BlastoSpec

- [ ] List the affected `.blastospec` files, operation IDs and revisions, or explain why behavior is unchanged.
- [ ] Record `scripts/check` results on both architectures, including measured examples and any changed decisions.
- [ ] Link or summarize the separate VM or release tests when relevant.
