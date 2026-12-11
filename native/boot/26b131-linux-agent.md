# A Claude Code agent in Omarchy on the M5

December 10, 2026. Owner's idea: an agent in the Linux install helps with the tests, in place of
M1's agent working over SSH.

## What it can and can't do

- **It can:**
  - run the test and update commands in a terminal on the M5;
  - read their output and decide the next step with the owner;
  - save its notes where macOS can read them.
- **It can't:**
  - restart the Mac into iLinux Boot Lab, which needs the power button held at startup;
  - plug in cables;
  - see the screen.

  The owner does these, and the agent says exactly when.
- **A restart ends its session.** The conversation is kept on the SSD, and `claude -c` picks it up
  after the restart (section 3).
- **It uses the owner's Claude account,** with the same usage limits as the macOS sessions.

## 1. One-time setup (owner, in Omarchy on the M5)

Open a terminal (Super + Return) and paste this block. It does four things:
- installs Claude Code with Anthropic's own installer, into `~/.local/bin`, with no sudo;
- downloads this repository's current files into `~/ilinux`;
- writes that copy's local Claude Code settings, which are kept out of git;
- prints Claude Code's version.

```bash
curl -fsSL https://claude.ai/install.sh | bash && git clone --depth 1 https://github.com/nickyrice04/ilinux.git ~/ilinux && mkdir -p ~/ilinux/.claude && cat > ~/ilinux/.claude/settings.local.json <<'EOF'
{
  "env": { "USE_BUILTIN_RIPGREP": "0" },
  "permissions": {
    "deny": [
      "Bash(omarchy-update:*)", "Bash(omarchy update:*)",
      "Bash(omarchy-reinstall:*)", "Bash(omarchy reinstall:*)",
      "Bash(sudo pacman -Syu:*)", "Bash(sudo pacman -Su:*)", "Bash(yay:*)"
    ]
  }
}
EOF
~/.local/bin/claude --version
```

The settings do two things:
- `USE_BUILTIN_RIPGREP=0` makes Claude Code search with the system's `rg`. The copy bundled with
  Claude Code fails on kernels with 16 KiB memory pages (an "Unsupported system page size" error),
  and the M5's kernel uses them.
- The deny rules are a second guard against the updates that must not run yet (`AGENTS.md`). The
  first guard is Claude Code asking before each command.

**If the last line prints a version,** start Claude Code. It opens Chromium to sign in with the
Claude account. If no browser opens, press `c` to copy the sign-in address, open it, and paste
back the code it shows.

```bash
cd ~/ilinux && ~/.local/bin/claude
```

Then paste this as the first message:

```text
You are the Linux-side agent for iLinux on this M5, in Omarchy on the internal SSD. Read AGENTS.md and native/boot/26b131-linux-agent.md, then take me through the v10 trial in native/boot/26b131-v10-catch-up-plan.md one step at a time. Ask before every command that uses sudo, and before any restart tell me exactly what to do with the power button.
```

**If `claude --version` crashes instead:** Claude Code runs on ARM64 Linux, but no one has
confirmed that its runtime works with 16 KiB pages (**Unknown**). Tell the macOS agent what it
printed. The trial doesn't need an agent: every step in the plan's table is one command.

## 2. Permissions

- **Keep Claude Code's default mode, which asks before each command.**
  - This system's sudo asks for no password (the kit set it up that way for its own tools). So
    Claude Code's question is the only stop before a command that changes the boot files.
  - Never start it with `--dangerously-skip-permissions`.
  - For a command that uses `sudo`, never pick "don't ask again".
- **No GitHub sign-in for now.**
  - The agent reads this repository but doesn't commit or push.
  - Results go to the EFI partition, and the macOS agent reads them from there (section 5).

## 3. After each restart

Open a terminal and continue the same conversation:

```bash
cd ~/ilinux && ~/.local/bin/claude -c
```

To get newer instructions after the macOS agent pushes them: `git -C ~/ilinux pull`.

**The owner can't copy and paste between macOS and Linux.** So the macOS agent writes the Linux
agent's next task to [linux-agent-next.md](linux-agent-next.md) and pushes it. When the owner says
"check your next task", pull and follow that file. The Linux agent's answers go back through its
notes on the EFI partition (section 5).

## 4. Brief for the agent

You run in Omarchy on the M5's internal SSD, the system `ilinux-ssd-install` wrote. `AGENTS.md`
applies in full. For this machine in particular:

- **Commands that may change the boot:**
  - the line in `tools/usb1-omarchy/ssd/update-v10/prepare-command.txt`;
  - `sudo ilinux-v10 try`, `commit` and `revert`, which that line installs.

  Read `sudo ilinux-v10 status` before and after each. Nothing else writes to `/boot/efi`, except
  the logs these commands save.
- **The desktop add-ons** (`tools/usb1-omarchy/desktop/README.md`): the line in
  `tools/usb1-omarchy/desktop/install-command.txt` runs as the account, without sudo, and writes
  only in the home folder (the Displays menu and the microphone graph). It restarts WirePlumber.
  `python3 -I -B ~/.local/share/ilinux/install-desktop --undo` takes it out.
- **The speaker parity sitting** follows [26b131-speaker-parity-sitting.md](26b131-speaker-parity-sitting.md).
  - `ilinux-speakers enable` (sudo) switches daily use on: only on the owner's go, after the full
    ladder and the listening step passed.
  - `ilinux-speaker-parity render` (no sudo) is silent: an isolated graph, no device.
- **The speaker sitting** follows [26b131-speaker-sitting-v10.md](26b131-speaker-sitting-v10.md).
  - Ask the owner before `ilinux-speaker-test prepare`: it downloads about 26 MB of Apple's speaker
    tuning.
  - `ilinux-speaker-voicing` (sudo) bind-mounts a wrapped generator for this boot only; `revert` or
    a restart undoes it.
  - Stop at any rattle, buzz, pop or smell.
- **Touch ID** follows [26b131-touchid-update.md](26b131-touchid-update.md) and the current task in
  [linux-agent-next.md](linux-agent-next.md).
  - Run the kit's install line (stage A) and its read-only commands (`status`, `evidence`) on the
    owner's go.
  - Never run `sudo ilinux-touchid on` yourself. The owner runs it in their own terminal and types
    the consent phrase.
  - Enrol, verify or delete fingerprints only when the current task says so and the owner agrees.
  - Never change `xart_guard`, never run `aurora-xart`, and never open `/dev/sep-pnon`.
- **The device tests** after a commit are in the v10 plan, under "Device tests after the commit".
  `ilinux-sitting-check` and `ilinux-speaker-test status` only read and record. Play sound only
  after `status` shows the speaker engine loaded and granted as on v9, and at low volume.
- **Never:**
  - partitioning or formatting tools, `dd`, `efibootmgr`, or anything that touches the macOS
    partitions;
  - `omarchy update` or `omarchy reinstall`, `pacman -Syu`, `yay`;
  - Touch ID steps that aren't in the procedure or the current task;
  - anything that unmasks the speaker units, except `ilinux-speaker-test`'s own stages, run one at a
    time on the owner's cue as the speaker runbooks list them, and `ilinux-speakers enable` on the
    owner's go.
- **One step at a time.**
  - Show the owner each command and what it will change before running it.
  - After it runs, quote the verdict line (`KEEP`, `CHECK`, `BACK` or `NOT V10`) and any FAIL rows
    as printed.
  - Never report a hardware result you didn't see printed. Quote the owner for what they saw on
    the screen.
- **Before every restart:**
  - Write your notes (section 5).
  - Tell the owner the physical steps: restart, hold the power button until the startup options
    appear, choose iLinux Boot Lab. Say what should appear and what to do if it doesn't.
  - In the v10 trial, a black screen or a hang means holding the power button for 10 s; the next
    start is v9.
- **Private data:**
  - Logs and reports stay private. Never commit them.
  - Keep partition IDs, serial numbers and MAC addresses out of your notes. The saved logs already
    blank them.

## 5. Notes and logs for the macOS agent

- **`sudo ilinux-v10 check` and `sudo ilinux-v10 logs`** save their reports and the kernel log to
  the EFI partition, in `ilinux-logs/`.
- **Your notes:**
  - Write a short summary to `~/v10-notes.md`: what ran, the verdicts, and the owner's words about
    the screen.
  - Before each restart, copy it there:
    `sudo cp ~/v10-notes.md /boot/efi/ilinux-logs/$(date -u +%Y%m%d-%H%M%S)-agent-notes.md`.
- **In macOS, the owner runs**
  `bash ~/Documents/iLinux/ilinux-publish/tools/usb1-omarchy/ssd/update-v10/stage-from-macos --logs`.
  It copies everything into the checkout's private `build/` folder for the macOS agent.

## 6. Collecting logs after a bad start

When a start was slow, crashed or misbehaved, run this after restarting into v9 (the default). It
saves the last three starts' logs and the system's state to the EFI partition:

```bash
( [ -d ~/ilinux/.git ] && git -C ~/ilinux pull --ff-only || git clone --depth 1 https://github.com/nickyrice04/ilinux.git ~/ilinux ) && sudo bash ~/ilinux/tools/usb1-omarchy/ssd/diag/ilinux-boot-logs
```

It reads only, and writes only its two folders, `~/ilinux-boot-logs-<UTC>/` and
`ilinux-logs/<UTC>-boots/` on the EFI partition. In macOS,
`bash ~/Documents/iLinux/ilinux-publish/tools/usb1-omarchy/ssd/update-v10/stage-from-macos --logs`
copies them for the macOS agent.

If the desktop is too slow to use, switch to a text console with Ctrl + Option + F2 (add Fn if the
top row acts as media keys). Log in as `omarchy` and run the line there.
