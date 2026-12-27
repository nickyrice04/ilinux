"""Check the contracts in model.py against the saved sources and records.

Reads project files only. Prints one line per fact with its location.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DRIVER = "summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/apple/"
HYPR = "summit/cutout/lab/hypr/src/"
FFMPEG = "parity/bin/apr-build/ffmpeg-9.0.2/libavutil/pixfmt.h"
RECORD = "summit/sleep/external/evidence/dt-external.json"

FACTS = [
    ("panel SDR tag becomes 'BT709' on firmware 27", DRIVER + "iomfb_plane.h",
     r"if \(fw27 && \(colorspace == DCP_COLORSPACE_UNSPECIFIED \|\|\s+colorspace == DCP_COLORSPACE_P3_D65\)\)\s+return DCP_COLORSPACE_BT709;"),
    ("the value sent under that name is 2", DRIVER + "iomfb_plane.h", r"DCP_COLORSPACE_BT709 = 2,"),
    ("the same header says 1 is BT.709 in Apple's numbering", DRIVER + "iomfb_plane.h",
     r"as is\. 1 is BT\.709 in the IOSurface naming"),
    ("the standard numbering calls 2 unspecified", FFMPEG, r"AVCOL_PRI_UNSPECIFIED = 2,"),
    ("the RGB starting tag is P3", DRIVER + "plane.c", r"if \(!is_yuv\)\s+return DCP_COLORSPACE_P3_D65;"),
    ("the RGB transfer label is sRGB", DRIVER + "plane.c", r"if \(!is_yuv\)\s+return DCP_XFER_FUNC_SRGB;"),
    ("the panel EDID uses the P3 target", DRIVER + "dcp.c", r"dcp_panel_edid\(&metadata, dcp->panel\.color_target, modes"),
    ("a stale comment still says panel RGB is tagged P3", DRIVER + "dcp-display-metadata.c",
     r"Every untagged RGB surface on an internal panel is tagged\s+\* P3-D65"),
    ("Colorspace re-tagging skips panels in SDR", DRIVER + "iomfb_template.c",
     r"else if \(!dcp_has_panel\(dcp\) &&\s+dcp->active_color\.score >= 0\)"),
    ("the panel offers only BT2020_RGB", DRIVER + "apple_drv.c",
     r"panel_colorspaces = BIT\(DRM_MODE_COLORIMETRY_BT2020_RGB\);"),
    ("Hyprland defaults to sRGB", HYPR + "config/shared/monitor/MonitorRule.hpp",
     r"m_cmType\s+= NCMType::CM_SRGB;"),
    ("edid keeps the name BT.2020 beside other primaries", HYPR + "output/Monitor.cpp",
     r"case NCMType::CM_EDID:\s+m_imageDescription = [^;]*?\.primariesNameSet\s+= false,\s+\.primariesNamed\s+= NColorManagement::CM_PRIMARIES_BT2020,\s+\.primaries\s+= masteringPrimaries"),
    ("the BT.2020 signal tests only that name", HYPR + "output/Monitor.cpp",
     r"supportsWideColor\(\) && \(wantsHDR\(\) \|\| m_imageDescription->value\(\)\.primariesNamed == CM_PRIMARIES_BT2020\)"),
    ("matching descriptions skip the colour shader", HYPR + "render/OpenGL.cpp",
     r"!SOURCE_IMAGE_DESCRIPTION->needsCM\(TARGET_IMAGE_DESCRIPTION\)"),
]


def find(text, pattern):
    match = re.search(pattern, text)
    return text.count("\n", 0, match.start()) + 1 if match else None


def panel_record(tree):
    """The one display node with a named panel gamut."""
    found = []

    def walk(node, name=""):
        if isinstance(node, dict):
            if "apple,artwork-display-gamut" in node:
                found.append((name, node["apple,artwork-display-gamut"],
                              ".".join(str(int(v, 16)) for v in node["apple,firmware-version"])))
            for key, value in node.items():
                walk(value, key)
        elif isinstance(node, list):
            for value in node:
                walk(value, name)
    walk(tree)
    if len(found) != 1:
        raise ValueError(f"expected one panel node, found {len(found)}")
    return found[0]


def main():
    missing = 0
    for label, path, pattern in FACTS:
        line = find((ROOT / path).read_text(errors="replace"), pattern)
        missing += line is None
        print(f"{'ok  ' if line else 'MISS'} {label}\n       {path}:{line}")
    node, gamut, firmware = panel_record(json.loads((ROOT / RECORD).read_text()))
    print(f"ok   archived record for this Mac: {node}, gamut {gamut}, display firmware {firmware}\n       {RECORD}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
