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
