#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the iLinux capped voicing profile from speakerguardd's generated J716 voicing sink.

The community voicing chain (speakerguardd's `voicing-pre` stage) already voices this Mac's
speakers the way macOS does at each volume (research/j716c-speaker-voicing-study.md). What the
December 5 lab profile got wrong was where the loudness limit sat: a fixed attenuation and a
hard -24 dBFS clamp after the chain, which clipped the woofer lanes on bass-heavy music. This
tool moves the limit in front of the chain and keeps a per-lane ceiling only as a backstop:

- Volume: the sink's volume already reaches the chain's own volume input through
  `capture.volumes`. The profile scales that mapping (its `max`), so the slider's 100 % is
  macOS's volume `s_cap` and every slider position is voiced as macOS voices that level.
- Ceiling: each unit lane gets PipeWire's builtin `clamp` after the chain, at the peak level
  that lane reached in the last ladder step this Mac passed. Ordinary music at the cap stays
  below it (offline renders of Apple's own chain, in the study), so it only acts on abnormal
  input.
- Nothing is attenuated after the chain. The protect stage, the protection lease and the
  cutout path stay the vendor's: this tool edits only the voicing sink and refuses any text
  that holds the protect stage.

Usage:
    make_voicing_profile.py --stage A VENDOR_VOICING.conf PROFILE.conf
    make_voicing_profile.py --curve --stage A          # the slider -> dB table only
Option --bass-trim-db is an A/B probe for the next sitting; it is off by default. See README.md
next to this file.
"""

import argparse
import math
import re
import sys

# Stage: (s_cap, woofer ceiling dBFS, tweeter ceiling dBFS, what qualified the ceilings).
# The ceilings are the per-lane sample peaks of the staged ladder's pink noise at 100 % volume,
# rendered offline through Apple's own speaker chain with this Mac's tuning (AID41, speaker
# module 0). s_cap is the largest volume (0.025 steps) at which the study's program set
# (bass-heavy music at -14 and -9 LUFS, pink noise at -14 and -9 LUFS) peaks at least 0.5 dB
# under both ceilings. Source: research/j716c-speaker-voicing-study.md, "Proposed profile".
STAGES = {
    "A": (0.35, -7.7, -16.7, "ladder step -20 dBFS (December 5; stopped by the owner during it)"),
    "B": (0.45, -5.2, -11.9, "ladder step -12 dBFS"),
    "C": (0.575, -3.7, -9.3, "ladder --full step -6 dBFS"),
}
# AID41's unit lanes: LW1, RW1, LW2, RW2 (woofers), LT, RT (tweeters).
WOOFER_LANES = (0, 1, 2, 3)
TWEETER_LANES = (4, 5)
# macOS's built-in speaker volume range (Config/AID41.plist) and its law, dB = min + range * sqrt(s).
VOLUME_MIN_DB = -63.5
VOLUME_MAX_DB = 0.0

VENDOR_VOLUMES = 'capture.volumes = [ { control = "voicing:volume" min = 0.0 max = 1.0 scale = cubic } ]'
STAGE_MARK = 'sgv2.stage = "voicing-pre"'
STAGE_RE = re.compile(r'sgv2\.stage\s*=\s*"voicing-pre"')
PROTECT_RE = re.compile(r'sgv2\.stage\s*=\s*"protect"')
PROFILE_KEY = "ilinux.voicing.profile"


class Refused(Exception):
    pass


def volume_db(s):
    """macOS's volume law for this Mac's speakers: the slider scalar to dB."""
    if not 0.0 <= s <= 1.0:
        raise ValueError("scalar outside 0..1")
    if s == 0.0:
        return float("-inf")
    return VOLUME_MIN_DB + (VOLUME_MAX_DB - VOLUME_MIN_DB) * math.sqrt(s)


def curve(s_cap, points=(1.0, 0.9, 0.75, 0.5, 0.3, 0.25, 0.1, 0.05)):
    """(slider, chain scalar, dB) for the profile's mapping: the slider x reaches the chain as s_cap * x."""
    return [(x, s_cap * x, volume_db(s_cap * x)) for x in points]


def amplitude(dbfs):
    return 10.0 ** (dbfs / 20.0)


def _one(pattern, text, what):
    found = re.findall(pattern, text, re.M)
    if len(found) != 1:
        raise Refused(f"expected exactly one {what}, found {len(found)}")
    return found[0]


def _block_end(text, start):
    """Index just past the brace block that opens at text[start] ('{'), skipping strings and comments."""
    depth, i, in_string = 0, start, False
    while i < len(text):
        ch = text[i]
        if in_string:
            if ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "#":
            nl = text.find("\n", i)
            i = len(text) if nl < 0 else nl
            continue
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise Refused("unterminated module block")


def split_voicing(text):
    """(before, voicing module block, after): the vendor's file or fragment around its voicing sink."""
    spans = [(m.start(), _block_end(text, m.start()))
             for m in re.finditer(r"\{\s*name\s*=\s*libpipewire-module-filter-chain\b", text)]
    voicing = [(a, b) for a, b in spans if STAGE_RE.search(text[a:b])]
    if len(voicing) != 1:
        raise Refused(f"expected exactly one voicing-pre filter-chain module, found {len(voicing)}")
    a, b = voicing[0]
    if STAGE_RE.search(text[:a]) or STAGE_RE.search(text[b:]):
        raise Refused("a voicing-pre mark outside the voicing module")
    return text[:a], text[a:b], text[b:]


def _balanced(text):
    """Braces and brackets pair up outside strings and comments, and no string is left open."""
    depth = {"{": 0, "[": 0}
    pairs = {"}": "{", "]": "["}
    in_string = in_comment = False
    for ch in text:
        if in_comment:
            in_comment = ch != "\n"
        elif in_string:
            in_string = ch != '"'
        elif ch == '"':
            in_string = True
        elif ch == "#":
            in_comment = True
        elif ch in depth:
            depth[ch] += 1
        elif ch in pairs:
            depth[pairs[ch]] -= 1
            if depth[pairs[ch]] < 0:
                return False
    return not in_string and all(v == 0 for v in depth.values())


def lane_of(token):
    """The unit lane a vendor output names: the chain's own port, or the vendor's lane trim."""
    m = re.fullmatch(r'"voicing:out_(\d+)"', token) or re.fullmatch(r'"b(\d+):Out"', token)
    if not m:
        raise Refused(f"unexpected voicing output {token}")
    return int(m.group(1))


def profile(text, stage, s_cap=None, woofer_dbfs=None, tweeter_dbfs=None,
            bass_trim_db=0.0, bass_trim_hz=150.0, bass_trim_q=0.707,
            woofer_lanes=WOOFER_LANES, tweeter_lanes=TWEETER_LANES):
    """The profile text for one vendor voicing filter-chain module."""
    if stage not in STAGES:
        raise Refused(f"unknown stage {stage}")
    st_cap, st_w, st_t, why = STAGES[stage]
    s_cap = st_cap if s_cap is None else s_cap
    woofer_dbfs = st_w if woofer_dbfs is None else woofer_dbfs
    tweeter_dbfs = st_t if tweeter_dbfs is None else tweeter_dbfs
    if not 0.05 <= s_cap <= 1.0:
        raise Refused("s_cap must lie in 0.05..1.0")
    for name, v in (("woofer", woofer_dbfs), ("tweeter", tweeter_dbfs)):
        if not -40.0 <= v <= 0.0:
            raise Refused(f"{name} ceiling must lie in -40..0 dBFS")
    if not -12.0 <= bass_trim_db <= 0.0:
        raise Refused("bass trim must lie in -12..0 dB (a cut, never a boost)")
    if not 40.0 <= bass_trim_hz <= 400.0 or not 0.3 <= bass_trim_q <= 2.0:
        raise Refused("bass trim corner must lie in 40..400 Hz with Q 0.3..2")
    lanes_all = tuple(woofer_lanes) + tuple(tweeter_lanes)
    if len(set(lanes_all)) != len(lanes_all):
        raise Refused("a lane is both woofer and tweeter")

    if PROFILE_KEY in text or re.search(r"\bname = ilc\d+\b", text):
        raise Refused("this text is already a profile")
    before, block, after = split_voicing(text)
    if "#6ch-vi" in block or PROTECT_RE.search(block):
        raise Refused("the voicing module holds the protect plugin")
    if block.count(VENDOR_VOLUMES) != 1:
        raise Refused("expected the vendor's volume mapping, unchanged")
    text = block
    _one(r'type = lv2 name = voicing plugin = "https://aurora-silicon\.org/lv2/sgv2#voicing-\d+ch"', text, "voicing plugin")
    outputs_line = _one(r"^(\s*outputs = \[ .* \])$", text, "outputs line")
    nodes_line = _one(r"^(\s*nodes = \[.*\])$", text, "nodes line")
    tokens = re.findall(r'"[^"]+"', outputs_line)
    lanes = [lane_of(t) for t in tokens]
    if sorted(lanes) != sorted(lanes_all):
        raise Refused(f"the voicing outputs carry lanes {lanes}, the profile expects {sorted(lanes_all)}")

    new_nodes, new_links = [], []
    for token, k in zip(tokens, lanes):
        woofer = k in woofer_lanes
        ceiling = amplitude(woofer_dbfs if woofer else tweeter_dbfs)
        src = token.strip('"')
        if woofer and bass_trim_db < 0.0:
            new_nodes.append(f'{{ type = builtin name = ilt{k} label = bq_lowshelf control = {{ "Freq" = {bass_trim_hz:.1f} "Q" = {bass_trim_q:.4f} "Gain" = {bass_trim_db:.2f} }} }}')
            new_links.append(f'{{ output = "{src}" input = "ilt{k}:In" }}')
            src = f"ilt{k}:Out"
        new_nodes.append(f'{{ type = builtin name = ilc{k} label = clamp control = {{ "Min" = {-ceiling:.9f} "Max" = {ceiling:.9f} }} }}')
        new_links.append(f'{{ output = "{src}" input = "ilc{k}:In" }}')
    new_outputs = outputs_line.replace(outputs_line.strip(), "outputs = [ " + " ".join(f'"ilc{k}:Out"' for k in lanes) + " ]")

    indent = re.match(r"\s*", nodes_line).group(0)
    nodes_new = nodes_line[:-1].rstrip() + " " + " ".join(new_nodes) + " ]"
    out = text.replace(nodes_line, nodes_new, 1)
    links_line = re.findall(r"^(\s*links = \[.*\])$", out, re.M)
    if len(links_line) > 1:
        raise Refused("more than one links line")
    if links_line:
        out = out.replace(links_line[0], links_line[0][:-1].rstrip() + " " + " ".join(new_links) + " ]", 1)
    else:
        out = out.replace(nodes_new, nodes_new + "\n" + indent + "links = [ " + " ".join(new_links) + " ]", 1)
    out = out.replace(outputs_line, new_outputs, 1)
    out = out.replace(VENDOR_VOLUMES, VENDOR_VOLUMES.replace("max = 1.0", f"max = {s_cap:.6f}"), 1)
    tag = (f"stage {stage}; s_cap {s_cap:g} ({volume_db(s_cap):.2f} dB at 100 %); woofer ceiling {woofer_dbfs:g} dBFS; "
           f"tweeter ceiling {tweeter_dbfs:g} dBFS; bass trim {bass_trim_db:g} dB")
    mark_line = _one(r"^(\s*" + STAGE_RE.pattern + r")$", out, "stage mark line")
    out = out.replace(mark_line, mark_line + "\n" + re.match(r"\s*", mark_line).group(0) + f'{PROFILE_KEY} = "{tag}"', 1)
    note = (f"# iLinux capped voicing profile ({tag}).\n"
            f"    # Ceilings qualified by: {why}.\n"
            "    # Made by tools/usb1-omarchy/speaker/voicing/make_voicing_profile.py from the vendor's voicing sink;\n"
            "    # everything outside this module is the vendor's text, unchanged.\n    ")
    result = before + note + out + after
    if not _balanced(out) or not _balanced(result):
        raise Refused("unbalanced braces in the result")
    if split_voicing(result)[0] != before + note or split_voicing(result)[2] != after:
        raise Refused("the text outside the voicing module changed")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", required=True, choices=sorted(STAGES))
    ap.add_argument("--s-cap", type=float)
    ap.add_argument("--woofer-ceiling-dbfs", type=float)
    ap.add_argument("--tweeter-ceiling-dbfs", type=float)
    ap.add_argument("--bass-trim-db", type=float, default=0.0, help="woofer-lane low-shelf cut for an A/B probe (0 = no node)")
    ap.add_argument("--bass-trim-hz", type=float, default=150.0)
    ap.add_argument("--curve", action="store_true", help="print the slider -> dB table and exit")
    ap.add_argument("vendor", nargs="?")
    ap.add_argument("output", nargs="?")
    a = ap.parse_args(argv)
    s_cap = a.s_cap if a.s_cap is not None else STAGES[a.stage][0]
    if a.curve:
        for x, s, db in curve(s_cap):
            print(f"slider {x:5.0%}  chain scalar {s:.4f}  {db:7.2f} dB")
        return 0
    if not a.vendor or not a.output:
        ap.error("VENDOR and OUTPUT are required")
    with open(a.vendor) as f:
        text = f.read()
    try:
        result = profile(text, a.stage, s_cap=a.s_cap, woofer_dbfs=a.woofer_ceiling_dbfs, tweeter_dbfs=a.tweeter_ceiling_dbfs,
                         bass_trim_db=a.bass_trim_db, bass_trim_hz=a.bass_trim_hz)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    with open(a.output, "x") as f:
        f.write(result)
    print(f"wrote {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
