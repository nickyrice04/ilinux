# Job 113: ilinux-speaker-parity's isolated render

Checks `tools/usb1-omarchy/speaker/parity/ilinux-speaker-parity`. It runs in the network-isolated
ARM64 build VM, inside the kit v9 root, as the desktop account. The tool starts its own PipeWire
1.6.11 and a WirePlumber with every device monitor off, as it will on the Mac.

```bash
python3 -I -B virtualization/jobs/113-j716c-speaker-parity/run-host.py j716c-parity-vm-<n>
```

The real voicing plugin needs this Mac's published parameters, which the VM lacks. The module is
therefore a stand-in in the vendor module's shape:
- builtin gains, a different one per lane (1, 1/2 … 1/32);
- the volume on the left-path lanes, through `capture.volumes`, cubic, as in the vendor's module.

Each case's six lanes must come out at the input's level times the lane's gain, times the volume on
the left-path lanes. That checks the lane order, the links, the `wpctl` volume mapping and the
recording at once.

- Run 1: failed. With no session manager, no adapter ports appear, so the tool now brings its own
  WirePlumber with every device monitor off.
- Run 2, December 11, 2026: 13 of 13, every lane exact to 0.000 dB.
