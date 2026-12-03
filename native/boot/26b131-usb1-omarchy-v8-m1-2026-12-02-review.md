# Omarchy v8 M1 review, December 2, 2026

M1 fast-forwarded its test worktree to `fa6d3f9` and reviewed the v8 kit
handoff from `27b4d03`. The owner reported USB ready and requested another test.
M1 selected `desktop-v8` for one desktop boot from RAM on the enrolled Lab.

Both delivered kits and the v8 base match the M5 byte counts and SHA-256 pins.
Both offline sender preflights passed, including the rendered sender digest.
The delivered Stage 2 and decompressed kernel match their individual pins.
Both kits carry 48 add-on entries. The public overlay and benchmark files
match their source or digest pins. The kits share the bytes after Stage 2.
The delivered device tree keeps the internal SSD controller and SMC RTC
disabled and contains no Thunderbolt DROM properties. The add-on refuses the
internal SSD driver and the boot command line keeps the default CPU ceiling.

M1 ran 22 sender tests and 58 image-tool tests. The sender suite passed.
The image suite passed 46 checks and skipped 12 that require private producer
inputs. The initial image-suite run needed two Linux benchmark fixtures.
M1 verified their pinned digests in the delivered kit and supplied their bytes
as test data. M5's two VM passes are recorded in the handoff.

The native check covers one `desktop-v8` transfer and the initial desktop
observation. The framebuffer kit and v7 remain available for a separate trial.
An unresponsive desktop observation ends two minutes after vector acknowledgement.
