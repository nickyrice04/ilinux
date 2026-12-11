# Job 109: the boot-logs collector in the kit v9 root, with a real journal and a FAT EFI partition

Runs `tools/usb1-omarchy/ssd/diag/ilinux-boot-logs` in the network-isolated ARM64 build VM. It runs
inside the kit v9 root, on that root's own bash, journalctl, pacman, sed and gzip. The environment:
- the VM's own journal, which holds several starts, bound into the root;
- the EFI partition, which is the VM's second disk: a blank 512 MiB file, formatted FAT32 with
  4 KiB sectors like the Mac's.

```bash
python3 -I -B virtualization/jobs/109-j716c-boot-logs/run-host.py j716c-boot-logs-vm-<n>
```

**Why it exists:** on December 11 the first v10 trial start was sluggish and crashed, and the v9
start after it was very slow. Their logs are on the Linux disk, which macOS can't read. The
collector puts them on the EFI partition, where `stage-from-macos --logs` copies them.

**What it checks.** Exit 0 means:
- the collector exits 0 and copies its folder to `ilinux-logs/<UTC>-boots/`;
- the folder holds every expected file: per start, the kernel log, the warnings and the whole
  journal, for three starts; and once, the timing, the packages, pacman's log, the GPU and display
  drivers, the load, the hardware report and the Claude app's graphics lines;
- the summary names the kernel of all three starts;
- no saved file holds a UUID, MAC address, e-mail address or 32-hex ID. A test line with an
  address and an ID comes out blanked;
- the root gains only the copy in the account's home;
- the FAT checks clean afterwards.

Outputs go to `build/j716c-boot-logs-vm-<n>/job/out/`.

## Runs

| Run | Result |
|---|---|
| 1 | Collector fine. The test wrongly expected the hardware report, which comes with the v9.1 update and isn't in the kit root. The timing line picked up the user manager's startup line. |
| 2 | Passed. The hardware report is optional, and the timing line now takes the system's own startup line. These VM starts never log one, because the job runs before startup finishes. |
