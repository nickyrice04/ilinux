#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for the staged speaker test. Inputs are synthetic: a telemetry page built from the
layout the tool documents, control listings in amixer's format, and temporary directories."""
from importlib.machinery import SourceFileLoader
import importlib.util
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_loader = SourceFileLoader("ilinux_speaker_test", str(HERE.parent / "overlay-root/usr/local/bin/ilinux-speaker-test"))
_spec = importlib.util.spec_from_loader("ilinux_speaker_test", _loader)
tool = importlib.util.module_from_spec(_spec)
_loader.exec_module(tool)

NOW = 1_000_000_000_000


def kit_file(relative):
    """One of the kit's own files: in the add-on overlay, or beside these tests until it is registered there."""
    for base in (HERE.parent / "overlay-root", HERE / "overlay-root"):
        if (base / relative).is_file():
            return base / relative
    raise FileNotFoundError(relative)


def speaker(model=50.0, sensed=48.0, fresh=True, ohm=3.9, gain=1.0, power=0.1):
    """One 108-byte channel record, in the engine's field order."""
    return tool.CHANNEL.pack(power, 0.0, model, 45.0, model, sensed, 0.0, float("nan"), 1, int(fresh),
                             0.0, 0.0, 0.0, 0.0, *([1.0] * 5), *([1.0] * 5), gain, 1.0, 0.1, ohm)


def make_page(speakers=None, head=1, mono_ns=NOW, health=0, record_health=0, busy=False, layout=3,
              magic=b"SGV2ENG1", channels=None, gain=1.0):
    speakers = [speaker() for _ in range(6)] if speakers is None else speakers
    page = bytearray(tool.PAGE_BYTES)
    page[0:8] = magic
    struct.pack_into("<6I", page, 8, layout, 0xabcdef01, 64, len(speakers) if channels is None else channels, 12, 4242)
    struct.pack_into("<3QIiI", page, 32, 7, 48000, mono_ns, health, 1600, struct.unpack("<I", struct.pack("<f", gain))[0])
    struct.pack_into("<Q", page, tool.HEADER_BYTES, head)
    if head:
        index = head - 1
        start = tool.RING_SLOTS + (index % tool.RING_RECORDS) * tool.SLOT_BYTES
        struct.pack_into("<QQI", page, start, 2 * index + 1 if busy else 2 * (index + 1), 512 * index, record_health)
        for number, data in enumerate(speakers):
            page[start + tool.CHANNELS_IN_SLOT + number * 108:start + tool.CHANNELS_IN_SLOT + (number + 1) * 108] = data
    return bytes(page)


class TelemetryPage(unittest.TestCase):
    def test_layout_is_the_one_the_engine_source_states(self):
        self.assertEqual((tool.CHANNEL.size, tool.SLOT_BYTES, tool.RING_SLOTS, tool.PAGE_BYTES),
                         (108, 928, 4160, 241728))
        # frame (8) + health (4) + 8 channels + the 40-byte unit-wide block, padded to 8: 920.
        self.assertEqual(-(-(8 + 4 + 8 * 108 + 40) // 8) * 8 + 8, tool.SLOT_BYTES)
        tree = ROOT / "build/j716c-v9-speaker-inputs/speakerguardd-src/tree/crates"
        if not tree.is_dir():
            self.skipTest("private engine source not on this machine")
        page = (tree / "sgv2-lv2/src/page.rs").read_text()
        self.assertIn('MAGIC: u64 = u64::from_le_bytes(*b"SGV2ENG1")', page)
        self.assertIn("pub const LAYOUT: u32 = 3;", page)
        self.assertIn("pub const RING: usize = 256;", page)
        self.assertIn("pub const HEADER_BYTES: usize = 4096;", page)
        telemetry = (tree / "sgv2-core/src/telemetry.rs").read_text()
        self.assertIn("core::mem::size_of::<ChannelState>() == 108", telemetry)
        self.assertIn("offset_of!(ChannelState, cl_fresh) == 33", telemetry)

    def test_newest_record_is_read_per_speaker(self):
        speakers = [speaker(model=50.0 + i, sensed=40.0 + i, ohm=3.5 + i / 10, gain=0.5, power=float(i)) for i in range(6)]
        page = tool.parse_page(make_page(speakers, head=300))   # wrapped: record 299 sits in slot 43
        self.assertEqual((page["channels"], page["sense"], page["pid"], page["mono_ns"]), (6, 12, 4242, NOW))
        record = page["record"]
        self.assertEqual(record["frame"], 512 * 299)
        self.assertEqual([round(s["model_c"]) for s in record["speakers"]], [50, 51, 52, 53, 54, 55])
        self.assertAlmostEqual(record["speakers"][5]["r_ohm"], 4.0, places=5)
        self.assertAlmostEqual(record["speakers"][2]["power_w"], 2.0)
        self.assertTrue(all(s["sensed_fresh"] and s["closed_loop"] and s["gain"] == 0.5 for s in record["speakers"]))

    def test_channels_are_named_in_this_macs_amplifier_order(self):
        """The engine's wiring for this Mac, derived in the VM preflight from the kit's device
        tree and Apple's tuning: unit channels 0 to 5 are the amplifiers in this order."""
        self.assertEqual(tool.SPEAKERS, ("left woofer 1", "right woofer 1", "left woofer 2", "right woofer 2",
                                         "left tweeter", "right tweeter"))
        self.assertEqual(tool.SINK, "sgv2.voicing.j716")

    def test_a_record_being_written_is_not_used(self):
        self.assertIsNone(tool.parse_page(make_page(busy=True))["record"])
        self.assertIsNone(tool.parse_page(make_page(head=0))["record"])

    def test_any_other_layout_is_refused(self):
        for bad in (make_page(layout=4), make_page(magic=b"SGV2ENG2"), make_page()[:-8], make_page(channels=9)):
            with self.assertRaises(tool.PageError):
                tool.parse_page(bad)
        with self.assertRaises(tool.PageError):
            tool.read_page("/nonexistent/engine")


class GuardJudgement(unittest.TestCase):
    def judge(self, limits="quiet", baseline=None, now=NOW, **page):
        return tool.judge(tool.parse_page(make_page(**page)), now, tool.LIMITS[limits], baseline)

    def test_a_healthy_fresh_page_passes(self):
        self.assertEqual(self.judge(baseline=[50.0] * 6), [])

    def test_stale_telemetry_stops(self):
        self.assertIn("telemetry is 0.6 s old", self.judge(now=NOW + 600_000_000)[0])

    def test_health_faults_stop_and_open_loop_only_in_the_quiet_stage(self):
        self.assertEqual(self.judge(health=8), [])
        self.assertIn("open loop", self.judge("low", health=8)[0])
        for bit, word in ((1, "fail-safe"), (2, "no parameters"), (4, "channel count"), (16, "model fault"),
                          (32, "out of range"), (64, "implausible")):
            self.assertIn(word, self.judge(health=bit)[0])
            self.assertIn(word, self.judge(record_health=bit)[0])

    def test_temperature_limits_are_per_stage(self):
        hot = [speaker(model=80.0)] + [speaker() for _ in range(5)]
        self.assertIn("left woofer 1: model coil 80.0 C above 75 C", self.judge(speakers=hot))
        self.assertEqual(self.judge("low", speakers=hot), [])
        rising = [speaker(model=56.0)] + [speaker() for _ in range(5)]
        self.assertIn("rose 6.0 C", self.judge(speakers=rising, baseline=[50.0] * 6)[0])
        self.assertEqual(self.judge("low", speakers=rising, baseline=[50.0] * 6), [])
        sensed = [speaker(sensed=120.0)] + [speaker() for _ in range(5)]
        self.assertIn("sensed coil 120.0 C", self.judge("full", speakers=sensed)[0])
        stale_sense = [speaker(sensed=120.0, fresh=False)] + [speaker() for _ in range(5)]
        self.assertEqual(self.judge("full", speakers=stale_sense), [])   # not a current reading

    def test_resistance_outside_apples_range_stops(self):
        for ohm in (3.0, 5.6):
            odd = [speaker() for _ in range(5)] + [speaker(ohm=ohm)]
            self.assertIn("right tweeter: coil resistance", self.judge(speakers=odd)[0])
        self.assertEqual((tool.R_MIN_OHM, tool.R_MAX_OHM), (3.1, 5.5))

    def test_the_controllers_coil_temperature_counts_too(self):
        hot = tool.CHANNEL.pack(0.1, 0.0, 120.0, 45.0, 50.0, 48.0, 0.0, float("nan"), 1, 1,
                                0.0, 0.0, 0.0, 0.0, *([1.0] * 5), *([1.0] * 5), 1.0, 1.0, 0.1, 3.9)
        page = tool.parse_page(make_page([hot] + [speaker() for _ in range(5)]))
        self.assertEqual(tool.judge(page, NOW, tool.LIMITS["full"]), ["left woofer 1: model coil 120.0 C above 115 C"])

    def test_readings_that_are_not_numbers_stop(self):
        broken = [speaker(model=float("nan"))] + [speaker() for _ in range(5)]
        self.assertIn("not a number", self.judge(speakers=broken)[0])
        self.assertIn("engine gain is not a number", self.judge(gain=float("nan")))

    def test_every_limit_sits_inside_apples(self):
        apple_limit_c, engine_regulates_c = 140.0, 104.0
        for name, limits in tool.LIMITS.items():
            self.assertLess(limits["coil_abs_c"], apple_limit_c, name)
        self.assertGreater(tool.LIMITS["full"]["coil_abs_c"], engine_regulates_c)   # or full volume could never pass
        self.assertLess(tool.LIMITS["quiet"]["coil_rise_c"], tool.LIMITS["low"]["coil_rise_c"])
        self.assertFalse(tool.LIMITS["low"]["open_loop_ok"] or tool.LIMITS["full"]["open_loop_ok"])


CONTROLS = """numid=3,iface=MIXER,name='Speaker Protection'
  ; type=INTEGER,access=rw---R--,values=1,min=0,max=100,step=0
  : values={lease}
numid=7,iface=MIXER,name='Left Woofer 1 Amp Fault Status'
  ; type=INTEGER,access=r-------,values=3,min=0,max=2147483647,step=0
  : values={a}
numid=8,iface=MIXER,name='Right Tweeter Amp Fault Status'
  ; type=INTEGER,access=r-------,values=3,min=0,max=2147483647,step=0
  : values=0,2,0
numid=9,iface=MIXER,name='Speaker Playback Mux'
  ; type=ENUMERATED,access=rw------,values=1,items=3
  ; Item #0 'Off'
  ; Item #1 'Primary'
  ; Item #2 'Secondary'
  : values=2
"""


class GuardPatience(unittest.TestCase):
    """A continuous test signal allows no gap in telemetry; normal use allows the engine's own
    wind-down between two sounds, during which the lease is still granted and the engine sleeps."""

    def guard(self, base):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": base, "HOME": base, "USER": "omarchy"}), \
                patch.object(tool, "read_controls", return_value=None):
            return tool.Guard(tool.Run("on"), tool.LIMITS["full"], "on")

    def check(self, guard, clock, **how):
        with patch.object(tool, "read_page", side_effect=tool.PageError("gone")), \
                patch.object(tool, "read_controls", return_value={}), \
                patch.object(tool, "amp_temperatures", return_value=[]), \
                patch.object(tool.time, "monotonic", return_value=clock):
            return [reason for reason in guard.check(**how) if "telemetry" in reason]

    def test_a_test_signal_allows_no_gap_after_its_first_two_seconds(self):
        with tempfile.TemporaryDirectory() as base:
            guard = self.guard(base)
            self.assertEqual(self.check(guard, 100.0, playing_for=1.0), [])
            self.assertEqual(self.check(guard, 102.0, playing_for=3.0), ["no engine telemetry (gone)"])

    def test_normal_use_waits_out_the_engines_wind_down(self):
        self.assertGreaterEqual(tool.LEASE_END_S, 5.0 + 2.0 + 2.0)   # idle hold, teardown, and room
        with tempfile.TemporaryDirectory() as base:
            guard = self.guard(base)
            self.assertEqual(self.check(guard, 100.0, playing_for=10.0, patience=tool.LEASE_END_S), [])
            self.assertEqual(self.check(guard, 108.0, playing_for=10.0, patience=tool.LEASE_END_S), [])
            self.assertEqual(self.check(guard, 100.0 + tool.LEASE_END_S, playing_for=10.0, patience=tool.LEASE_END_S),
                             ["no engine telemetry (gone)"])
            # Telemetry that came back resets the wait.
            self.assertEqual(self.check(guard, 200.0, playing_for=0.0, patience=tool.LEASE_END_S), [])
            self.assertEqual(self.check(guard, 201.0, playing_for=10.0, patience=tool.LEASE_END_S), [])


class KernelControls(unittest.TestCase):
    def parse(self, lease=0, a="0,0,0"):
        return tool.parse_controls(CONTROLS.format(lease=lease, a=a))

    def test_listing_is_parsed(self):
        controls = self.parse()
        self.assertEqual(controls["Speaker Protection"], [0])
        self.assertEqual(controls["Left Woofer 1 Amp Fault Status"], [0, 0, 0])
        self.assertEqual(controls["Speaker Playback Mux"], [2])

    def test_lease_state(self):
        self.assertIs(tool.granted(self.parse(lease=0)), False)
        self.assertIs(tool.granted(self.parse(lease=1)), True)
        self.assertIsNone(tool.granted({}))

    def test_hard_faults_always_stop(self):
        self.assertEqual(tool.kernel_reasons(self.parse()), [])
        self.assertEqual(tool.kernel_reasons(self.parse(a="1,1,0")), ["Left Woofer 1: amplifier fault (over temperature)"])
        self.assertEqual(tool.kernel_reasons(self.parse(a="2,1,0")), ["Left Woofer 1: amplifier fault (over current)"])
        self.assertEqual(tool.kernel_reasons(self.parse(a="0,0,1")),
                         ["Left Woofer 1: amplifier fault (its group is switched off)"])
        self.assertIn("over temperature, over current, its group is switched off",
                      tool.kernel_reasons(self.parse(a="7,3,1"))[0])
        self.assertIn("no amplifier fault controls", tool.kernel_reasons({"Speaker Protection": [0]})[0])

    def test_the_lease_control_is_read_while_inactive(self):
        # The kernel keeps the lease control inactive until an engine owns it; amixer lists
        # inactive controls only with -i (the M1's preflight on December 3).
        inactive = CONTROLS.replace("access=rw---R--", "access=rwiv----").format(lease=0, a="0,0,0")
        with patch.object(tool.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 0, inactive, "")) as run:
            controls = tool.read_controls()
        self.assertEqual(run.call_args.args[0], ["amixer", "-c", tool.CARD, "-i", "contents"])
        self.assertIs(tool.granted(controls), False)
        self.assertIs(tool.granted({"Speaker Protection": [40]}), True)
        self.assertIs(tool.granted({"Speaker Protection": ["off"]}), False)
        self.assertIs(tool.granted({"Speaker Protection": ["on"]}), True)
        self.assertIsNone(tool.granted({}))
        self.assertIn("unreadable", tool.kernel_reasons({"X Amp Fault Status": [0, 0]})[0])

    def test_an_older_clock_report_is_a_note_and_a_new_report_stops(self):
        """The engine never grants again after over temperature or over current, and carries on
        after the other reports. A clock report from the boot must not block the test, but any
        report made while a stage plays stops it."""
        self.assertEqual(tool.HARD_FAULTS, 0b11)
        self.assertEqual(tool.FAULT_WORDS[:3], ("over temperature", "over current", "bad TDM clock"))
        old_clock = self.parse(a="4,1,0")
        self.assertEqual(tool.kernel_reasons(old_clock), [])
        self.assertEqual(tool.kernel_notes(old_clock),
                         ["Left Woofer 1: bad TDM clock reported earlier in this boot (1 time(s)); not a stop"])
        self.assertEqual(tool.kernel_notes(self.parse()), [])
        self.assertEqual(tool.kernel_notes(self.parse(a="1,1,0")), [])   # a hard fault is a reason, not a note
        self.assertEqual(tool.kernel_reasons(old_clock, old_clock), [])
        self.assertEqual(tool.kernel_reasons(self.parse(a="4,2,0"), old_clock),
                         ["Left Woofer 1: 1 new amplifier report(s) (bad TDM clock)"])
        self.assertEqual(tool.kernel_reasons(self.parse(a="12,2,0"), old_clock),
                         ["Left Woofer 1: new amplifier report (limiter active)"])
        self.assertEqual(tool.kernel_reasons(self.parse(a="4,1,0"), self.parse()),
                         ["Left Woofer 1: new amplifier report (bad TDM clock)"])

    def test_amplifier_temperatures_come_from_their_own_sensors(self):
        with tempfile.TemporaryDirectory() as base:
            for index, (name, value) in enumerate((("tas2764", "41500"), ("macsmc_hwmon", "99000"), ("sn012776", "39000"))):
                device = Path(base, f"hwmon{index}")
                device.mkdir()
                (device / "name").write_text(name + "\n")
                (device / "temp1_input").write_text(value + "\n")
            self.assertEqual(tool.amp_temperatures(base), [41.5, 39.0])


class KitLock(unittest.TestCase):
    """What keeps the desktop off the amplifiers' raw device while the speakers are locked."""

    def test_the_marker_is_created_at_boot_where_the_audio_profile_looks(self):
        text = kit_file("etc/tmpfiles.d/ilinux-speakers-locked.conf").read_text()
        lines = [line.split() for line in text.splitlines() if line and not line.startswith("#")]
        self.assertEqual([line[:5] for line in lines],
                         [["d", "/run/speakerguardd-graph", "0755", "root", "root"],
                          ["f", tool.LOCK_MARKER, "0644", "root", "root"]])
        self.assertEqual(tool.LOCK_TMPFILES, "/etc/tmpfiles.d/ilinux-speakers-locked.conf")
        self.assertEqual(Path(tool.LOCK_MARKER).parent, Path("/run/speakerguardd-graph"))

    def test_the_sound_service_rules_name_the_speaker_and_sense_devices_only(self):
        text = kit_file("etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf").read_text()
        rules = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        for device in (1, 2):
            self.assertIn(f'api.alsa.path = "hw:{tool.CARD},{device}"', rules)
            self.assertIn(f'alsa.id = "{tool.CARD}", alsa.device = {device}', rules)
        self.assertNotIn(f"hw:{tool.CARD},0", rules)          # the headphone jack stays
        self.assertNotIn("alsa.device = 0", rules)
        self.assertNotIn("hide-device", rules)                # the card also carries the jack
        self.assertEqual(rules.count("node.disabled = true"), 1)
        self.assertEqual(rules.count("api.acp.disable-pro-audio = true"), 1)
        self.assertEqual((rules.count("{"), rules.count("[")), (rules.count("}"), rules.count("]")))

    def test_only_outputs_on_the_raw_speaker_device_are_reported(self):
        def node(name, path):
            return {"type": "PipeWire:Interface:Node", "info": {"props": {"node.name": name, "api.alsa.path": path}}}
        nodes = [node("alsa_output.platform-sound.HiFi__Speaker__sink", f"hw:{tool.CARD},1"),
                 node("alsa_output.platform-sound.HiFi__Headphones__sink", f"hw:{tool.CARD},0"),
                 node("sgv2.speaker.j716", f"hw:CARD={tool.CARD},DEV=1"),
                 node(tool.SINK, "")]
        with patch.object(tool, "pipewire_nodes", return_value=nodes):
            self.assertEqual(tool.raw_speaker_outputs(), ["alsa_output.platform-sound.HiFi__Speaker__sink"])


class Masks(unittest.TestCase):
    def test_all_ten_units_and_only_dev_null_counts(self):
        self.assertEqual((len(tool.SYSTEM_UNITS), len(tool.USER_UNITS)), (8, 2))
        with tempfile.TemporaryDirectory() as etc:
            for scope, units in (("system", tool.SYSTEM_UNITS), ("user", tool.USER_UNITS)):
                Path(etc, scope).mkdir()
                for unit in units:
                    os.symlink("/dev/null", Path(etc, scope, unit))
            self.assertTrue(all(tool.mask_state(etc).values()))
            Path(etc, "system", tool.SUPERVISOR).unlink()
            os.symlink("/usr/lib/systemd/system/" + tool.SUPERVISOR, Path(etc, "system", tool.SUPERVISOR))
            state = tool.mask_state(etc)
            self.assertFalse(state[tool.SUPERVISOR])
            self.assertEqual(sum(state.values()), 9)

    def test_stages_never_unmask_the_boot_collector_the_seat_watcher_or_the_sleep_hook(self):
        always_masked = {"aurora-speaker-upgrade.service", "speakerguardd-v2-seat.path",
                         "speakerguardd-v2-seat.service", "speakerguardd-v2-sleep.service"}
        self.assertEqual(set(tool.SYSTEM_UNITS) - set(tool.ENGINE_UNITS), always_masked)
        self.assertNotIn(tool.SUPERVISOR, tool.SWITCHTEST_UNITS)
        self.assertLess(set(tool.PREPARE_UNITS), set(tool.SWITCHTEST_UNITS))

    def test_job_104_masks_the_same_units(self):
        recipe = (ROOT / "virtualization/jobs/104-j716c-v9-speaker-root/run.sh").read_text()
        for unit in tool.SYSTEM_UNITS:
            self.assertIn(f"/usr/lib/systemd/system/{unit}\n", recipe)
        for unit in tool.USER_UNITS:
            self.assertIn(f"/usr/lib/systemd/user/{unit}\n", recipe)


class TestSignal(unittest.TestCase):
    def test_level_peaks_and_fades(self):
        for level in (-40.0, -20.0, -6.0):
            samples = tool.pink_noise(2, level, seed=3)
            self.assertEqual(len(samples), 96000)
            rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32767
            self.assertAlmostEqual(20 * math.log10(rms), level, delta=0.6)
            self.assertLessEqual(max(abs(s) for s in samples) / 32767, min(1.0, 4 * 10 ** (level / 20)) + 1e-4)
            self.assertEqual((samples[0], samples[-1]), (0, 0))
        self.assertEqual(tool.pink_noise(1, -30.0, seed=5), tool.pink_noise(1, -30.0, seed=5))
        for level in (-5.0, 0.0, -61.0):
            with self.assertRaises(ValueError):
                tool.pink_noise(1, level)

    def test_pink_not_white(self):
        samples = tool.pink_noise(4, -20.0)
        # A pink spectrum has far more energy below 500 Hz than a white one: compare a slow
        # moving average's power with the whole.
        window, total, low = 48, 0.0, 0.0
        acc = sum(samples[:window])
        for i in range(window, len(samples)):
            acc += samples[i] - samples[i - window]
            low += (acc / window) ** 2
            total += samples[i] ** 2
        self.assertGreater(low / total, 0.25)

    def test_wav_is_stereo_with_the_same_signal_on_both_sides(self):
        with tempfile.TemporaryDirectory() as base:
            path = Path(base, "t.wav")
            samples = tool.pink_noise(0.5, -30.0)
            tool.write_wav(path, samples)
            with wave.open(str(path)) as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()),
                                 (2, 2, 48000, len(samples)))
                frames = struct.unpack(f"<{2 * len(samples)}h", wav.readframes(len(samples)))
            self.assertEqual(list(frames[0::2]), list(samples))
            self.assertEqual(frames[0::2], frames[1::2])

    def test_the_first_sound_is_safe_without_any_protection(self):
        """Apple's tuning gives 11.89 V peak at digital full scale on this model. The quiet stage's
        -40 dBFS, into the lowest coil resistance Apple accepts, is a few milliwatts."""
        full_scale_v, level_db = 11.89, -40.0
        watts = (full_scale_v * 10 ** (level_db / 20)) ** 2 / tool.R_MIN_OHM
        self.assertLess(watts, 0.005)
        self.assertLess(full_scale_v ** 2 / 2 / tool.R_MIN_OHM, 25.0)   # and a full-scale sine would be about 23 W
        self.assertEqual(tool.QUIET[:2], (level_db, 0.3))
        # The ladder starts at the same level, now audible, and only rises.
        self.assertEqual(tool.LADDER[0][:2], (level_db, 1.0))
        levels = [step[0] for step in tool.LADDER + tool.LADDER_FULL]
        self.assertEqual(levels, sorted(levels))
        self.assertTrue(all(step[1] == 1.0 for step in tool.LADDER + tool.LADDER_FULL))
        self.assertEqual(tool.LADDER_FULL[-1][:2], (-6.0, 1.0))   # the engine's own J716c run
        # Limits loosen only as the level rises.
        order = ["quiet", "low", "full"]
        ranks = [order.index(step[3]) for step in tool.LADDER + tool.LADDER_FULL]
        self.assertEqual(ranks, sorted(ranks))


class Stages(unittest.TestCase):
    def run_in(self, base, stage):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": base, "HOME": base, "USER": "omarchy"}):
            return tool.Run(stage)

    def test_each_stage_needs_the_one_before_it(self):
        with tempfile.TemporaryDirectory() as base:
            run = self.run_in(base, "switchtest")
            with self.assertRaisesRegex(tool.Refused, "ilinux-speaker-test prepare"):
                run.need("prepare")
            prepare = self.run_in(base, "prepare")
            prepare.record("pass")
            run.need("prepare")
            prepare.record("stopped")
            with self.assertRaises(tool.Refused):
                run.need("prepare")
            self.assertTrue((Path(base) / "ilinux-speaker.json").is_file())

    def test_restore_image_is_the_labs_own_build_from_apples_cdn(self):
        with tempfile.TemporaryDirectory() as base:
            pin = Path(base, "pin.json")
            pin.write_text('{"restore_images": [{"build": "26B123", "url": "https://updates.cdn-apple.com/a.ipsw"},'
                           '{"build": "26B131", "url": "https://updates.cdn-apple.com/b.ipsw"}]}')
            with patch.object(tool, "PIN", str(pin)):
                self.assertEqual(tool.restore_image(), "https://updates.cdn-apple.com/b.ipsw")
            pin.write_text('{"restore_images": [{"build": "26B131", "url": "https://example.org/b.ipsw"}]}')
            with patch.object(tool, "PIN", str(pin)):
                self.assertIsNone(tool.restore_image())
            with patch.object(tool, "PIN", str(Path(base, "missing"))):
                self.assertIsNone(tool.restore_image())

    def test_the_collector_needs_the_boot_chains_copy_of_the_device_tree(self):
        with tempfile.TemporaryDirectory() as base:
            proc = Path(base, "mtd")
            proc.write_text('dev:    size   erasesize  name\nmtd0: 00064000 00001000 "adt"\nmtd1: 00004000 00001000 "aura-log"\n')
            self.assertTrue(tool.adt_partition(proc))
            proc.write_text('dev:    size   erasesize  name\nmtd0: 00004000 00001000 "aura-log"\n')
            self.assertFalse(tool.adt_partition(proc))
            self.assertFalse(tool.adt_partition(Path(base, "missing")))

    def test_results_never_carry_the_unit_hash(self):
        unit, digest = "ab" * 32, "cd" * 32
        with tempfile.TemporaryDirectory() as base:
            run = self.run_in(base, "prepare")
            run.save("provision.txt", f'{{\n "unit": "{unit}",\n "bundle_digest": "{digest}"\n}}\nunit={unit}\n')
            run.save("journal-prepare.txt", f"bound to {unit} and unit_id={unit}\n")
            first = (run.folder / "provision.txt").read_text()
            second = (run.folder / "journal-prepare.txt").read_text()
        self.assertEqual(first, f'{{\n "unit": "<unit>",\n "bundle_digest": "{digest}"\n}}\nunit=<unit>\n')
        self.assertEqual(second, "bound to <unit> and unit_id=<unit>\n")

    def test_a_lock_ends_arm_and_keeps_the_silent_stages(self):
        with tempfile.TemporaryDirectory() as base, \
                patch.object(tool, "sudo", return_value=unittest.mock.Mock(returncode=0, stdout="", stderr="")), \
                patch.object(tool.subprocess, "run", return_value=unittest.mock.Mock(returncode=0, stdout="", stderr="")), \
                patch("builtins.print"):
            for stage in tool.STAGES:
                self.run_in(base, stage).record("pass")
            run = self.run_in(base, "quiet")
            tool.lock(run, "test")
            self.assertEqual(run.passed(), {"prepare": "pass", "switchtest": "pass"})
            with self.assertRaisesRegex(tool.Refused, "ilinux-speaker-test arm"):
                run.need("arm")

    def test_the_lock_check_wants_the_kernels_own_refusal(self):
        verdict = tool.raw_start_verdict
        self.assertEqual(verdict(0, "", 3, 3)[0], "accepted")
        self.assertEqual(verdict(1, "aplay: pcm_write:2127: write error: Operation not permitted", None, None)[0], "refused")
        self.assertEqual(verdict(1, "anything", 3, 4), ("refused", "refused by the kernel (its count of refused "
                                                                   "speaker starts went from 3 to 4)"))
        # A wrong format or a busy device also fails, and proves nothing about the lock.
        self.assertEqual(verdict(1, "aplay: set_params:1387: Sample format non available", 3, 3)[0], "unclear")
        self.assertEqual(verdict(1, "audio open error: Device or resource busy", None, None)[0], "unclear")

    def test_a_stopped_stage_locks_and_root_is_refused(self):
        calls = []
        with tempfile.TemporaryDirectory() as base, \
                patch.dict(os.environ, {"XDG_RUNTIME_DIR": base, "HOME": base, "USER": "omarchy"}), \
                patch.object(tool, "sudo", side_effect=lambda *c, **k: calls.append(c) or
                             unittest.mock.Mock(returncode=0, stdout="", stderr="")), \
                patch.object(tool.subprocess, "run", return_value=unittest.mock.Mock(returncode=1, stdout="", stderr="")), \
                patch("builtins.print"):
            self.assertEqual(tool.main(["quiet"]), 1)   # nothing has passed: refused, then locked
        masked = [c[2] for c in calls if c[:2] == ("systemctl", "mask")]
        self.assertEqual(sorted(masked), sorted(tool.SYSTEM_UNITS))
        self.assertIn(("systemctl", "stop", tool.SUPERVISOR), calls)
        self.assertEqual(sorted(c[3] for c in calls if c[:3] == ("systemctl", "--global", "mask")), sorted(tool.USER_UNITS))
        with patch.object(tool.os, "geteuid", return_value=0), patch("builtins.print"):
            self.assertEqual(tool.main(["arm"]), 2)
        with patch("builtins.print"):
            self.assertEqual(tool.main(["sideways"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
