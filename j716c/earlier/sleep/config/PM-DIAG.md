# Optional diagnostic kernel options for J716c sleep work

`pm-diag.config` is a merge fragment for a separate, instrumented kernel build.
It is not needed for `kmod/eyepmwd`, the persistent trace instance or ramoops,
which all work on the unmodified build 58 (and on the 58-dart1 variant, which
keeps every build 58 setting). Use it only if an instrumented variant is wanted
for a supervised suspend test.

Validated: merged onto the shipped build 58 configuration
(`/usr/lib/modules/7.3.0-1-58-ARCH/config`) in a scratch tree
(`build/k58-diag`), `olddefconfig` keeps all six lines and changes nothing else
that the fragment touches. (That scratch tree uses gcc, so it also shows the
unrelated gcc-versus-clang option differences listed in
`build/k58/config-delta.txt`; with the clang SDK only the fragment lines
differ.)

## What build 58 has today

| Option | build 58 | Effect today |
|---|---|---|
| `PM_DEBUG`, `PM_SLEEP_DEBUG` | y | `pm_test`, `pm_print_times`, `pm_debug_messages` available |
| `DPM_WATCHDOG` | not set | no kernel device-suspend watchdog |
| `PSTORE` | y | framework only; backend is `(null)` (`/sys/module/pstore/parameters/backend`) |
| `PSTORE_RAM` | m | ramoops not loaded; no `ramoops` reserved-memory node in the device tree |
| `PSTORE_CONSOLE`, `PSTORE_PMSG` | not set | ramoops can only keep oops/panic dumps |
| `EFI_VARS_PSTORE` | y, `EFI_VARS_PSTORE_DEFAULT_DISABLE=y` | inert: `efi_pstore.pstore_disable=Y` and there is no `/sys/firmware/efi` on this machine, so nothing can be written to EFI variables |
| `FUNCTION_TRACER` | not set | no function tracing; trace events, kprobes and persistent `trace_instance` buffers work |
| `systemd-pstore.service` | disabled | pstore records are not copied to disk automatically |

## The fragment, and whether each option is really off by default

| Option | Default after merge | How it is activated | Risk when active |
|---|---|---|---|
| `DPM_WATCHDOG=y` | off: `DPM_WATCHDOG_ENABLED` stays unset, so `dpm_watchdog_enabled` is false at boot | `pm.dpm_watchdog_enabled=1` on the command line, or `/sys/module/pm/parameters/dpm_watchdog_enabled` at run time (root) | a device `suspend`/`resume` callback that runs past 15 s gets a warning with its stack, past 60 s the kernel panics; with `panic=0` (the current command line) the machine then stays halted, so pair it with `kernel.panic=10` |
| `DPM_WATCHDOG_TIMEOUT=60`, `..._WARNING_TIMEOUT=15` | only used when enabled | also run-time sysctls `kernel.dpm_watchdog_timeout_secs` and `kernel.dpm_watchdog_warning_timeout_secs` | as above |
| `PSTORE_CONSOLE=y` | idle: needs a registered pstore backend; ramoops is a module and is never loaded by default | load ramoops with a region (`mem_name=` with a `reserve_mem=` label) and a non-zero `console_size` (ramoops' own default is 4 KiB once it is loaded) | copies console output into reserved RAM; the PM core suspends this console with all others, so it only covers the suspend window with `no_console_suspend` |
| `PSTORE_PMSG=y` | idle for the same reason | ramoops with `pmsg_size` > 0 creates `/dev/pmsg0` (root-writable) | user space can leave a marker that survives a warm reset |

The kernel DPM watchdog covers fewer phases than `kmod/eyepmwd` (no
`prepare`, `suspend_late`, `suspend_noirq`, their resume counterparts or
`complete`, and no stall between callbacks), but it needs no module.

## Privacy

Everything these options capture is kernel log or console text, plus device
and driver names, kept in reserved RAM across a warm reset:

* kernel messages can contain device serial numbers and USB product names,
  MAC addresses, Wi-Fi network names and BSSIDs from driver messages, file
  system labels and UUIDs, IP addresses, process names and paths;
* `/dev/pmsg0` holds whatever user space writes to it;
* the persistent trace instance holds the same kernel messages
  (`printk:console`) and device names;
* the `eyepmwd` record holds device and driver names, PIDs, timestamps, the
  kernel release and any note written to it.

Nothing leaves the machine. Records stay in RAM (`/sys/fs/pstore`, root-only)
until removed or overwritten; with `systemd-pstore.service` disabled they are
not copied to `/var/lib/systemd/pstore`. `tools/eyepm.py collect` copies them
into a root-owned directory chosen by the operator; treat that directory as
private, review it before sharing, and delete the pstore files afterwards
(`rm /sys/fs/pstore/*` frees the records).

## Rollback

Boot the unmodified kernel. Run-time settings (`dpm_watchdog_enabled`, ramoops,
trace events, `kernel.panic`) do not persist across a reboot.
