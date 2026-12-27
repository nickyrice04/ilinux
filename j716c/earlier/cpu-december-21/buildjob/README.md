# Compile while working on the J716c

Use this optional prefix for a trusted build when saving energy and leaving room for editing matter more than finishing as soon as possible. It gives just the command and its descendants CPUs **0–11** and nice **10**. Omit the prefix on your next invocation to use the ordinary policy. The command stays attached to this terminal and reports the build’s completion status.

The [paired kernel compilation study](../README.md#compiling-while-editing) compared 12-worker builds at the same nice level. Relative to allowing all 18 CPUs, this placement used **7.93% less system energy** over matched windows and took **12.72% longer** to finish. Six foreground syntax checks run in sequence during each build took 3.07% less total time. Those observations are specific to that workload. They say little about a single-threaded link or a build limited by RAM.

## Run one build

The `--` separator is required. A preview prints the exact argument vector, working directory, existing priority and proposed CPU placement as JSON. It checks the machine without starting the tool, looking up the executable or inspecting a project. A preview can include sensitive arguments.

```sh
eyelinux-build --dry-run -- cmake --build build --parallel 12
eyelinux-build -- make -j12
eyelinux-build -- ninja -C build -j12
eyelinux-build -- cmake --build build --parallel 12
eyelinux-build -- cargo build --jobs 12
eyelinux-build -- ./my-build-script 'name with spaces' '$literal'
```

Choose the line for your build system. The **12 workers are explicit**. The launcher does not insert job flags, change build variables or cap the number of processes. Use fewer jobs if memory is tight. The shell handles your original quoting and expansion once. The launcher passes the resulting arguments directly to the executable. Use an executable file with a valid interpreter line for scripts. Shell aliases and functions are local to the shell.

Use [Make’s existing jobserver](https://www.gnu.org/s/make/manual/make.pdf#page=166) for recursive builds. Normally put the prefix only on the outermost invocation and keep the existing `$(MAKE)` recipe. If a recursive recipe needs the prefix, use a recipe line such as `+eyelinux-build -- $(MAKE) -C subproject` with its usual leading tab. Omit a new `-j`. The launcher retains inherited file descriptors and `MAKEFLAGS`. It cannot recover descriptors a parent already closed. [Ninja 1.13](https://ninja-build.org/manual.html) can join a GNU Make FIFO jobserver on Linux when called without an explicit job count. The [CMake](https://cmake.org/cmake/help/latest/manual/cmake.1.html#build-a-project) and [Cargo](https://doc.rust-lang.org/cargo/commands/cargo-build.html#miscellaneous-options) examples above are top-level invocations.

## What changes

The [launcher](eyelinux-build) checks the board ID, online and present CPUs, three six-core clusters, core numbering and relative CPU capacities. This machine reported capacities 754, 754 and 1024 for clusters 0, 1 and 2. The first two clusters must already be available in the calling thread’s [affinity](https://man7.org/linux/man-pages/man2/sched_setaffinity.2.html). A restricted parent that excludes any target CPU gets a refusal. An existing [nice value](https://man7.org/linux/man-pages/man2/getpriority.2.html) above 10 is preserved. Neither setting is applied during preview.

The command replaces the launcher in place. It retains the terminal, directory and standard streams. Signals and exit status come directly from the launched process. The launcher itself returns 2 for syntax errors, 125 for a profile or account mismatch, 126 for a failed execution and 127 for a missing program or interpreter. No root access, daemon, CPU weight, firmware, governor or other persistent tuning is involved. The existing `eyelinux-background` command remains separate. Tools can change their own settings, and work handed off to an existing daemon need not inherit this profile.

Under `LANG=C`, [Python startup](https://docs.python.org/3/using/cmdline.html#envvar-PYTHONCOERCECLOCALE) introduced `LC_CTYPE=C.UTF-8` even in isolated mode. When coercion is possible, the launcher restores the original `LC_CTYPE` value or its absence from [its own initial environment](https://man7.org/linux/man-pages/man5/proc_pid_environ.5.html). It reads no other process’s environment and records no values. A system that restricts access to `/proc/self/environ` may require using the original command.

## Install or remove

From `~/Projects/eyelinux/summit/cpu/buildjob`, run these as the desktop user. You can also preview directly with `./eyelinux-build --dry-run -- make -j12` before installation.

```sh
python3 -IBS manage.py status
python3 -IBS manage.py install
python3 -IBS manage.py verify
```

To remove the command, run `python3 -IBS manage.py undo`. [The installer](manage.py) writes only `~/.local/bin/eyelinux-build`, mode 0700, with a private ownership marker in its extended attributes. It requires the existing, owner-controlled `~/.local/bin` and a filesystem supporting user attributes. It refuses unrelated commands, symlinks, extra hard links, missing markers and altered files. Keep this installer for rollback before updating the launcher. If a backup restores the script without its original marker or inode, review that file manually. Only the desktop account should control this directory.

## Rehearse without installing

From this directory on the J716c, use a terminal with normal process priority and all 18 CPUs available.

```sh
nice -n 8 python3 -IBS check.py
```

The [test](check.py) uses a private home and project in tmpfs. Each generated build has one C object to compile. Advertising 12 job slots checks argument and jobserver handling while the fixture stays small. Running the test harness at nice 8 exercises the launcher's change to nice 10. A second probe starts at nice 18 and must keep that value.

All six sections [passed on this machine](check-final.txt). GNU Make 4.4.1 completed nested builds through both pipe and FIFO jobservers without warnings. CMake 4.5.1 and Ninja 1.13.2 produced byte-identical objects to Make. Cargo was absent from the test PATH, so the Cargo check covered its preview arguments only. These are functional checks. The timing and energy numbers above come from the earlier placement study.

The checks compare the complete synthetic environment against a direct launch for four locale cases. They also check literal arguments, process identity, working directory, status 37, negative status conversion to 249, SIGTERM and SIGPIPE, restricted affinity, owner-only installation, collision refusal and empty-directory rollback. The reviewed launcher SHA256 is `7f0588841cc709e592e06e600d416001cc5d52a81777bafbb96ba6117db42a6c`.
