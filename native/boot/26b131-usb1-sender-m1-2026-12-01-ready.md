# USB1 M1 sender ready — December 1, 2026

**Confirmed at human-report level:** the owner reports that M5's exact installed
readback passed every requested field: phase_verified, exact_usb1, Original Full,
Lab Permissive, Lab kernel CTRR Enabled and Macintosh HD saved as default. M1
has not received the raw readback or independently queried M5. This supersedes
the pending-readback status in the enrollment result; that historical result stays
unchanged. The owner already requests one recorded USB1 trial once ready.

**Measured offline on M1:** all 244 extracted proxyclient source members and the
full-readback sender match their private binding. The original sender SHA-256 is
cf7c6cf64aad2006a1f0fdd19b5c48f1d30bb8ecf62a47fa033cc4d0b786d268;
the reviewed full-readback rendering is
15128c7d6b5ba3ee9f7b101d42bdbb75228613d807545fe1e76e09425f1a27c7.
The retained 18,377,034-byte payload matches
313cffae2b60a913c6468b722063c1880a233dcd344b78bc75568c733e528f72.
All 234 Python files, including the rendered sender, compile as data. Existing
Python 3.9.6/construct 2.10.70/pyserial 3.5 and project LLVM tools are available;
no installation occurred. No upstream source was executed during preparation.

The new original supervisor passes six fake-only methods covering privacy and
long-line filtering, exact message size/order, fragmented messages, consumed
receipts, nonzero exits, descendant deadline termination and raw-output
suppression. Sixteen existing synthetic USB-identity methods also pass.
Default supervisor preflight passes without USB discovery or a port open.
The 23 closed enrollment evidence files remain byte-identical. Its copy server
stays stopped; consumed receipts are not reset.

The armed path waits on cached registry metadata, requires one primary CDC data
interface, then invokes the exact sender once with --raw --relocate --vector-only
--t6050-run-base. A 90-second outer process-group deadline includes discovery,
bootstrap, transfer and full readback; an overdue child and its compiler children
are killed. No resend/reconnect is scheduled. Device paths stay in memory;
stdout/stderr are discarded except fixed stage labels. Compilation scratch stays
under the workspace. No raw ADT, registry, port names, console text, identifiers,
proprietary bytes or media are published.

The matching first-stage [primary USB descriptors](https://github.com/cameroncooper/aura/blob/613799ecc8990ccdc04d54ad81ed44a583b9b79e/src/usb_dwc3_impl.inc)
confirm VID/PID 1209:316d, data interface 1/class 0a; a filename suffix is not
device identity. The [pinned sender](https://github.com/cameroncooper/aura/blob/77e769dc6ed1fd204119fa50f930eb1a56ce7861/proxyclient/tools/chainload.py)
checks the target/EL2/BootArgs/parked cores and inherited memory ranges. Its
existing setup also allocates/configures its heap and resets the PMU panic
counter before the board guard. This is not a purely read-only target operation.
No new power/security sequence is added by the supervisor.

The actual submitted image includes a live run-base patch and four appended zero
bytes. Full readback covers all 18,377,038 submitted bytes before the vector path.
A vector-call event is emitted before its request; only qualified sender exit 0
after full readback and that event records VECTOR_ACK_RETURNED. It does not query
the next image. None of these events alone proves Linux entry or SMP completion.

**Next:** after physical recording/cable/independent-timer readiness, arm the
one-shot sender before the owner's single Lab selection. Start the separate
120-second timer on that selection. Record Stage1, transfer/readback/vector and
actual J716C-26B131-USB1 Linux PID1 results separately. Stop on completion,
unexpected reboot, uncertain loss or the timer; no second selection/send.
Return to Macintosh HD/default afterward. Physical USB and native USB1 remain
**NOT RUN** at publication. The owner is still preparing Startup Options.

This is orchestration qualification, not a physical throughput/deadline result.
Producer VM replay results remain separately attributed. Linux/CPU/RAM results
and performance are unmeasured until the recorded physical trial.
