# M1 handoff for the J716c RAM diagnostic

**Offline review only.** Keep both Macs running normally. This handoff does
not schedule an enrollment or restart.

1. Read the [post-stock J716c decision](../../native/boot/26b131-j716c-inline-next.md).
   Source for the stock result is your `3fde97e` report. The M5 owner’s
   post-return reader subsequently reported `OBSERVED / ABSENT` for the Lab’s
   custom selection. Check that the plan starts from that stock baseline.
2. Review the [pinned parser control](../../kernel/experiments/j716c-inline-offline/README.md)
   and the [DT projection](../../tools/j716c-ram-diagnostic-offline/README.md).
   Run `python3 -I -B tools/j716c-ram-diagnostic-offline/test_prepare_dt.py`
   from the checkout. The parser VM run uses retained M5 artifacts. On M1,
   record an unavailable image or VM as an evidence limit. Flag any runtime
   transport assumption, storage path, foreign DROM, or premature claim
   of Lab firmware identity. The final native fileset will be a later handoff.
3. Check the result categories for the future camera recording: no positive
   Aura evidence, exact Aura marker, Linux/PID 1, and final CPU/RAM summary.
   Use the existing camera procedure at the next authorized visit. For this
   review, use existing evidence of camera readability and note what remains
   uncertain. Keep all footage and machine-specific data private.
4. Review the separate paths for a one-time Macintosh HD return and recovery
   of the named stock Lab. Keep boot021 marked unqualified on the refreshed
   firmware. No server, camera recording, cable/proxy action, Recovery or
   system settings are needed for this review.
