# RAM1 paired Recovery observation on J716c

This is one read-only Recovery visit with the private RAM1 candidate already on Lab Data. M1’s v2 run reached both expected policy modes and stopped at the combined pairing/reference check. It never reached the staged-image hash or Apple enrollment. The owner’s subsequent authenticated desktop read verified Macintosh HD Full, Lab Reduced and an absent Lab custom reference. Lab CTRR was unknown. Independently, M5 identified the running desktop as Macintosh HD and the saved Startup Disk as iLinux Boot Lab. They were checked after the v2 visit. [M1 v2 result](../../native/boot/26b131-j716c-ram1-v2-recovery-m1-2026-11-30-result.md)

## Why spend a startup on this

On the 26B131 Lab system, REA/Ghidra in the isolated Linux VM identified the OS type and current-pairing fields in the arm64e policy formatter at 0x100002d68. Inspection of the Mach-O instructions independently confirmed that the OS-type label is padded before its colon and the OS-type text comes from the boot-policy library. Pairing integrity is a separate field. The old shell guard requires the colon immediately after OS Type. An offline fixture with the padded label, a paired target and an absent custom reference reproduces the refusal. The Lab system executable is a reference for Recovery. The text actually emitted in the previous Recovery session was never captured.

The observation compares exact v2 predicates with the named, whitespace-trimmed fields for this boot. It prints the read-only classifications for both targets, the Lab’s legacy environment/pairing/reference predicates, and checks staged RAM1 ownership, size, digest and final target binding. No enrollment command exists in the observer. Its reviewed script is 12,159 bytes with SHA-256 344c93349bbeeb07d3bf5507eaf130a053c4add2c409b96a7893a3229d8fb3e3.

## M1 short copy page

Pull main. Serve only the new [single-line observation command](../ram1-enrollment/ram1-pairing-command.txt) at a short local address using the same restricted copy-page server as the prior visit. Use a fresh session and verify the served text against the file. Give the owner the short address before shutdown. Keep recording off. The command downloads the immutable observer over HTTPS, verifies its SHA-256 with Recovery’s sha256, checks Bash syntax and runs it once with the observation argument. Keep both the old enrollment page and the private candidate off this server.

## M5 steps

1. Once the copy page is available, shut down. From power-off hold the power button until Startup Options, then choose **Options → Continue**. If asked to select a system, choose **iLinux Boot Lab**. The saved default already pointed to the Lab at handoff. If it has since changed, check the selection before shutdown. This visit uses the existing security settings.
2. Open the short address in Recovery’s browser and copy the single line. Close the browser, open **Utilities → Terminal** and paste once. Keep authentication in the system UI. Report the lines beginning with ORIGINAL, LAB and RAM1, or the exact stop message. The observation has no Apple writer prompt.
3. M1 can interpret the result while M5 is still in Recovery. A uniquely paired Lab, recognized one-true-Recovery environment, absent reference, exact image and a failed legacy environment check establish a reproducible parser fix to review. An explicitly unpaired Lab calls for checking Recovery selection. A present reference, ambiguous identifiers, conflicting rows or any other failure calls for read-only diagnosis. No result from this script authorizes enrollment or a Linux startup.
4. To finish the visit, choose **Macintosh HD** as Startup Disk in Recovery and return to it. Verify the saved default separately from reaching the desktop. M1 should close the temporary server and report the classified result, exact image result and return state.

The community report for the 16-inch M5 Max points to the kernel branch ewb/j716c-daily. This is relevant evidence on the same board. The local obstacle here occurs before Aura or that kernel can execute. Keep the matched build for the first native CPU/RAM test. [J716c owner report](https://github.com/betizzel/omarchy-m5/issues/12)
