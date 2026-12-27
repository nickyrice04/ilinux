"""Compare build 58 with two small driver responses. Writes JSON to stdout."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model as m

PRESETS = ("srgb", "edid", "dp3", "wide")
# name: (EDID primaries, driver rule, later Hyprland name check)
SETUPS = {
    "build 58": ("p3", "58", False),
    "A: EDID says sRGB": ("srgb", "58", False),
    "B: follow Colorspace": ("p3", "follow", False),
    "B with Hyprland fix": ("p3", "follow", True),
}


def matrix():
    out = {}
    for name, (edid, driver, fixed) in SETUPS.items():
        for preset in PRESETS:
            drawn, signal = m.compositor(preset, edid, fixed_name_check=fixed)
            tag = m.surface_tag(signal, driver)
            row = {"drawn": drawn, "tag": tag, "agree": {"bt709": "srgb"}.get(tag, tag) == drawn}
            for content in ("srgb", "p3"):
                row[content] = m.summary(content, drawn, tag)
            out.setdefault(name, {})[preset] = row
    return out


def patches():
    """Chromaticity an ideal panel would show for sRGB patches, by label reading."""
    out = {}
    for name, code in (("white", (1, 1, 1)), ("red", (1, 0, 0)), ("green", (0, 1, 0))):
        out[name] = {r: [round(v, 3) for v in m.chromaticity(m.shown(code, "srgb", "srgb", "bt709", reading=r))]
                     for r in m.READINGS}
        out[name]["edid preset on 58"] = [round(v, 3) for v in m.chromaticity(m.shown(code, "srgb", "p3", "bt709"))]
        out[name]["delta_e_between_readings"] = round(m.delta_e(*(
            m.lab(m.shown(code, "srgb", "srgb", "bt709", reading=r)) for r in m.READINGS)), 1)
    return out


def rounding():
    """Rounding error alone, against the same frame without rounding."""
    out = {}
    for drawn, tag, bits in (("srgb", "bt709", 8), ("bt2020", "bt2020", 8), ("bt2020", "bt2020", 10)):
        worst = 0.0
        for code in m.cube(12):
            code = tuple(round(v * 255) / 255 for v in code)
            worst = max(worst, m.delta_e(m.lab(m.shown(code, "srgb", drawn, tag)),
                                         m.lab(m.shown(code, "srgb", drawn, tag, bits=bits))))
        ramp = {m.convert((0, 0, i / 255), "srgb", drawn, bits) for i in range(256)}
        out[f"{drawn} {bits}-bit"] = {"max_delta_e": round(worst, 2), "blue_ramp_steps_of_256": len(ramp)}
    return out


def faults():
    return {
        "58 default if firmware ignores index 2": m.summary("srgb", "srgb", "bt709", reading="unconverted"),
        "firmware before 27, default": m.summary("srgb", "srgb", m.surface_tag("Default", firmware=26)),
        "B, stale BT.2020 signal after return to sRGB": m.summary("srgb", "srgb", "bt2020"),
        "B, wide forced on a sink without BT.2020": m.summary(
            "srgb", "bt2020", m.surface_tag(m.compositor("wide", bt2020_sink=False)[1], "follow")),
    }


def result():
    return {"basis": "arithmetic from declared encodings and an ideal P3 panel; no physical measurement",
            "matrix": matrix(), "patches": patches(), "rounding": rounding(), "faults": faults()}


if __name__ == "__main__":
    print(json.dumps(result(), indent=1))
