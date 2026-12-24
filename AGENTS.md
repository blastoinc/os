# Repository rules

## Pull requests and Codex review

Every change to this repository goes through a pull request, including documentation, build scripts and policy changes.

1. Start a focused branch from the latest `main`. Never push changes directly to `main` or rewrite shared history.
2. Run checks that exercise the changed behavior. Open a PR with the purpose, risks, tests, results and outstanding limitations. Keep generated disks, logs containing identifiers and credentials out of Git.
3. Request a Codex code review on the PR. Use `@codex review` when the GitHub integration is available. If hosted review is unavailable, obtain an independent Codex review of the same diff and post its findings on the PR. Record the reviewed commit SHA. A request alone is not a completed review.
4. Resolve findings before merging. If the branch changes, rerun relevant checks and obtain Codex review of the updated commit. Never claim approval on another reviewer's behalf.
5. Confirm that the latest commit was reviewed, required checks pass, the branch is mergeable, and no blocking feedback is outstanding. Merge via the PR and verify the resulting commit on `main`. If a gate cannot be met, keep the PR open and document the blocker.

## Verification

- For Blasto changes, test native builds and matching behavior on amd64 and arm64.
- For boot, installation or recovery changes, exercise disposable VM disks. Never use a physical disk for automated tests.
- Report what was actually tested. A QEMU result does not qualify a physical device or another hypervisor.
