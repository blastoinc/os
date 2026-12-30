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

## BlastoSpec is required

1. Split work into focused PRs and [BlastoSpec files](spec/README.md) by behavior. Every PR must list the affected operations. For changes that leave behavior unchanged, explain why the current examples still apply.
2. Add or update the matching `spec/*.blastospec` in the same PR as a behavior change. Cover ordinary use, boundary values and failures. Keep operation IDs stable for compatible changes and increment the revision when a decision changes. Record unresolved decisions in [QUESTIONS.md](QUESTIONS.md).
3. Run `scripts/check` before merge. It rebuilds the native programs, runs the cross-architecture tests and checks measured reports against the specs. A valid file, a skipped example or a report made from expected answers cannot establish a pass.
4. Register new operations with a trusted runner. Keep the command and target selection outside the spec. For boot, install, rollback and distribution behavior also run the relevant end-to-end tests. A matching policy example alone cannot qualify an image.
5. Include the tested revision, target results and any changed decisions in the PR. Have Codex review the latest specs, implementation and runner together before merge. Never change a saved answer just to make a failing implementation pass.

## Product delivery

Keep Blasto products, Core services, Stack Installer and AI components out of every OS image. Allow offline base setup and link-only choices. Require Blasto Core whenever any product is installed. Use [Stack Installer](https://github.com/blastoinc/stack-installer) on demand for AI component installation. Verify publisher, architecture and integrity for distribution. Until signed product packages are available, a [private development build](APPS.md#unsigned-development-only) may use explicit, independently reviewed checksums over HTTPS. Show a prominent unsigned warning in both installers, require separate development approval before downloading anything, repeat the warning during service setup and preserve offline skip. Never fall back to this mode on a signature error. Let users pick desktop apps individually. Show the full service stack and ask for separate consent before running Stack Installer. Wait for success before installing the selected clients. Every Blasto product is free. Never add a license key, trial, signup or billing step to setup.

## Order of work

Finish and verify all non-AI scope before starting the [AI checklist](PLAN.md#7-ordered-ai-checklist). Then implement all 20 in numerical order, one feature at a time. Confirm the current feature has passed its tests and Codex review and has merged into `main` before starting its successor.

## Required integration for AI features

All 20 [AI features](docs/ai/README.md#required-blasto-core-integration) must use Blasto Core (`blastoinc/core`). Route every AI request through its supported interface. Do not call a model provider directly or bypass Core when access is denied or the service is unavailable.

For each AI PR, identify the checklist item and Core interface used. Include BlastoSpec and test evidence for success, cancellation, denied access and an unavailable Core service. Confirm the ordinary OS workflow still works offline. Keep credentials, private implementation details and user data out of the PR.
