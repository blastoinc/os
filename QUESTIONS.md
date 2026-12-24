# Open project questions

These working assumptions allow development to continue. Record the answer and evidence here when a choice is settled.

| Question | Working choice | When to revisit |
| --- | --- | --- |
| Which physical machines should qualify first? | Start with a 64-bit Intel laptop, AMD desktop and ARM64 UEFI machine. Track Raspberry Pi 5 separately. | Before claiming hardware support, record exact models and firmware. |
| Which Ubuntu base should we support? | Prototype with Ubuntu 24.04 LTS (Noble). Use a maintained generic kernel on physical PCs. | Confirm the update window and driver coverage before beta. |
| How should the browser be delivered? | Measure Ubuntu's supported Firefox packaging including its runtime. | Before committing to desktop size targets. |
| How much of the system should Blasto own? | Put product decisions in Blasto. Keep the Linux kernel, drivers and existing package services. | Revisit when native APIs for device access and process control have been tested. |
| Which license covers our own code? | Leave the choice to the project owner. Upstream software retains its own terms. | Before external distribution or accepting contributions. |
| Who maintains security updates and receives reports? | Keep previews for testing only. | Publish a contact and support dates before a public release. |
| Should Core ship with remote login and Snap applications? | Omit the SSH server and Snap daemon from disposable local VMs. The first offline shutdown waited on snapd even without a Snap application in use. | Confirm before shipping a server profile or choosing a desktop browser. |
| What should trigger a low-space warning? | Display a warning under 512 MiB free on root or 128 MiB on boot. Never approve an update based only on these numbers. | Compare against actual download, unpack and initramfs sizes on both targets. |
| Should a VM be usable without a password? | Allow local console login only for the unprivileged preview user. No forwarded ports. | Require account setup before shipping persistent hardware images. |
| Which Windows hosts are required? | Prioritize Windows x86-64 with Workstation and Hyper-V Gen 2. Track Windows on ARM as unverified. | Confirm the user's Windows CPU and product versions for physical qualification. |
| What does Docker support include? | Start with the Engine, Compose and Buildx in an optional profile. Keep the default user outside the privileged docker group. | Evaluate rootless Docker, a published OCI base image and project templates after local container tests. |
| Which installer should handle disks? | Start with virtual disks. Share planning rules across the CLI and GUI and refuse to overwrite existing images. | Evaluate an established backend for partitioning, encryption and recovery on physical hardware. |
| How much disk space should setup request? | Preview 4 GiB for Core and 8 GiB for Desktop. Installed-size budgets exclude spare capacity for future updates. | Check real update and recovery space before publishing minimum requirements. |
| How should host VM products boot? | Start with architecture-specific UEFI ISO media. Verify removable storage and controllers before claiming compatibility. | Qualify VMware Fusion, Parallels Desktop, VMware Workstation and Hyper-V on their actual hosts. |
