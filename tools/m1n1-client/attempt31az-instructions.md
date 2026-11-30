# 31AZ M1 handoff — offline review

Start with the [31AZ result](../../native/boot/attempt31az-offline-2026-11-30.md),
[Job 098](../../virtualization/jobs/098-j716c-omarchy-root/README.md) and your
[31AY review](../../native/boot/attempt31ay-m1-offline-2026-11-30.md). The review
scope is source, expected input identities and published offline evidence.

1. Check that the kernel, Aura, graphics package hashes, and required firmware
   still select the same J716c control. Confirm which desktop packages passed
   ALPM and that the VM evidence names those exact versions.
2. Review the offline recipe's input mounts, package signatures, removal of old
   keyboard/USB console wiring, and scope of the package-hook refusal. Check
   what the VM verifies and list any inputs absent from M1. No archive transfer
   is required for source review.
3. Audit the narrowest path from the documented, exact-board community result
   to our own RAM test: lab-local firmware identity, matching Aura USB transport,
   the per-unit DT/firmware binding, and an independent return path. Keep the
   two USB stages distinct. Record concrete gaps or disagreements with the
   existing [31AY plan](../../native/boot/attempt31ay-plan.md).
4. Return a short offline review in the shared repository. This handoff requests
   no reboot, server, install, firmware transition, policy change or native
   hardware experiment.

Keep the prior 31AY evidence and all consumed boot transactions intact.
