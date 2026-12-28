# Updates without worry

Use Omarchy's normal update: the update icon in the bar, or `omarchy update`. The rest happens by itself.

| When | What happens |
|---|---|
| Right before the first package changes | A complete copy of the system and of the home folder (a second, no space at first). No copy, no update |
| While packages change | **The untouched copy is what the Mac would start.** A power cut or crash in the middle means: next start is the complete old system, with a message |
| All packages in | The main programs are tried. Only if they run does the updated system become the one that starts |
| If a package wants to change the kernel or startup files | The update stops with nothing changed. They are set up by hand on this Mac |
| Next start | Compares the desktop with before: bar, dock, full-screen strip, screen, every shortcut, browser, ten default apps. A message says "as before" or lists what differs |
| No desktop within 90 s | The old system and the old desktop settings come back by themselves |
| Black screen although everything runs | Turn the Mac off and on; the third unfinished start goes back. Normal restarts and signing out do not count |
| The copy is from before our own kernel | Going back also chooses kernel 58, because that copy has no drivers for the new one |
| Something else is worse | `eyelinux-update back`: system and desktop settings as before the update. Documents, projects and browser stay as they are now |

Restart after an update before starting the next one; it says so if forgotten.

`eyelinux-update` shows the state, `eyelinux-update settings` what the update changed in the desktop settings, `settings back` returns only those (the replaced ones are kept in `~/.local/state/eyelinux-update`).

The two latest copies are kept. Deleted files keep using space until their copy goes. This is not a backup: a broken drive takes the copies along.

**What it cannot promise:** a program that got worse is noticed by the owner, not by this. New Omarchy versions may add things to the desktop; the comparison names changed shortcuts, not new looks. Kernel updates are separate and done together with Claude. Do not use `omarchy refresh pacman` or change the update channel: that drops the source speaker protection comes from (an update would then stop, not break).

## Tested December 25, 2026, in a private copy (`lab.sh`, `switch-lab.sh`)

| Test | Result |
|---|---|
| Real `omarchy update` (4.6 r9632 to r9637, tools included), restart | "same as before" |
| Everything killed in the middle of the package changes | next start: complete old system and a message; the update then worked at the second try |
| A main program broken by the update | not taken, old system starts |
| Desktop cannot start | back by itself, damaged bar setting repaired, a document written later kept |
| Three quick restarts, signing out after 16 s | nothing taken back |
| Second update without a restart | refused, nothing changed |
| Touch ID's saved state on an update, a cut update and a return (made-up files) | always moves as a whole to the system that runs, never an older copy back |
| The same with the real files, December 26 | moved from the 4.0 system, all 8 identical, reader ready, finger known |
| Package with a file in `/boot`; one that only names the folder | refused; allowed |
| `eyelinux-update back` right after the switch from 4.0 | old system complete, desktop settings identical, Touch ID files untouched |

Not tested: a real power cut of the drive itself.

`fit.sh in|out FOLDER` installs or removes it.
