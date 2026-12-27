# Aura trial semantics on J716c (T6050): b19 Stage 1, b20 Stage 2, and what b21 to b23 change

Date: 2026-12-21. This is read-only source research. The repository `github.com/aurora-silicon/aura` exists, and every tag named here resolves.

**Labels**
- **Confirmed**: read in the source at the cited tag or commit.
- **Likely**: inferred from source, commit messages or docs, but not proven for this Mac.
- **Unknown**: not established.
- **Observed**: read on this Mac through read-only `/proc`. This session runs on the J716c itself. Nothing was written outside this file and `upstream/`.

**Permalink bases**
- b19 = `b226aae125ac8ada2a227a786d1c57aeb9ac99f4`
- b20 = `faaeed17ca249a81b1a377b64afef770c19c7b6b`
- b23 = `11f47bfdc777da4dbbc44524ffe83883099c4c5e`
- fatfs fork = `aurora-silicon/fatfs@7d505fbfa37a945af5549517f47c1d2e87a8333e`

**Local copies**, all under `upstream/`:
- `aura-b19/`, `aura-b20/`, `aura-b23/`: depth-1 clones at the tags.
- `aura-log/`: history only, for `git log` and `merge-base`.
- `fatfs-7d505fbf/`
- `aura-api/releases.json`: 1 api.github.com request.

---

## 0. What this Mac reports for the current boot (Observed)

| `/proc/device-tree/chosen/...` | Value |
|---|---|
| `asahi,m1n1-stage1-version` / `asahi,m1n1-stage2-version` | `1.0.0b19` / `1.0.0b20` |
| `asahi,os-fw-version`, `asahi,system-fw-version` | `27.2`, `27.2` (iBoot `mBoot-20457.41.3`) |
| `aurora,trial` | absent (the current boot is a plain boot) |
| `asahi,t6050-dcp-handoff` | `published` |
| `aurora,ctxr-exec-window` | base `0x10006c00000`, size `0x8000000` (128 MiB) |
| `aurora,s2r-mailbox` | present; `aurora,s2r-unavailable` is absent |
| `aurora,mte-tag-storage` | present (tag storage reserved) |
| `aurora,boot-security/measurement@0..3` | `stage1/off/next-stage/unsigned`, then `stage2/off/esp-kernel`, `esp-dtb`, `esp-initramfs`, all `unsigned`; `state=unverified`, `flavour=dev` |
| `/proc/cmdline` | 12 tokens. The last two are `idle=nop arm64.nowfxt`, which b20 appends (section 4.7). `arm64.nomte` is token 8, so it comes from the configured `chosen.bootargs`, not from aura. |
| watchdog node `soc@200000000/watchdog@28836c000` | `compatible = "apple,t6050-wdt","apple,t8103-wdt"`, `reg-names = "wdt","reconfig"` (reconfig at `0x28833002c`, 4 bytes). It is bound to the built-in `apple-watchdog` platform driver. |

**What follows from this:**
- b20 Stage 2 found an **active CTXR execute window** on this boot.
- Under b20's own rules, that means the boot is *not* the unconfined "raw boot object" case. So PR #671's deep-sleep withholding did **not** apply here (section 6), and the kernel is moved into the 128 MiB window (section 5).
- Likely explanation: the enrolled boot object is the padded Mach-O form of the lab build, whatever its "raw Stage 1" label. **Unknown**: exactly how it was packaged.

---

## 1. Tags and commits; what b21, b22 and b23 are

| Tag | Tag object | Commit | Date | What it is (Confirmed from tag, `VERSION`, release notes) |
|---|---|---|---|---|
| v1.0.0b19 | `976162ac16ae87b426fdffff26a897f6feefe024` | `b226aae125ac8ada2a227a786d1c57aeb9ac99f4` | 2026-12-02 | Merge of #652 `release/1.0.0b19`; `VERSION` = `1.0.0b19`. Nightly tags `aurora-nightly-20261203.2`, `-20261205`, `-20261206` and `-20261206.2` point at the same commit. |
| v1.0.0b20 | `610d1453b5c9e31a7c317c7221a5ac042964d0cd` | `faaeed17ca249a81b1a377b64afef770c19c7b6b` | 2026-12-06 | Merge of #705 `release/1.0.0b20`. `aurora-nightly-20261208` points here. |
| v1.0.0b21 | lightweight tag | `4dbe902be7f3acf7f17b06449001354798955908` | 2026-12-14 | Stage 1 + Stage 2 pre-release on `release/v1.0.0b21`. It is the "slim Stage 1" commit `b8c198bdd3c1` plus a `VERSION` bump. Slim Stage 1 drops kboot from Stage 1 (#802, #804). |
| v1.0.0b21.1 to .4 | annotated | `500e5111`, `f05476d7`, `a50b4a4c`, `1a5657ff` | 2026-12-15 to 17 | Stage 2-only maintenance on `release/v1.0.0b21.x`; Stage 1 stays frozen at b21. b21.2 adds the T6050 GPU spans from ADT (#874/#875/#879). b21.3 adds the 27.2 GPU hand-off for M1 to M3. b21.4 only relabels b21.3. |
| v1.0.0b22 | annotated | `ee06b32828f7f07276a13774f795e5d5e7a477fa` | 2026-12-16 | Stage 2-only pre-release cut on `main`, with measured boot and SEP hand-off. Known Touch ID regression; "Distributions will not roll out this release". The b21 tag is not an ancestor of b22. |
| v1.0.0b23 | annotated | `11f47bfdc777da4dbbc44524ffe83883099c4c5e` | 2026-12-17/18 | "Unified Stage 1 + Stage 2 pre-release". Its Stage 1 requires firmware 27.2 or later. "Updating a distribution's Stage 2 package alone leaves the enrolled Stage 1 unchanged." Descends from b22 on `main`. |

- The package `aura-1.0.0b23-2` is the distribution's build of tag v1.0.0b23 (the alarm-aurora `aura-secure-1.0.0b23` release says "built from aura 11f47bfd"). **Unknown**: what changed between pkgrel -1 and -2.
- **Likely**: installing that package changes only Stage 2 on this Mac. Stage 1 stays b19 unless it is re-enrolled.

---

## 2. `aura-try` in b19 Stage 1

### 2.1 Order of operations in Stage 1 (Confirmed)

1. **Watchdog at start.** Stage 1 disables iBoot's watchdog and arms its own boot watchdog for 178 s ([main.c L430-437](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/main.c#L430-L437)). This uses the embedded config's window and target ([stage1_config.c L112-122](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/stage1_config.c#L112-L122)). The target string becomes `chainload=`, and the var `chosen.asahi,efi-system-partition=<uuid>` is added ([payload.c L513-530](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/payload.c#L513-L530)).
2. **Recovery window.** `chainload_load()` first runs `stage1_recovery_window()`: a 10 s host window, but only if iBoot recorded that the previous boot stopped before an OS and the build allows an unrequested proxy (LAB_PROXY does) ([chainload.c L461-465](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L461-L465), [main.c L157-179](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/main.c#L157-L179), [stage1_proxy.c L54-57](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/stage1_proxy.c#L54-L57)).
3. **NVMe start.** `nvme_init()` runs, and the var `nvme.sart` is added.
4. **Load the image.** `rust_load_image()` runs with a 128-byte trial buffer, but only if this stage is not already in a trial ([chainload.c L487-492](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L487-L492)). Inside `load_image()` ([chainload.rs L211-263](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L211-L263)):
   1. Open the ESP by GPT PARTUUID on NVMe namespace 1, with FAT access-date updates off ([L162-188](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L162-L188)).
   2. Scan the root for an `aura-proxy` file.
   3. `take_trial()` (section 2.2). This **spends the marker on disk before any image is read**.
   4. If a path was taken and is at most 127 bytes, read the trial file. On success, return it. On failure, print `aura-try: <Err>, booting the configured image` and continue.
   5. Read the configured image.
5. **NVMe failure.** If an NVMe command failed during the load (for example a timeout during the spend), Stage 1 restarts NVMe once. It then reads only the configured image, "leaving any marker alone" ([chainload.c L493-504](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L493-L504)).
6. **`aura-proxy` present.** Stage 1 waits 15 s for a host, then reads the same choice again. "The trial, if any, is spent already: the image it named is read again directly." ([L505-526](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L505-L526))
7. **Start the trial.** Stage 1 appends ` aura-trial` to iBoot's boot-args command line (capacity 256, 608 or 1024 by revision) and adds the var `chosen.aurora,trial=<path>`. If either does not fit, it prints `no room to mark the trial for the next stage` and reloads the configured image ([L426-450](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L426-L450), [L565-575](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L565-L575)).
8. **Measure and place.** `secboot_check_chainload()` measures the image, then `chainload_image()` places it. If either fails during a trial, Stage 1 restores the command line and vars, prints `trial image failed, loading the configured one`, and loads the configured image ([L576-597](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L576-L597)).
9. **Before the jump.** On a trial, Stage 1 re-arms a fresh 178 s trial watchdog. On a plain boot, the boot watchdog is left running into Stage 2 ([main.c L543-550](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/main.c#L543-L550)).

```c
/* chainload.c L488-492 (b19) */
    /* Only the first aura stage of a boot takes a trial: later ones already run in it. */
    bool may_trial = !aura_trial_enabled();
    trial_path[0] = 0;
    ret = rust_load_image(spec, &image, &size, &proxy_request, may_trial ? trial_path : NULL,
                          sizeof(trial_path));
```

### 2.2 How the marker is parsed: formats, size, CRLF, trailing bytes (Confirmed)

**Constants and parser**: [trial.rs L16-19, L42-47](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/trial.rs#L16-L47):
```rust
pub(crate) const MARKER: &str = "aura-try";
pub(crate) const ARMED: &[u8] = b"armed\n";
pub(crate) const SPENT: &[u8] = b"spent\n";
...
    let rest = contents.strip_prefix(ARMED)?;
    let end = rest.iter().position(|&b| b == b'\n')?;
    core::str::from_utf8(&rest[..end]).ok()
```

**Lookup and checks**: [chainload.rs L121-160](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L121-L160):
```rust
        .find(|e| e.is_file() && e.eq_name(trial::MARKER))?;
    let len = entry.len() as usize;
    if len < trial::ARMED.len() + 2 || len > nvme::SECTOR_SIZE {
        println!("aura-try: ignoring a marker of {} bytes", len);
```

**Lookup rules**:
- The marker is the first *regular file* in the ESP root whose long or short name equals `aura-try`, compared case-insensitively ([fatfs dir_entry.rs L707-717](https://github.com/aurora-silicon/fatfs/blob/7d505fbfa37a945af5549517f47c1d2e87a8333e/src/dir_entry.rs#L707-L717)).
- A directory with that name is skipped. Root entries that fail to read are skipped.

| Marker content (bytes) | Stage 1 log line | Spent? | Boot result |
|---|---|---|---|
| no marker | none | n/a | configured |
| size < 8 or > 4096 bytes | `aura-try: ignoring a marker of N bytes` | no | configured |
| read error or short read | none (silent `None`) | no | configured |
| does not start with exactly `armed\n` (for example `spent\n`, `armed\r\n`, `ARMED\n`, a BOM, a leading space, garbage, an unknown first line) | `aura-try: marker is spent` (printed for **any** non-armed content) | no | configured |
| `armed\n` + bytes with no further `\n` (missing final newline) | `aura-try: marker is spent` | no | configured |
| path is not valid UTF-8 | `aura-try: marker is spent` | no | configured |
| path fails `valid_fat_path` (CR from CRLF, `;`, `\`, control or non-ASCII bytes, empty, `.` or `..` component, leading or trailing `/`, `//`) | `aura-try: ignoring an invalid path` | **no (stays armed)** | configured. A b20 Stage 2 then looks at the same marker as a `boot=` trial (section 2.6). |
| first cluster not 4096-aligned, or outside the partition | `aura-try: marker data is not block aligned` | no | configured |
| spend fails: read, compare, write, flush or read-back | `aura-try: could not spend the marker, booting the configured image` | indeterminate | configured |
| spent; path at least 128 bytes | `aura-try: marker spent, trying <path>`, then nothing | **yes** | configured (the trial is wasted) |
| spent; file or directory missing, not a file, 0 bytes, > 256 MiB, ambiguous name, I/O error, out of memory | `aura-try: <Err>, booting the configured image` | **yes** | configured, on the same boot |
| spent; image read | `chainload: trial boot of <path>` | yes | trial |

**Trailing bytes**:
- Everything after the first `\n` that ends line 2 is ignored by the parser: `armed_path(b"armed\nx\ntrailing") == Some("x")` ([tests L119-127](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/trial.rs#L119-L127)).
- Those bytes still count toward the 4096-byte limit, and `spend()` compares them against the disk block.

### 2.3 Path validation (Confirmed)

[chainload.rs L35-43](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L35-L43):
```rust
fn valid_fat_path(path: &str) -> bool {
    !path.is_empty()
        && path.bytes().all(|byte| (0x20..0x7f).contains(&byte) && byte != b';' && byte != b'\\')
        && path.split('/').all(|component| !component.is_empty() && component != "." && component != "..")
}
```

- **Allowed bytes**: printable ASCII 0x20-0x7e (space allowed), except `;` and `\`.
- **Components**: no empty, `.` or `..` components. That rules out a leading `/`, a trailing `/` and `//`.
- **Prefix**: there is **no `aurora/` requirement**. The b19 tests use `m1n1/boot-try.bin` and `x`. The b23 tests switch to `aurora/boot-try.bin` and still accept `m1n1/...` ([b23 trial.rs L117-131](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/rust/src/trial.rs#L117-L131)).
- **Length**: at most **127 bytes**. The check `try_path.len() < buf.len()` uses a buffer of 128 ([chainload.rs L246-247](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L246-L247), [chainload.c L432](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L432)). A longer path is still spent, but nothing boots from it.
- **Name matching**: the directory and file are resolved case-insensitively ([chainload.rs L73-93](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L73-L93)). Two entries in one directory that match the same name give `AmbiguousFile`.

### 2.4 Trial Stage 2 that is missing, unreadable, empty, truncated or fails verification (Confirmed unless marked)

- **Missing, unreadable, empty or > 256 MiB**: `read_file` refuses `size == 0 || size > 256 MiB` ([chainload.rs L94-97](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L94-L97)). The marker is **already spent**, and the configured Stage 2 boots on the same boot.
- **Verification**: this build has no `SECBOOT` (policy `off`). `secboot_check_chainload()` only hashes the image and never refuses an unsigned one ([secboot.c L434-496](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/secboot.c#L434-L496)). In an enforcing build, a refusal would take the same configured-image fallback as a placement failure ([chainload.c L583-597](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L583-L597)).
- **Truncated or corrupt but non-empty**: there is no integrity check of a raw image.
  - If the display must be handed on live and the image lacks the `LIVE_DCP|LIVE_RTKIT` header flags, `chainload_image` refuses it ([chainload.c L93-100](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L93-L100)). The configured image then boots.
  - Otherwise Stage 1 jumps into it. A crash or hang is then ended only by the trial watchdog (section 3), and the next boot takes the configured image because the marker is spent.
  - **Likely**: whether J716c's Stage 1 hands the DCP on live is Unknown.
- **Placement failure** of the trial image, or no room for `aura-trial`: the configured image boots on the same boot (section 2.1, steps 7 and 8).

### 2.5 The write itself: in place, flushed, read back (Confirmed)

[trial.rs L50-64](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/trial.rs#L50-L64):
```rust
    if !dev.read(lba, &mut block) || block.0[..contents.len()] != *contents {
        return false;
    }
    block.0[..SPENT.len()].copy_from_slice(SPENT);
    if !dev.write(lba, &block) || !dev.flush() {
        return false;
    }
    let mut check = alloc_sector_buf();
    dev.read(lba, &mut check) && check.0 == block.0
```

- **What is written**: one 4096-byte NVMe block, the first block of the marker's first cluster. Only bytes 0-5 change, `armed\n` to `spent\n`. The rest of the block, including slack after end of file, is written back unchanged.
- **What is not written**: the FAT directory entry, file size, timestamps and FAT table. The file is not recreated.
- **Ordering**: the write is flushed and read back **before** the trial image is read.
- **Torn write**: the change fits in one LBA, so after power loss the block reads either `armed` (the trial is retried next boot; the image was never booted) or `spent`.
- **Stale comment**: the header says "This is the only write aura makes to a disk" ([trial.rs L9-11](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/trial.rs#L9-L11)). That holds for b19 and b20. In b23, Stage 2 also writes `headless/aura.log` (section 6).

### 2.6 Lifecycle, other states, and the same file as a Stage 2 `boot=` trial (Confirmed)

- **Never deleted**: aura does not delete or rewrite a `spent` marker. The only states that mean anything are "starts with `armed\n`" and "anything else". To re-arm, the OS rewrites the file.
- **One file, two trial kinds**: the same file also drives **Stage 2 `boot=` trials**.
  - A b20 Stage 2 on a *non-trial* boot calls `rust_take_boot_trial()` with `valid_boot_trial`.
  - It accepts `armed\n<kernel>;<dtb>;<initramfs>[;...]\n`: 3 to 10 `;`-separated `valid_fat_path` fields, with `-` allowed only as the lone third field.
  - It spends the marker the same way and boots those files ([chainload.rs L190-205, L388-422](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L190-L422), [b20 boot_storage.c L245-278](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L245-L278)).
  - Stage 1 ignores such lines because `;` is invalid there and leaves them armed.
  - **In b20 these trials run with no watchdog.** That was fixed in b22 (section 6).
  - On a Stage 1 trial boot, Stage 2 skips `boot=` trials (`if (aura_trial_enabled()) return false;`, [L253-254](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L253-L254)).
- **Doc caveat (Likely stale)**: [docs/m5-macos-esp.md L53-58](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/docs/m5-macos-esp.md#L53-L58) says "The enrolled M5 Stage 1 used during validation did **not** consume `aura-try`", and [L63-65](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/docs/m5-macos-esp.md#L63-L65) says the "tested T6050 watchdog layout does not support the trial watchdog". Both were written 2026-11-09/10, before the WD2 support (section 3) and about the macOS SPTM path. The b19 source has no T6050 exclusion. **Unknown**: which Stage 1 that doc tested.

---

## 3. Trial watchdog

**Constants** ([wdt.h L22-26](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/wdt.h#L22-L26)), identical in b19, b20 and b23:
```c
/* The longest the 24 MHz counter allows, for each stage of a trial boot */
#define WDT_TRIAL_SECONDS 178
...
#define WDT_BOOT_SECONDS 178
```

**Where it is armed** (Confirmed):

| Point | Code | Covers |
|---|---|---|
| Stage 1 start | boot watchdog, 178 s ([b19 main.c L430-437](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/main.c#L430-L437)) | Stage 1, including taking the marker. A host that attaches disarms it ([wdt.c L365-374](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/wdt.c#L365-L374)). |
| Stage 1, just before jumping to Stage 2 | `wdt_arm_trial()`: fresh 178 s ([L543-545](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/main.c#L543-L545)) | Stage 2 until it re-arms |
| Stage 2 start (it sees `aura-trial` in the boot-args) | `wdt_arm_trial()` ([b20 main.c L432-434](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/main.c#L432-L434)) | Stage 2: loading the kernel, DTB, initramfs and DT |
| Stage 2, just before jumping to the kernel | `wdt_arm_trial()`: fresh 178 s ([b20 main.c L545-551](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/main.c#L545-L551)) | **The kernel gets 178 s from the jump** until Linux's driver adopts the watchdog |
| Plain boot | Stage 2 arms a boot watchdog at its start and **disarms** it at the hand-off ([L569-572](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/main.c#L569-L572)) | The kernel runs without an aura watchdog |
| Trial that stops in the proxy | Waits 15 s for a host, then `flush_and_reboot()`. A host that attaches does **not** disarm the trial watchdog ([proxy_fallback.c L60-84](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/proxy_fallback.c#L60-L84)). | |

**How it arms** ([wdt.c L238-289](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/wdt.c#L238-L289)). It needs `/arm-io/wdt` with:
- `wdt-version`
- `reg[0]` of at least 0x20 bytes
- `reg[2]` of exactly 4 bytes that **reads 0**

On `wdt-version >= 3` with `simple-reconfig-wdog-support` and a 4-byte `reg[3]`, it uses WD2 in bark-IRQ mode with `reg[3]` bits 5:4 = 01 (cold-reset path). On version 2 it uses WD1 RESET_EN. Any other layout refuses.
```c
    if (seconds < 1 || seconds > 178 || node < 0 ||
        ADT_GETPROP(adt, node, "wdt-version", &version) < 0 ||
        adt_get_reg(adt, path, "reg", 0, &primary, &primary_size) ||
        adt_get_reg(adt, path, "reg", 2, &secondary, &secondary_size) || (primary & 3) ||
        primary_size < 0x20 || secondary_size != 4 || read32(secondary))
        return -1;
```

- **If arming fails** (Confirmed): `wdt_arm_trial()` has already disabled the watchdog ([L318-323](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/wdt.c#L318-L323)). Stage 1 and Stage 2 print `WDT: could not arm the trial watchdog`, and **the trial continues with no watchdog**. A hang then needs the power button.
- **On T6050** (Likely armed, through WD2):
  - The WD2 path (d7748265, 2026-11-23) was developed on the J775D, a T6050-family Mac, where RESET_EN "stalled without resetting".
  - e541f5d4 names "T6050's die0 bus" as a DT shape it publishes `reconfig` onto.
  - Both commits are ancestors of b19.
  - **Observed**: the live DT watchdog node has `reg-names = "wdt","reconfig"`, and `apple-watchdog` is bound.
  - **Unknown**: this ADT's actual `wdt-version` and `reg[2]` value. If `wdt-version >= 4`, `wdt_disable()` does not clear `reg[2]` ([wdt.c L115-130](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/wdt.c#L115-L130)), so a nonzero value would make arming fail.
  - Plain boots use the same `wdt_arm()`. A Stage 1 log line `WDT: boot watchdog armed (178 s)` therefore proves the trial watchdog will arm too. The Stage 1 log is in RAM at `chosen/aurora,stage1-log` and was not read here.

**What Linux must do**:
- Aura's contract ([wdt.c L311-316](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/wdt.c#L311-L316)), Confirmed: "arms its own from the ADT layout until Linux's driver finds it running and keeps it fed."
- For v3+ simple-reconfig SoCs, aura publishes the `reconfig` register so that "Linux's apple_wdt adopts WD2" ([b20 kboot.c L1191-1197](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L1191-L1197)).
- A kernel whose driver pets only WD1 "reset[s] a healthy trial kernel after 178 s" (e541f5d4 message; see also b19 release notes L29, the J873g report).
- Linux-side behavior (Likely, from general Linux watchdog behavior, not aura source):
  - The driver reports the watchdog as running, and the watchdog core pings it until userspace opens `/dev/watchdog`.
  - Userspace (for example systemd `RuntimeWatchdogSec`) then feeds it, or stops it with a magic close if `nowayout` is unset.
- **Unknown**: whether this kernel's `apple-watchdog` detects a running WD2 bark-mode timer. The practical test is a trial boot that stays up more than 3 minutes.
- **No commit protocol in aura** (Confirmed): the marker is spent before the trial runs, so any reboot after the trial goes to the configured image. "Commit" is the OS replacing the configured Stage 2 file. The distribution tool for this is `aurora-stage2-commit` / `update-aura`, per alarm-aurora release notes; Likely.

---

## 4. Stage 2 config parsing in b20

### 4.1 File layout (Confirmed)

- In RAM, Stage 2 sees: `[aura.bin bytes][owner lines][Stage 1 vars, each "var\n"][zeros]` ([b19 chainload.c L289-295](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L289-L295)).
- Four zero bytes end the scan ([b20 payload.c L411-416](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/payload.c#L411-L416)).
- The docs say: "Lines must be newline terminated; do not append a NUL terminator" ([docs/stage2-dtbs.md L45-48](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/docs/stage2-dtbs.md#L45-L48)).

### 4.2 Line grammar and limits (Confirmed)

[payload.c L231-368](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/payload.c#L231-L368):
```c
#define MAX_VAR_NAME 64
#define MAX_VAR_SIZE 1024
...
    char *val = memchr(*p, '=', strnlen((char *)*p, MAX_VAR_NAME + 1));
    if (!val)
        return config_unreadable(*p);
...
    char *end = memchr(val, '\n', strnlen(val, MAX_VAR_SIZE + 1));
    if (!end)
        return config_unreadable(*p);
```

**Basic rules**:
- A line is `name=value\n`.
- The name is at most 64 bytes, up to the first `=`, which must fall in the first 65 bytes.
- The value is at most 1024 bytes and runs to the first `\n`.
- The value may contain `=`. It must not contain NUL.

**Known keys**: `chosen.*`, `boot=` (first one wins), `chainload=` (cannot be combined with `boot=`), `nvme.sart=`, `dcp.afk-live=`, `nvme.adopt=`, `display=`, `display2=`, `mitigations=`, `tso=`, `hib=`, `m1n1.config-lost=`. `aura.host-window=` is known only in DEBUGUSB builds and `macos=` only in SPTM_VIRT_ESP builds. Unknown keys are logged (`Unknown variable`) and skipped.

**`chosen.<prop>=<v>` handling**:
- These lines are kept in order in `chosen[]`, which holds 16 entries, and the **Stage 2 preset `chosen.asahi,m1n1-stage1-version=<own tag>` takes one** ([L236-245](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/payload.c#L236-L245)).
- Each is then applied with `kboot_set_chosen()`, which also holds 16 distinct names. The same name overwrites its slot, so the last one wins ([kboot.c L15006-15051](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L15006-L15051)).
- The DT property is the value bytes plus a NUL, verbatim ([L1626-1635](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L1626-L1635)).
- **Budget** (counts derived from source): b19 Stage 1 adds these chosen lines after the owner's: `m1n1-stage1-version`, `asahi,efi-system-partition`, `aurora,stage1-log`, `aurora,trial` (trial only), `aurora,measure-0`, `aurora,stage1-flavour`. That leaves **9 owner `chosen.*` lines** on a trial boot.
- **Overflow**: extra lines are dropped from the end, which means Stage 1's lines go first. The log shows `Too many chosen vars` and `config_lost` is set. If `efi-system-partition` is lost on a trial, `dt_check_trial_esp()` refuses the hand-off ([kboot.c L1261-1277](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L1261-L1277)), and the boot ends in the proxy, then a reboot.

**Malformed lines** (Confirmed):
- **A line with no `=` in its first 65 bytes, or a value over 1024 bytes**: the scan **stops there**. All later lines are lost, **including Stage 1's appended vars** (`aurora,trial`, `efi-system-partition`, `nvme.sart`, `dcp.afk-live`).
- **A stray NUL** (for example a trailing NUL terminator): same effect, because `strnlen` stops at it.
- **A blank line**: it is glued onto the next line's name, so that line is lost and `config_lost` is set ([L297-300](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/payload.c#L297-L300)).
- **Missing final `\n`**: Stage 1's first var is glued onto the value. With b19 that is `chosen.asahi,m1n1-stage1-version=1.0.0b19`, which then ends up inside `bootargs` if bootargs is the last line.
- **CRLF**: the `\r` stays in the value. In `boot=`, the last path then fails `valid_fat_path` and the boot fails. In `bootargs`, a trailing `\r` reaches Linux.
- **Spaces around `=`**: `chosen.bootargs =` creates a property literally named `bootargs `, so the kernel gets no command line from it.

### 4.3 `boot=` grammar (Confirmed)

Defined by [boot_spec.h L13-19](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_spec.h#L13-L19) and [boot_spec.c L17-74](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_spec.c#L17-L74):
- Form: `PARTUUID;kernel;dtb;initramfs[;initramfs...]`.
- 4 to 11 fields, none empty.
- `-` means "no initramfs" and is allowed only as the lone fourth field.
- At most 8 initramfs pieces. The value is 1 to 1024 bytes (`BOOT_SPEC_MAX`; longer gives `boot= is longer than 1024 bytes`).
- File names follow `valid_fat_path`; each file must be non-empty and at most 256 MiB.
- The PARTUUID is parsed by `Uuid::parse_str` (Rust). **Likely** case-insensitive; use lowercase hyphenated to be safe.

### 4.4 Kernel, DTB and initramfs checks (Confirmed)

[boot_storage.c L21-117, L162-243](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L21-L243):

**Kernel header**:
```c
    if (header->magic != 0x644d5241 || (header->flags & 1) || header->text_offset >= IMAGE_ALIGN ||
        (header->text_offset & (SZ_4K - 1)) || header->image_size < file_size ||
        header->image_size > IMAGE_CAP)
```
- The `ARM\x64` magic is required.
- The kernel must be little-endian.
- `text_offset` must be below 2 MiB and 4 KiB-aligned.
- `image_size` must be at least the file size and at most 512 MiB.
- The page-size and placement flag bits are **not** checked.

**Image.gz**: gzip is detected by `1f 8b` in a file of at least 18 bytes. `tinf_gzip_uncompress` must consume **the whole file**, so concatenated members or trailing padding are refused. It must produce exactly ISIZE bytes (ISIZE non-zero and no more than RAM, 512 MiB cap), and the result must pass the header check ([L54-84](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L54-L84)). Other compression formats and EFI zboot images are refused. Error text: `boot: kernel %s is not an arm64 Image or Image.gz that fits in RAM`.

**DTB**:
- It must pass `fdt_check_full`.
- `totalsize` must equal the file size exactly.
- The root `compatible` must include `apple,<lowercase ADT target-type>`, which is `apple,j716c` here (Likely, from target-type) ([L98-117](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L98-L117)).

**Initramfs**:
- Accepted formats: gzip (at least 18 bytes), zstd (`28 b5 2f fd`, new in b20, #678), or newc `070701`/`070702`. The old `070707` cpio format is refused ([boot_spec.c L76-89](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_spec.c#L76-L89)).
- Several pieces are joined on 4-byte boundaries.

### 4.5 Failure outcomes (Confirmed)

- **Stage 2 cannot start its payload**: `boot: internal storage load failed; returning to proxy`, then `proxy_fallback("no payload could be started")` ([b20 main.c L315](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/main.c#L315)).
- **Trial boot**: waits 15 s for a host, then reboots. The next boot takes the configured image because the marker is spent.
- **Plain boot**: Stage 2's boot watchdog keeps running: "this Mac restarts by itself within 178 s", and every boot fails the same way. That is a **reboot loop until the configured files are fixed**. The 10 s LAB recovery window in Stage 1 opens after such failures.

### 4.6 Measurements (Confirmed; Observed on this Mac)

- **`stage1 next-stage`**: SHA-256 of the whole Stage 2 file as read from the ESP, appended owner lines included. Stage 1's in-RAM vars are excluded. With an AURSIGT1 trailer, only the bytes it covers are hashed ([secboot.c L440-460](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/secboot.c#L440-L460)). On a trial boot this is the trial file's hash.
- **`stage2 esp-kernel`** and **`esp-dtb`**: SHA-256 of the **raw file bytes** (Image.gz compressed, not inflated). **`esp-initramfs`**: SHA-256 of what Linux receives, which is the single file, or the joined buffer with alignment padding when there are several pieces ([boot_storage.c L200-217](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L200-L217)).
- **Export**: `chosen.aurora,measure-N=stage;policy;component;verdict;keyid;secver;sha256` is passed between stages. Stage 2 exports `/chosen/aurora,boot-security/measurement@N` ([secboot.c L578-681](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/secboot.c#L578-L681)).
- **Not from aura**: the sysfs text format `stage2 off esp-kernel unsigned <hex>` comes from the kernel.

### 4.7 Where `aurora,trial` comes from, and the effective command line (Confirmed)

**`/chosen/aurora,trial`**:
- On a Stage 1 trial, it is the marker path exactly as written. It travels as `chosen.aurora,trial=<path>` from Stage 1 ([chainload.c L445](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/chainload.c#L445)).
- On a b20 `boot=` trial, it is the `kernel;dtb;initramfs` line ([boot_storage.c L270](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/boot_storage.c#L270)).
- iBoot's boot-args, including `aura-trial`, never reach Linux's `bootargs`.

**Effective command line under b20 on T6050**: `chosen.bootargs` value + `" idle=nop arm64.nowfxt"`. T6050 has locked system registers and is not one of the exempt chips ([kboot.c L1752-1761](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L1752-L1761); Observed). If MTE2 is present and the tag storage could **not** be reserved, `" arm64.nomte"` is also appended ([kboot_mte.c L158-173](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot_mte.c#L158-L173)). Here it was reserved (Observed).
```c
    if (!cpu_features->apple_sysregs_unlocked && chip_id != T8140 && chip_id != T8132 &&
        chip_id != T6040 && chip_id != T6041) {
        const char to_append_wfi[] = " idle=nop arm64.nowfxt";
```

---

## 5. Kernel compatibility checks in Stage 2

**What aura checks** (Confirmed, b20 and b23):
- The Image header and Image.gz strictness from section 4.4.
- DTB validity, exact size and `apple,<target-type>` compatible.
- Initramfs magic.
- Size caps.
- On confined Macs, CTXR window fit: [kboot.c L15655-15686](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L15655-L15686) moves the kernel into the execute window and refuses one that does not fit. **This Mac has a 128 MiB window (Observed)**, so `text_offset + image_size` must be at most `0x8000000`. The initrd and DT must not overlap the window.
  ```c
      if (!image_size || image_size > size || text_offset > size - image_size)
          bail("kboot: kernel (offset 0x%lx size 0x%lx) does not fit the CTXR exec window\n",
  ```

**What aura does not check** (Confirmed by grep of b20 and b23 source, tools and docs): any `dtb-abi`, kernel version, page size (16 KiB), `CONFIG_ARM64_CTXR_EXECMEM`, or kernel feature flag.
- The window is published as `/chosen/aurora,ctxr-exec-window` ([kboot.c L733-752](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L733-L752)). The kernel must confine its executable memory itself ("With CONFIG_ARM64_CTXR_EXECMEM the kernel confines all of its executable code ... to it").
- A T6050 secondary that fetches outside CTXR_D "hangs instead of faulting" ([ctxr_exec.c L105-114](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/ctxr_exec.c#L105-L114)).
- **Likely**: a kernel built without `CONFIG_ARM64_CTXR_EXECMEM` boots under aura and then fails later, for example on module text. The linux-aurora PKGBUILD treats `aurora-ctxr-execmem` and the dtb-abi gate as **packaging** requirements, not aura ones.

**What could make a newer kernel fail under b20 but not b23**:
1. **Renamed `/chosen` properties (Likely the main risk).**
   - b20 publishes `asahi,efi-system-partition`, `asahi,t6050-dcp-handoff`, `asahi,m1n1-stage{1,2}-version` and so on.
   - b21+ publishes `aurora,*` as the primary names, with `asahi,*` aliases until 2027-02-28 ([b23 kboot_legacy.c L3-36](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot_legacy.c#L3-L36), [b23 kboot.c L15519-15545](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot.c#L15519-L15545), [L16317-16334](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot.c#L16317-L16334)).
   - A kernel or userspace that reads only `aurora,t6050-*`, `aurora,efi-system-partition` and similar finds nothing under b20. **Unknown**: whether current kernels read only the new names.
2. **DCP image pins (Confirmed).**
   - b20 knows the T6050 DCP UUIDs for 27.0, 27.2 (K116s and J775c) and 27.3b1 ([b20 kboot_display_handoff.c L5126-5152](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot_display_handoff.c#L5126-L5152)).
   - b21+ adds the 27.2.1 images `F8CA9020-…` (26B8132) and `F7A23EEA-…` (26B131) ([b23 L5350-5375](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot_display_handoff.c#L5350-L5375)).
   - On 27.2.1 firmware, b20 Likely publishes `refused`, so there is no DCP hand-off. This depends on firmware, not on the kernel. This Mac is on 27.2 and shows `published`.
3. **GPU hand-off properties (Unknown impact).** b21.2+ derives the T6050 GPU spans from ADT/DT and adds a generic `apple,gpu-handoff-version` (#874/#875/#879). A kernel that requires them gets older properties under b20.
4. **Not failure causes** (Confirmed):
   - The b20 `idle=nop arm64.nowfxt` append. Current kernels ignore `idle=nop` (#453 commit `ab6c1339`: "an idle=nop that an older loader still passes is ignored").
   - The `arm64.nomte` append, which does not apply here.
5. **Reverse risk (Confirmed).** b22+ Stage 2 no longer appends `arm64.nomte` when tag storage is missing ([b23 kboot_mte.c L159-182](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot_mte.c#L159-L182)), and b22 attaches the SEP by default. That is relevant only to older kernels.

---

## 6. Changes in b21 to b23 relevant to trials, J716c/T6050, DCP hand-off and deep sleep

Release membership below comes from `git merge-base --is-ancestor` and the release notes.

| Change | In | Effect |
|---|---|---|
| **#671** `2fc0ac91` withhold `aurora,s2r-mailbox` on raw boots of execute-window chips | **b20+** (already in this Stage 2) | Sets `aurora,s2r-unavailable = "raw boot of an execute-window chip: S2R requires Mach-O Stage 1"` when the chip is listed in `data/execute-window.json` (0x6040-0x6fff includes T6050) and no CTXR window exists ([b20 kboot.c L781-791](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/kboot.c#L781-L791); same in [b23 L690-720](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot.c#L690-L720)). **Observed: not triggered on this Mac**, because the window is present and the mailbox is published. |
| **#828** `d86b7d2d` `boot=` trials enable trial mode, arm the trial watchdog and set the ESP name | b22, b23 (not any b21.x) | Fixes section 2.6. In b23 a validated `boot=` trial calls `kboot_set_chosen("asahi,efi-system-partition", uuid)`, `boot_options_set_trial(true)` and `wdt_arm_trial()` ([b23 boot_storage.c L275-281](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/boot_storage.c#L275-L281)). |
| **#708** `ac704b98` `aurora,*` `/chosen` names with `asahi,*` aliases | b21+ | The trial ESP check reads `aurora,efi-system-partition` ([b23 kboot.c L1197-1207](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/src/kboot.c#L1197-L1207)). Stage 1's `asahi,` var is normalized. The status property becomes `aurora,t6050-dcp-handoff`. |
| **#453** `f80f975f` stop appending `idle=nop arm64.nowfxt` | b21+ | `bootargs` passes through unchanged |
| **#748** `4c41805a` T6050 27.2.1 DCP image pins | b21+ | See section 5, item 2 |
| **#796** `fea190c9` T6050 HDMI fixed route on a hybrid engine | b21+ | External display only |
| **#797** `e22f3164` `ctxr_range()` checks `ACC_CTXR_*_CTL_EL2` policy bits | b21+ | Can change which ranges count as active. **Unknown** effect on J716c's window and S2R decision. |
| **#802 / #804** slim Stage 1, `STAGE1_DISPLAY` | b21 and b23 Stage 1 | Applies only if Stage 1 is re-enrolled. b23 Stage 1 needs firmware 27.2+. |
| **#874 / #875 / #879** T6050 GPU spans from ADT/DT; `apple,gpu-handoff-version` | b21.2+, b22+ | GPU hand-off |
| **#855** `69e103dd` keep the inherited T6050 scanout; validate multi-IOMMU simplefb | b22+ | Fixes "Stage 2 trial commits to hang until rollback" on **panel-less** T6050 boards (J775c). Likely not J716c. |
| **#680** `b4bc49b2` Stage 2 leaves `bootargs` alone when MTE is off | b22+ | No effect here (tag storage is reserved) |
| **#873** ESP log checkpoints | b22/b23 | Stage 2 writes up to 64 KiB **in place** into an existing preallocated `headless/aura.log`, at several checkpoints and on failure. It does nothing if the file is absent ([b23 chainload.rs L432-436](https://github.com/aurora-silicon/aura/blob/11f47bfdc777da4dbbc44524ffe83883099c4c5e/rust/src/chainload.rs#L432-L436); `--features esp_log` is set for ESP Stage 2 builds in b23 `Makefile` L243-245). This is a second aura disk write. |
| **#883 / #890 / #904 / #906** measured boot always on; SEP hand-off only when the kernel advertises it | b22 (Touch ID regression), fixed in b23 | Measurement records and SEP behavior |

**Unchanged in trial logic from b19/b20 to b23** (Confirmed by diff):
- `trial.rs` (apart from test strings)
- the Stage 1 trial flow in `chainload.c`
- `wdt.c` and `wdt.h`
- `proxy_fallback.c`
- `stage1_config.c`
- the `boot=` grammar in `boot_spec.c`
- the kernel, DTB and initramfs checks in `boot_storage.c` (apart from the #828 and #873 additions)

---

## 7. Implications for an installer

**Order of operations for a Stage 2 trial (b19 Stage 1):**
1. Write the trial Stage 2 to a new file, for example `aurora/stage2-try.bin`: image bytes plus config lines. `fsync` the file and the directory. Read it back and check its SHA-256. That value is what `measurement@0` will show on the trial boot.
2. Only then write `aura-try`. If a marker exists, remove it or overwrite it first, and never leave an armed marker that names a file you are about to replace.
   - Write a temporary file whose name does **not** match `aura-try` case-insensitively, `fsync` it, rename it over `aura-try`, then `fsync` the root directory.
3. After the reboot, check `/proc/device-tree/chosen/aurora,trial`:
   - Equal to your path: you are in the trial.
   - Absent: read the marker.
     - Still `armed` means Stage 1 ignored it: bad format, path, size or alignment, or the spend failed. **Disarm it.** A `;`-style armed line would otherwise be taken by Stage 2 as an unwatched `boot=` trial.
     - `spent` means the trial fell back: the file failed to read or place, or the image crashed and the watchdog reset the Mac.
4. Commit by replacing the configured Stage 2 file: temp file, `fsync`, rename, `fsync` the directory. Aura never cleans up `spent` markers; delete them yourself if you want.
5. Do not run a second tool, such as the distribution's `update-aura`, that also manages `aura-try`.

**Torn writes:**
- **Aura's side**: atomic per 4 KiB LBA. The spend completes (write, flush, read-back) before the trial image is read, so the trial image boots at most once per armed marker.
- **The OS's side** (FAT has no journal):

| What survives power loss | Stage 1 outcome |
|---|---|
| zero-length or short file | ignored |
| new data with the old size, truncated with no final `\n` | ignored |
| new data shorter than the old size, so old tail bytes remain | accepted (trailing bytes are ignored) |
| old `spent` content | ignored |
| old `armed` content | **the old trial runs** |

- Because of the last row, the only dangerous leftover is an older *armed* marker. Disarm before changing the files a marker names.
- Also note: after a spend, the file's **mtime and size do not change**. Detect consumption only by its content.

**What a malformed marker does:**
- Never spent and boots the configured image (section 2.2), with three exceptions:
  - A path of 128 bytes or more is spent and wasted.
  - Read errors after the spend fall back to the configured image.
  - A `;`-style line is ignored by Stage 1 and consumed by a b20 Stage 2 as a `boot=` trial **without a watchdog**.
- `armed\r\n` is silently ignored. `armed\n<path>\r\n` stays armed forever and logs `ignoring an invalid path` on every boot.

**Safe marker content:**
- Exactly `b"armed\n" + path + b"\n"`: LF only, no BOM, no NUL, nothing else needed.
- Total size between 8 and 4096 bytes; keep it under about 150.
- It must be a regular file at the ESP root.
- Its first cluster must be 4 KiB-aligned in the partition. That is Likely always true on this 4 KiB-LBA NVMe; Stage 1 logs `not block aligned` otherwise.

**Path rules:**
- At most 127 bytes.
- Printable ASCII 0x20-0x7e except `;` and `\`.
- No leading or trailing `/`, no `//`, no `.` or `..` components.
- Any prefix is accepted; `aurora/` is not required.
- Matching is case-insensitive, and the name must not be ambiguous within its directory.
- The target must be non-empty and at most 256 MiB, and every directory on the way must exist.
- The embedded Stage 1 config path is a different limit: up to 191 bytes, with the same character rules ([stage1_config.c L46-79](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/stage1_config.c#L46-L79)).

**Config lines and bootargs limits (b20 Stage 2):**
- Every line is `name=value\n`, with no spaces around `=`, no blank lines, no comments, no CR and no NUL, **including after the last line**.
- Name at most 64 bytes, value at most 1024 bytes. That is the `chosen.bootargs` limit.
- Put `boot=` first, at most 1024 bytes and 4 to 11 fields.
- At most 9 owner `chosen.*` lines.
- Expect Linux to see `bootargs + " idle=nop arm64.nowfxt"` under b20, and `bootargs` verbatim under b21+.

**Kernel payload:**
- `Image` or a single-member `Image.gz` with no trailing bytes, `image_size` at most 512 MiB.
- On this Mac, `text_offset + image_size` must also be at most 128 MiB (the CTXR window) and the kernel must be built with `CONFIG_ARM64_CTXR_EXECMEM`. The latter is not checked by aura.
- DTB `totalsize` equal to the file size, with root compatible `apple,j716c`.
- Initramfs gzip, zstd or newc. Each file at most 256 MiB.

**Watchdog:**
- A trial kernel must have the WD2-aware `apple-watchdog` driver feeding the watchdog within 178 s of Stage 2's jump. On this Mac it is built in and bound (Observed).
- Validate with a trial that stays up for more than 3 minutes.
- If the ADT layout refuses arming, the trial has **no watchdog** and a hang needs the power button. Check the Stage 1/Stage 2 log for `WDT: could not arm`.

**Failure costs:**
- A broken *configured* Stage 2 or `boot=` set gives a reboot loop about every 178 s, with a 10 s LAB recovery window. Keep the configured files untouched until a trial has proven the new ones.
- Never put `aura-trial` (or other `aura-*` tokens) into NVRAM boot-args. `aura-trial` there disables marker handling and puts every boot under the trial watchdog.
- Do not leave an `aura-proxy` file at the ESP root; it adds a 15 s wait.
- With b23 Stage 2, do not create `headless/aura.log` unless you want aura to write into it.

---

## Appendix A: model for the simulator (derived from the code above)

```text
STAGE1_b19(esp, iboot_cmdline, prev_boot_failed_early):
  wd := arm(178) or NONE                                   # boot watchdog
  if LAB and prev_boot_failed_early: host_window(10 s)
  m := first root regular file named ci("aura-try")
  trial := None
  if m and 8 <= m.size <= 4096 and readable(m):
    d := m.bytes
    if d[0:6] == "armed\n" and "\n" in d[6:] and utf8(p := d[6:index("\n",6)]):
      if valid_fat_path(p) and aligned4k(m.first_cluster):
        if spend(m):                                  # d[0:6] := "spent\n" in place; flush; read back
          if len(p) <= 127 and readable_regular(p) and 0 < size(p) <= 256MiB: trial := p
        # spend failure / NVMe timeout -> configured image, marker state indeterminate
  img := trial ? read(trial) : read(config.path)        # configured read failure -> Stage 1 failure path
  if exists ci("aura-proxy"): host_window(15 s)
  if trial and append(iboot_cmdline, "aura-trial") fails: trial := None; img := read(config.path)
  vars += [stage1-version, efi-system-partition, nvme.sart, (host-window), stage1-log, (afk),
           trial ? "chosen.aurora,trial="+trial, measure-0(sha256(img file bytes)), stage1-flavour]
  if place(img) fails and trial: drop trial; place(read(config.path))
  if trial: wd := arm(178) fresh               # else boot watchdog keeps running into Stage 2
  jump(img bytes + join(v+"\n" for v in vars) + zeros)

STAGE2_b20(ram):
  trial := "aura-trial" in iboot_cmdline
  wd := arm(178) or NONE   (trial or not; a debug plain boot does not arm)
  parse lines until 4 zero bytes / unreadable line (rules in section 4.2); boot := first boot=
  if not trial and armed marker with valid ";"-line: spend; use it as boot=; chosen.aurora,trial := line  # no WD in b20
  load files; checks (section 4.4); measure esp-kernel/esp-dtb/esp-initramfs
  bootargs := chosen.bootargs + " idle=nop arm64.nowfxt" [+ " arm64.nomte" if tag storage not reserved]
  if trial and no chosen asahi,efi-system-partition: fail
  if CTXR window: require text_offset+image_size <= window (128 MiB here); move kernel
  on failure: trial -> wait 15 s, reboot (next boot: configured) ; plain -> proxy, reboot by WD (<=178 s), loop
  hand-off: trial -> arm(178) fresh, kernel must adopt ; plain -> disarm
```
