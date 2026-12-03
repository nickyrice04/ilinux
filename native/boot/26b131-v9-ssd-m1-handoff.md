# Kit v9 with the SSD install: M1 review, then one test sitting, December 3, 2026

**For M1.** Review everything below offline first. Then run the sitting in the order given, with
the owner's approval at each boot, at the install and at the Recovery visit.

**State.** The internal SSD has its Linux partitions: 2 GiB EFI and 1.5 TB Linux, made by macOS's
own tool with the owner's approval. Nothing has been written to them, and the Lab's boot object,
its policy and Recovery are unchanged. Everything new was built and tested offline on the M5,
including a VM install on a 2 TB replica of this disk and a boot from it. None of it has run on
the Mac.

The sitting covers:
- every kit v9 test (power, fans, notch, headphones, camera, keyboard light, HDMI, GPU, Wi-Fi,
  speakers, thermal);
- the SSD install;
- the first boot of the installed system;
- the SSD's speed against macOS;
- the new Stage 1.

Background: [kit v9](26b131-usb1-omarchy-kit-v9.md) and the
[SSD install plan](../storage/j716c-ssd-install-plan.md), whose "Test sitting" section this note
expands.

## 1. Pull and files

Pull main at `1e6f3c2` or later. Copy the hand-over folder `usb1-omarchy-m1-v9` into
`build/usb1-omarchy-m1/` and check it against its `SHA256SUMS`. The SSD kit there replaces an
earlier one (`6b73df99…`); the other three files are unchanged. Keep the v8 files: `desktop-v8`
stays the fallback.

| Profile | File | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| (base) | `omarchy-base-v9.cpio.zst` | 2,870,527,497 | `a4aeeb4c7a732c1c5b1d36d2d867e7f4558fc01ef8619886aa03d4f90b952a1f` |
| `desktop-v9` | `omarchy-kit-v9.bin` | 50,993,389 | `d5f570973de1edc344d244e65c46883817d7556eeb6894b5f40e4ca85dc9c599` |
| `framebuffer-v9` | `omarchy-kit-v9-framebuffer.bin` | 50,993,389 | `45fdf0b0709fae8ed17355cade7b496b81e0001098bff51edbfa5c991d1b04b3` |
| `ssd-install-v9` | `omarchy-kit-v9-ssd.bin` | 69,632,093 | `c0cfbf9da923749cd6dc4089580bcce459a4a91cc11e2c6424f11ed934f47eb3` |
| `ssd-boot-v9` | `ssd-boot-v9.PRIVATE.bin` | about 3,899,700 | none: it comes from Boot 1, see 3.2 |

## 2. Review, offline

Report each item as passed or with its concern, in your usual review note.

### 2.1 Sender (`tools/m1n1-client`)

- **`ssd-install-v9`** is a RAM-root profile like `desktop-v9`: same base and same rendered
  sender, still `852f08bc…37aa`.
  - Kit 69,632,093 B, head 17,734,508 B.
  - The head is 24 bytes shorter than `desktop-v9`'s because the SSD tree drops one `status`
    property.
- **`ssd-boot-v9`** is new. It sends one plain image instead of a kit and a base root: the Stage 2
  file the installer wrote to the EFI partition.
  - It uses a second rendering of the same pinned upstream sender (`render_ssd_boot` in
    `usb1_ramroot.py`). The rendering adds two edits that already exist: the header rule and the
    helpers. The third edit is new: a full readback of the staged image before the vector.
  - The rendered digest is `dcb30832182a7fddff27343185ffa8c43955d9bd484f6abf7ea1b2cea1c6e4fe`.
  - The upstream's own T6050 raw path stages the image at the run base and appends the zero
    word that ends Stage 2's payload list.
  - The file is private because it names this Mac's partitions, so `verify_ssd_image` binds it by
    structure. It must be kit v9's Stage 2 (3,899,392 B, `17a03caf…`) followed by exactly these
    two lines, with two different lowercase IDs:

    ```text
    boot=<ESP id>;aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz
    chosen.bootargs=<kit v9's command line> root=PARTUUID=<root id> rootflags=subvol=@,noatime,compress=zstd
    ```
  - Events in order: `PROXY_SETUP_REACHED`, `BOARD_AND_STAGING_GUARDS_PASSED`,
    `IMAGE_READBACK_VERIFIED`, `VECTOR_CALL_ENTERED`.
- **Offline preflights now:**
  - `--profile ssd-install-v9` should pass.
  - `--profile ssd-boot-v9` should print `PREFLIGHT_REFUSED` until the private file exists after
    Boot 1. Recheck it then (3.2).

### 2.2 The SSD install kit (`tools/usb1-omarchy/build_kit.py --ssd`)

Compared with `desktop-v9`, the kit changes the following.

**Device tree.** The only change is `nvme@45dcc0000`, whose `status = "disabled"` is removed
(`transform_v9_ssd`).

**Add-on files:**
- `etc/modprobe.d/ilinux-j716c.conf` without `install nvme_apple /bin/false`;
- `90-ilinux-macos-partitions.rules`, which hides the three Apple partitions from udisks;
- `ilinux-hw-report`, whose SSD row is turned around: the SSD is expected here;
- `ilinux-ssd-install`;
- `ilinux-ssd-bench`, `storbench` (job 105, `8e68fb1f…`), `storage_parity.py` and the macOS
  reference.

**The payload under `usr/local/lib/ilinux/ssd/`:**
- `desktop-v9`'s Stage 2;
- gzip of the v8 kernel;
- the SSD tree;
- a manifest.

Check the kit the usual way: the Stage 2 pin, the tree after it and the add-on entries.

### 2.3 The installer (`tools/usb1-omarchy/ssd/ilinux-ssd-install`)

**Before it writes anything, it checks:**
- that this is the install kit, running the kernel it carries;
- that every speaker unit is masked, both lock files are present and no speaker test was
  prepared. The copy keeps `/etc`, so masks lifted in that session would carry over.
- that exactly one disk holds the recorded five partitions, by type, offset and size in bytes;
- that the Linux partition has no file system, and the EFI partition at most macOS's empty
  FAT32. Anything else needs `--reinstall`.

**Writing needs** `--write`, the new password twice and typing `INSTALL`. It then:
- writes FAT32 and btrfs (`@`, `@home`, `@snapshots`, zstd);
- copies the session to `@` with rsync, leaving out runtime state, the pacman keyring, SSH host
  keys and the kit's own files;
- writes a new machine ID, so the first boot runs no systemd presets;
- sets the owner's password;
- builds its own initramfs, which mounts `@` by partition ID;
- writes the EFI partition: Stage 2 with its two lines, the kernel, the tree and the initramfs;
- leaves a private copy of that Stage 2 file in `~/ilinux-ssd-<time>/`.

**Its guard:** it compares the partition table and the first and last MiB of each Apple partition
before and after, also when it fails.

**sudo stays password-free in the installed system.** The session tools call `sudo -n`, which
cannot ask. Among them is the speaker test's lock-up path. The new password guards login and the
lock screen.

**Its VM test** (`vm_install_check.py`, run 7 on this kit): refusals, the install, a host check
that data lies only in the Linux partitions, the EFI files byte for byte, and then the installed
system booting from the replica, `ilinux-ssd-bench` included.

### 2.4 Stage 1 and the Recovery visit

**Stage 1** is built by `kernel/experiments/j716c-inline-candidate/run.py --ssd-stage1`
(`ssd-stage1.sh`).
- It is Aura 1.0.0b19's lab Stage 1: `RELEASE=1 CHAINLOADING=1 BUILTIN_LOGO=aurora LAB_PROXY=1
  DEBUGUSB_PROXY=1`, with no display row.
- Aura's `macho_boot_object.py --execute-window` wraps it.
- The raw image is 1,523,712 B (`5b11c2c0…`). The boot object is 153,190,400 B (`33ae6470…b4d1`),
  exactly the size of the Lab's USB1 object.
- The build output is private and stays on the M5.

**`tools/ssd-stage1/prepare.py`** has three subcommands:
- `fill` reads the ID of the one EFI partition at the planned offset and size with diskutil. It
  fills that ID and `aurora/stage2.bin` into the empty configuration block, which is Aura's
  format implemented in our own code.
- `stage`, run with sudo, copies the object to the Lab's data volume as
  `iLinux-SSD/ssd-stage1.macho` (root, folder 0700, file 0600).
- `command` renders the one-paste line.

**`tools/ssd-stage1/enroll_recovery.sh`:**
- It reuses the USB1 re-enrollment's shared functions and environment checks byte for byte, and
  a test enforces that.
- It requires Lab Permissive, paired, and Kernel CTRR Disabled. Macintosh HD must be Full.
- It never runs `bputil -nc`.
- It proves the staged object is the pinned build with only its 240 configuration bytes changed:
  zeroed again, the object hashes to `33ae6470…`. Those bytes must hold no proxy window, this
  disk's EFI partition ID and `;aurora/stage2.bin`.
- The writer is the USB1 enrollment's `kmutil configure-boot --custom-boot-object … --compress`,
  followed by the Kernel CTRR readback. Exit 4 means the readback was not Disabled.

**`tools/ssd-stage1/recovery-command.txt`** downloads that script from commit `df06a5ee` and
checks its SHA-256 (`73389463…bc24`) before running it.

### 2.5 The SSD benchmark

`benchmarks/storage_parity.py` is the matched set of `benchmarks/methodology.md`, three runs and
medians, NOCOW on btrfs. The reference is `benchmarks/results/macos-2026-12-03-storage`, from
macOS 26.6.2 on this Mac:

| Test | macOS |
| --- | --- |
| Sequential write | 8.44 GB/s |
| Sequential read | 11.1 GB/s (1 thread), 13.3 GB/s (4 threads) |
| 4 KiB random read | 14.2K IOPS (1 thread), 127K (8), 247K (32) |
| 4 KiB random write | 10.5K IOPS (1 thread), 42.5K (8) |
| 4 KiB write with flush | 7.5K IOPS (1 thread), 25.8K (4) |

### 2.6 Tests

All passed on the M5. Tests that need private M5 inputs skip on M1.

| Command | Tests |
| --- | ---: |
| `python3 -I -B tools/m1n1-client/test_usb1_ramroot.py` | 28 |
| `python3 -I -B tools/usb1-omarchy/test_usb1_omarchy.py` | 94 |
| `python3 -I -B -m unittest discover -s tools/usb1-omarchy/ssd -p 'test_*.py'` | 19 |
| `python3 -I -B tools/ssd-stage1/test_stage1.py` | 16 |
| `python3 -I -B benchmarks/test_storage_parity.py` | 4 |
| `python3 -I -B -m unittest discover -s tools/usb1-omarchy/speaker -p 'test_*.py'` | 37 |
| `python3 -I -B tools/usb1-ctrr/test_reenroll.py` (unchanged) | 17 |

## 3. The test sitting

About three hours, in one sitting.

**Setup:**
- The M5 on AC with its lid open, and Wi-Fi. The speaker test's first stage downloads about 26 MB
  from Apple.
- Wired headphones and an HDMI display.
- The M1 cable as for every USB1 boot.
- The owner present, for the password and each approval.

**Each boot** uses the usual one-time Lab selection and the usual observation limits. Return to
Macintosh HD after each.

### 3.1 Boot 1: `ssd-install-v9`, the install and every v9 test (about 90 minutes)

1. **Boot it.** Run the offline preflight, then `--arm` with a fresh run directory.
   - If there is no desktop or useful text within two minutes of the vector, power off.
   - Run the v9 tests on `desktop-v9` instead: no install that day.
2. **In the fresh session, first:**
   - `ilinux-hw-report`: the *Internal SSD* row should read OK ("visible on purpose").
   - `sudo ilinux-ssd-install`: the dry run should say "Disk /dev/nvme0n1: the recorded partition
     table, all 5 partitions as expected", then four lines and the initramfs size. On any
     `REFUSED:` line, skip the install, record the line and go on with step 3.
3. **With the owner's approval:** `sudo ilinux-ssd-install --write`.
   - The owner enters the new password twice and types `INSTALL`. It takes a few minutes.
   - It should end with "Installed. … the partition table and the Apple partitions are
     unchanged." and a line naming `~/ilinux-ssd-<time>/`.
   - If it prints `THE PARTITION TABLE CHANGED` or `AN APPLE PARTITION CHANGED`, stop the sitting.
     Boot macOS, run `diskutil list`, and report.
4. **Then kit v9's session list**, steps 1–12 under "What to do in the session" in the v9 note,
   with three rules:
   - Run the speakers (step 10) through `prepare`, `switchtest`, `arm`, `quiet`, `kill` and
     `ladder`, then `off`. No `on` and no `ladder --full` in this sitting: the M5 reviews the
     temperatures in `~/ilinux-speaker-<date>/` first.
   - Run the thermal qualification last.
   - `sudo systemctl stop ilinux-thermald` hands the fans back to the firmware at once.
5. **Copy the result folders off** as usual, `~/ilinux-ssd-<time>/` included.
   - Put its `ssd-boot-v9.PRIVATE.bin` at `build/usb1-omarchy-m1/ssd-boot-v9.PRIVATE.bin`. Never
     commit it.
   - Shut down normally.

### 3.2 Boot 2: `ssd-boot-v9`, the installed system from the SSD over USB1 (about 30 minutes)

Skip this boot if the install did not finish.

1. **Preflight.** The offline preflight `--profile ssd-boot-v9` must now pass, which proves the
   private file has the right structure. Then `--arm`. The transfer is about 4 MB. Stage 2's
   panel log should show it booting from storage. Linux starts from the SSD with no RAM transfer.
2. **Log in** with the new password.
3. **Checks:**
   - `findmnt /` should show `/dev/nvme0n1p4[/@]` on btrfs.
   - `ilinux-hw-report`.
   - `ilinux-ssd-bench`, about two minutes. It prints Linux against macOS and writes
     `~/ilinux-ssd-bench-<time>/`.
   - Make a file in the home folder, reboot the same way, and confirm the file is still there.
   - Optionally, quick re-checks of Wi-Fi, headphones, notch and keyboard light.
4. **If Stage 2 refuses or Linux does not start:**
   - Photograph the panel. Stage 2's log stays visible, and so does any `ilinux initramfs: …`
     line.
   - Power off and stop before Boot 3. The RAM path is unchanged.

### 3.3 Boot 3: only if Boot 2 passed, the Recovery visit and a boot without M1 (about 40 minutes)

1. **On the M5 in macOS** (the M5 agent and the owner):
   - `python3 -I -B tools/ssd-stage1/prepare.py fill ssd-stage1-<name>`;
   - then `sudo /usr/bin/python3 -I -B tools/ssd-stage1/prepare.py stage build/ssd-stage1-<name>/ssd-stage1.PRIVATE.macho`.
2. **Recovery visit**, as on December 1:
   - Set the Lab as the temporary startup disk, enter paired Recovery with the held power button,
     join Wi-Fi and open Terminal.
   - Paste the line from `tools/ssd-stage1/recovery-command.txt`. Apple asks the owner to
     authenticate.
   - Expect "SSD Stage 1 verified" and then "SSD Stage 1 enrolled with Lab Kernel CTRR Disabled".
   - A `stopped at …` line means nothing was written, except "Apple writer outcome unconfirmed".
     Report the line.
3. **Return to Macintosh HD.** Then choose the Lab at startup.
   - Stage 1 should load Stage 2 from the EFI partition, and Linux should start from the SSD
     without M1.
   - Run `ilinux-hw-report` and reboot once.
4. **Not in this sitting:** sending a RAM kit through the new Stage 1's proxy. The sender is
   qualified against the USB1 Stage 1, and its re-qualification against Aura 1.0.0b19's proxy is
   a separate review.
5. **Rollback,** if wanted or if Boot 3 fails: in the Lab's Recovery, the USB1 re-enrollment line
   (`tools/usb1-ctrr/recovery-command.txt`) puts the USB1 Stage 1 back. That needs
   `iLinux-USB1/usb1.macho` still on the Lab's data volume. Macintosh HD stays the default
   throughout.

## 4. What to bring back

- **Your usual result note and JSON**, with each check passed, failed or not reached.
- **The result folders:** `~/ilinux-*`, including the speaker results, `~/ilinux-ssd-<time>/`,
  and `~/ilinux-ssd-bench-<time>/` from the installed system.
- **The sender's event files** for each boot.
- **Panel photos** of any failure.
- **The installer's output lines.** They carry no partition IDs.

**Private, never committed:**
- `ssd-boot-v9.PRIVATE.bin`;
- the filled Stage 1 object;
- any output that lists partition IDs.

## 5. Limits

- **What the VM could not show:**
  - the SSD driver taking over the real controller;
  - Stage 2 starting the SSD and reading the EFI partition;
  - Stage 1 reading it;
  - this Mac's devices in the installed system.

  Boots 1–3 are the first time each of these runs.
- **The fan assist** still depends on whether this SMC accepts manual fan mode, as in v9.
- **Suspend** stays off.
