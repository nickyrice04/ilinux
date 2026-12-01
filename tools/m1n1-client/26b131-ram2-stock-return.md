# M1 handoff for the stock Lab return before RAM2

M1 passed RAM2 at 654e413. The reviewed source, writer and one-paste command are the versions for this attempt. The candidate and readback helper on M5 still match the reviewed hashes, and the mounted Lab system reports 26B131. RAM1 remains the last observed enrolled object. [M1 review](../../native/boot/26b131-ram2-m1-offline-2026-12-01.md)

## During the M5 stock return

M1 stays running. While M5 shuts down or is in Recovery, M1 can prepare the [reviewed RAM2 one-paste text](../ram2-enrollment/recovery-command.txt) for the later enrollment visit and prepare the timer and camera framing for the later Linux test. Leave recording off during authentication. Use the completed review; a second PASS or page-readiness push is unnecessary for this stock visit. If a future review is still running, it can overlap owner-approved work independent of the artifact. Its result must be available before installing or executing the new artifact.

1. With **iLinux Boot Lab** temporarily selected in Startup Disk, shut down M5. Hold its power button until startup options appear. Choose **Options → Continue**. If asked, select **iLinux Boot Lab** and authenticate locally. This visit needs only Apple's GUI. [Apple boot modes](https://support.apple.com/guide/security/boot-modes-sec10869885b/web)
2. In **Utilities → Startup Security Utility**, select **iLinux Boot Lab → Security Policy → Full Security** and confirm. If only Macintosh HD is offered, the target is unclear, or Apple reports an error, stop there, record the wording and return to Macintosh HD. Keep its policy at Full. [Previously observed stock return on this machine](../../native/boot/26b131-stock-lab-recovery-m1-2026-11-30.md)
3. After the Lab change succeeds, restart into **iLinux Boot Lab** once. If startup options appear, select the Lab and Continue. At its macOS desktop run the following two lines together. Report the two output values; the expected pair is **iLinux Boot Lab** and **26B131**.

   ~~~sh
   /usr/sbin/diskutil info -plist / | /usr/bin/plutil -extract VolumeName raw -o - -
   /usr/bin/sw_vers -buildVersion
   ~~~

4. From the signed Lab desktop select **Macintosh HD** in **System Settings → General → Startup Disk** and restart into it. Confirm it as the saved default. If the Lab fails to start, return to Macintosh HD via startup options and keep RAM2 on hold. Capture the first error only. Send both stock observations and the return outcome together. No Linux observation or custom enrollment belongs to this restart.

## Combine the work on subsequent visits

The installed RAM1 produced five Aura entry screens and an Apple startup-failure warning. One successful signed Lab startup on this occasion establishes that the fallback still boots. Enrolling RAM2 during the first Recovery visit would remove the opportunity to make that observation.

On the following **Macintosh HD** desktop, the reviewed RAM2 stager already checks Full on both installations and absence of the Lab custom reference before copying. On approval for RAM2 staging, run it once from the M5 repo root. Its successful result supplies the stock-policy check and verifies the staged bytes. If the work ends after stock restoration, use the read-only stock verifier instead. [Reviewed staging source](../../tools/ram1-enrollment/stage_candidate.py) · [RAM2 tool rendering](../ram2-enrollment/prepare.py)

~~~sh
sudo /usr/bin/python3 -I -B build/ram2-enrollment-m5-v1/stage_candidate.py --stage
~~~

After successful staging and release for RAM2, use **one** visit to the Lab's paired Recovery to select Lab Reduced and run the reviewed RAM2 one-paste enrollment. Use the following Macintosh HD login to restore/check the saved default and read back the exact enrolled RAM2. These two operations fit in the same login. The exact readback distinguishes the new image from the old image of identical length. The known-good result requires Original Full, Lab Permissive with CTRR Enabled, and exact RAM2. One filmed native boot follows a successful readback and release. The first unexpected reboot ends that test. [RAM2 checkpoint table](26b131-ram2-review.md#interpret-a-future-single-observation)

The current stager binds the running root to Macintosh HD. Moving its checks to the stock Lab desktop could save a startup in a later iteration; that would require validating the running Lab snapshot, the separately mounted Original, and the source file from that environment. The present plan uses the tested stager.
