# Job 104 — J716c Omarchy RAM root with the speaker protection stack, for kit v9

[Job 103](../103-j716c-v8-root/README.md)'s root, extended with the community's speaker
protection for this Mac and locked so that a boot never plays through the speakers on its own.
The assembly VM has no network and mounts every input share read-only.

## Why a new root

On the 16-inch M5 Max the kernel keeps the six speaker amplifiers muted and refuses speaker
playback until a protection engine owns its "Speaker Protection" lease. The engine is
[speakerguardd 2](https://github.com/aurora-silicon/speakerguardd) (MIT, alpha), which lists this
model. It needs packages with units, an LV2 plugin and a patched PipeWire, so they are installed
with a real package transaction and not added as loose files.

## What changes from job 103

| Part | Job 103 (kit v8) | Job 104 (kit v9) |
| --- | --- | --- |
| PipeWire | stock 1.6.9 (8 split packages) | Aurora's 1.6.11-2.3 build of the same 8 packages. Its `pipewire-audio` provides `pipewire-speaker-graph=2`, which the engine requires. |
| `spandsp` | 0.0.6-7 | 3.1.1-1: Aurora's `pipewire-audio` is built against `libspandsp.so=4-64`. Only the stock `pipewire-audio` used the old one. |
| ALSA tools | `alsa-utils` | `alsa-utils-aurora`, which leaves controls locked by another process alone. It replaces `alsa-utils`; nothing else is removed. |
| Audio profiles | none (kit v9 first added the UCM files loosely) | `alsa-ucm-conf-aurora` and `aurora-audio`, as packages |
| Speaker protection | none | `speakerguardd-v2` 1.0.0alpha.2-20 with `bankstown`, `triforce-lv2` and `lsp-plugins-lv2` |
| Tuning collector | none | `aurora-speaker-upgrade`, with `python-cryptography`, `python-cffi`, `python-pycparser` and `lzfse` |
| `cryptography` files | none | The Arch Linux ARM `python-cryptography` 51.0.0-1 is built against OpenSSL 4 and does not say so; this root has OpenSSL 3.6. The package stays installed, and its files are replaced by the same version's official [PyPI wheel](https://pypi.org/project/cryptography/51.0.0/), which carries its own OpenSSL. |

Everything else is job 103's root, unpacked from its own output.

## Locked by default

The engine package enables itself through links inside `/usr/lib/systemd`, for the system and
for every PipeWire session. The collector is enabled by a preset, and this image's empty
`/etc/machine-id` makes every boot a first boot, so systemd applies presets at each boot. The
job therefore:

- installs with install scripts off (`--noscriptlet`), so no preset or migration runs at build
  time;
- lists every unit the speaker packages ship and requires that list to be the ten units it
  expects (eight system units, two user units);
- masks each of them with a link to `/dev/null` under `/etc/systemd/system` or
  `/etc/systemd/user`;
- applies the collector's preset the way a first boot would and checks that the unit is still
  masked;
- checks that the root holds no tuning, calibration or provisioning record.

Only the staged speaker test lifts the masks, in the RAM session, one stage at a time.

## Inputs

`artifacts.sha256` pins every input by SHA-256, with paths as the VM sees them. The host shares:

- `build/j716c-v8-root-v1/job/out/` (`v8root`): job 103's root;
- `build/j716c-31az-inputs/` (`gfx`): Aurora's
  [public packaging key](https://github.com/aurora-silicon/alarm-aurora/blob/3a17298c9d6f49be16d8f492beb35eaeb4b06ad9/keys/aurora-alarm.asc);
- `build/j716c-v9-speaker-inputs/` (`spk`): 15 Aurora packages from
  [Aurora ALARM testing-20261202.3](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261202.3)
  and four packages from the
  [Arch Linux ARM extra repository](https://ca.us.mirror.archlinuxarm.org/aarch64/extra/) (three
  Python packages and `spandsp`), each with its detached signature;
- `build/j716c-v9-inputs/` (`v9`): `aurora-audio` and `alsa-ucm-conf-aurora` with their
  signatures. The same builds of every speaker package are listed in testing-20261203.1, where
  this `aurora-audio` build comes from.

The `spk` share also holds the `cryptography` wheel, pinned to the SHA-256 PyPI publishes for it.

The guest checks the pinned hashes, then each package's signature against a pinned full
fingerprint: Aurora's key for the Aurora packages, the Arch Linux ARM build key for the others.

## Run

```sh
python3 -I -B virtualization/jobs/104-j716c-v9-speaker-root/run-host.py j716c-v9-speaker-root-v1
```

The private archive `omarchy-v9.cpio.zst`, its digest, the package, signature and unit records
and the build log land under `build/<run>/job/out/`. The archive is a test artifact. Hardware
qualification and the staged speaker test are covered by the kit v9 note.

## Preflight

The staged speaker test's first stage runs the community's tuning collector on the Mac. It
fetches this model's tuning from Apple's pinned restore image and binds it to the unit. The
preflight runs the same programs from this job's root in the VM first, so a refusal shows before
a boot:

```sh
python3 -I -B virtualization/jobs/104-j716c-v9-speaker-root/make_preflight_adt.py build/j716c-v9-speaker-preflight-inputs
python3 -I -B virtualization/jobs/104-j716c-v9-speaker-root/run-preflight-host.py <root run> j716c-v9-speaker-preflight-v1
python3 -I -B virtualization/jobs/104-j716c-v9-speaker-root/run-preflight-host.py <root run> j716c-v9-speaker-preflight-v2 --bundle-from j716c-v9-speaker-preflight-v1
```

- `make_preflight_adt.py` runs on macOS on this Mac. It writes the smallest device tree the
  collector accepts: this Mac's board, acoustic ID and speaker calibration from the I/O
  registry, and a made-up serial number. The real serial number is never read.
- The first run is the one step in this repository with the network on. The guest
  (`preflight.sh`) collects with `--ipsw` set to the Lab's own build (26B131), about 26 MB by
  HTTPS ranges from Apple's CDN and key service, through the VM's NAT. It keeps the bundle
  privately in the run's output.
- A run with `--bundle-from` unpacks that kept bundle instead, with the network off. Use it
  after any change to the root, the kit's device tree or the staged test.

Both kinds of run then check, in a chroot of the root:

| Check | What must hold |
| --- | --- |
| Tuning reader | `identify`, `validate`, `compile` and `voicing-check` pass: a verified bundle for board `j716c`, acoustic ID 41, macOS build 26B131, bound to the (stand-in) unit. |
| Engine's gate | `speakerguardd-gate prepare` finds nothing wrong with the board or the tuning. In a VM its only objection is the missing sound card. |
| Engine's wiring | `wiring.py describe` on the kit's device tree and the tuning gives machine `j716`, card `AppleJ716`, six amplifiers, twelve sense channels and the `6ch-vi` plugin. |
| Engine's provisioning | `speakerguardd-provision run`, started as the staged test starts it, passes provenance, policy and compilation, and stops with one reason: no sound card. |
| Kit's locked default | The kit's WirePlumber rules equal the ones the engine generates for this card, the kit's marker is the path this root's audio profile checks, and `ilinux-speaker-test status` sees ten masked units. |
| Sound service | PipeWire and WirePlumber start as the desktop account with the new packages and the kit's rules in place, and stay up. A VM has no sound card, so this shows that the configuration loads. |

The device tree in the chroot is the one kit v9 boots with (`desktop_dt.py`), with the two
values the boot loader adds on the Mac filled in from the stand-ins: the serial number and the
speaker ID. No output of a run names the unit, not even the stand-in's hash.

What the preflight cannot show is everything that needs the sound card: the engine's silent
wiring test, the lease, and sound. Those are the staged test's stages on the Mac.
