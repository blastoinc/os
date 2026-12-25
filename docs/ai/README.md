# Future AI features for Blasto OS

**Planned, waiting for the non-AI work to finish.** The [ordered checklist](../../PLAN.md#7-ordered-ai-checklist) tracks all 20 features. None is included in the OS today. The first priority is a dependable [Debian desktop and CLI](../../GOALS.md) with reliable installation, [Btrfs recovery](../../RECOVERY.md), signed updates and [tested VM downloads](../../DOWNLOADS.md). The OS must remain usable offline and without a Blasto account.

Complete [optional product setup and trial signup](../../PLAN.md#before-item-1--optional-product-setup) before item 1. The installer must offer direct choices without AI. Item 16 covers later project-specific recommendations.

## Required Blasto Core integration

Use [Stack Installer](https://github.com/blastoinc/stack-installer) to install AI service components on demand after explicit consent. Keep the installer, services and models off OS media. Follow the [product delivery requirements](../../APPS.md#delivery-requirements). Leave the offline OS usable if the person skips or cancels setup.

All 20 features must use Blasto Core (`blastoinc/core`) for AI requests. This applies to the terminal and desktop, including local or remote inference. Use Core’s supported interface and respect its permission, routing and spending decisions. Never fall back to a direct provider call.

For each feature, record the Core interface used and show the following in its PR.

| Test | Required result |
| --- | --- |
| Approved request | Only the reviewed inputs reach Core. The user can inspect the result before taking action. |
| User cancels before sending | No request leaves the OS. The original task remains available. |
| Core denies access | Explain the refusal and stop. Do not try another route. |
| Core is offline or unavailable | Leave the user's work intact and keep ordinary OS controls available. |

These requirements govern future implementation. Choosing optional products, signing up for a trial and using the base OS remain independent of AI.

## A possible first experience

A laptop fails to connect after an update. The user opens **Blasto System Report**, sees the local Wi-Fi checks and chooses **Ask Blasto**. A preview shows the precise findings that would go to Blasto Core. The user can remove details or cancel. If they continue, the answer distinguishes evidence from guesses and points to a local diagnostic or a recovery option. The user stays in control of any change.

## Everyday help

| # | Feature | What a person could do | How to test it |
| --- | --- | --- | --- |
| 1 | Ask Blasto | Ask what a system message means from the terminal or System Report. | Explain a failed service using the supplied evidence and identify missing facts. |
| 2 | Find my settings | Describe a change and open the appropriate LXQt settings panel. | Open display settings for “make text larger” and leave the scale unchanged. |
| 3 | Explain this command | Review a command’s effects, privileges and risks before running it. | Identify a file overwrite without executing the command. |
| 4 | Find my file | Search by description inside folders the user selects. | Find an allowed document and exclude results reached through links outside the selected folders. |
| 5 | Accessibility setup | Review suggestions for text size, contrast, keyboard and pointer settings. | Preview a change and restore the original settings on cancellation. |

## Hardware and performance

| # | Feature | What a person could do | How to test it |
| --- | --- | --- | --- |
| 6 | Wi-Fi doctor | Separate a disabled radio, missing firmware and a connection failure. | Show a hardware switch first when the radio is blocked. Keep internet access unverified until tested. |
| 7 | VM setup coach | Pick a suitable CPU, firmware and storage controller for a Mac or Windows VM. | Recommend arm64 for an Apple silicon guest and flag untested hypervisor versions. |
| 8 | Battery coach | Identify background activity that may explain higher power use. | Compare two measurements and withhold battery advice on a VM without battery data. |
| 9 | Slow boot report | See which services delayed the last boot. | Distinguish a dependency on the critical path from a long task running in parallel. |
| 10 | Disk space guide | Compare cache space, personal files, container layers and snapshots. | Account for shared Btrfs extents and avoid promising space that deleting a snapshot would not free. |

## Updates and recovery

| # | Feature | What a person could do | How to test it |
| --- | --- | --- | --- |
| 11 | Update preview | Read a summary of proposed package changes, free space and checkpoint readiness. | Report an insufficient metadata reserve before an upgrade and leave APT untouched. |
| 12 | Snapshot explorer | Compare system changes between two Btrfs checkpoints. | Identify a kernel or package change and explain why newer home files are outside the comparison. |
| 13 | Rescue assistant | Interpret a failed boot from live media and review possible recovery points. | Exclude a damaged checkpoint and require the normal restore confirmation. |
| 14 | Backup check | See what a system snapshot leaves unprotected. | Identify home, logs, container data, the EFI partition and loss of the entire disk as separate risks. |
| 15 | Support report | Prepare a short, redacted support summary for review. | Strip identifiers and private values from test logs and send nothing on cancellation. |

## Development and collaboration

| # | Feature | What a person could do | How to test it |
| --- | --- | --- | --- |
| 16 | Vibe setup | Get optional Blasto app recommendations for a project. | Explain dependencies and leave selection, installation and trial activation to the user and service. |
| 17 | Project setup | Identify Debian dependencies from an approved project folder. | Suggest packages from a manifest without running project scripts. |
| 18 | Docker doctor | Explain a container failure from selected logs. | Diagnose a port conflict without requesting privileged daemon access. |
| 19 | Build comparison | Understand why a build works on x86-64 and fails on ARM64. | Identify an architecture mismatch from two build reports and cite the relevant lines. |
| 20 | Core job routing | Compare eligible local and remote workers by privacy, cost and availability. | Respect project access and paid fallback settings. Leave a job unsubmitted when no route qualifies. |

## Boundaries for any future implementation

- Keep local checks and deterministic safety rules in the OS. Confirm the supported Core interface before implementing each feature.
- Show the exact destination and data before sending a request. Exclude secrets, full logs and unrelated files by default. Allow editing and cancellation.
- Treat AI output as advice. File changes, package operations, settings, job submission and rollback must use the regular controls and explicit confirmation. Never execute model-generated shell text automatically.
- Handle unavailable services, missing permissions and offline sessions without blocking sign-in, installation, updates or recovery.
- After all non-AI work is complete, start at 1 and follow the [checklist](../../PLAN.md#7-ordered-ai-checklist) through 20 without skipping or overlapping features. Give each feature a focused PR with its own [BlastoSpec](../../spec/README.md), failure cases, accessibility review and tests on both architectures.

This plan adds no service dependency or background process. Each entry still requires implementation and verification.
