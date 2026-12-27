#!/usr/bin/env python3
"""Print the candidate as a diff against the archived build 58 source, in memory."""
import difflib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TREE = ROOT / "summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964"
DRM = "drivers/gpu/drm/apple/"

PARAM = '''/*
 * When a flip on an internal firmware 27 panel is reported to have happened.
 * 0: when its completion callback ran, less a correction that depends on how
 * late the swap was submitted. 1: when the completion message arrived, as is,
 * as on the firmware 26.6 panels.
 */
static bool panel_flip_receive_time;
module_param(panel_flip_receive_time, bool, 0644);
MODULE_PARM_DESC(panel_flip_receive_time,
		 "Internal firmware 27 panel: stamp a flip with its completion message's arrival (default 0)");

static bool dcp_panel_receive_time(struct apple_dcp *dcp)
{
	return READ_ONCE(panel_flip_receive_time) &&
	       dcp->fw_compat == DCP_FIRMWARE_V_27_0 && dcp_has_panel(dcp);
}

/* The time of the swap completion being handled. */
ktime_t dcp_swap_complete_time(struct apple_dcp *dcp)
{
	if (dcp->iomfb_rx_ns && dcp_panel_receive_time(dcp))
		return ns_to_ktime(dcp->iomfb_rx_ns);
	return ktime_get();
}

'''

EDITS = {
    DRM + "dcp.c": [
        ("/* copied and simplified from drm_vblank.c */\n",
         PARAM + "/* copied and simplified from drm_vblank.c */\n"),
        ("\t\t\tdcp_crtc_send_page_flip_event(crtc, crtc->event, now, dcp->swap_start);\n",
         "\t\t\tdcp_crtc_send_page_flip_event(crtc, crtc->event, now,\n"
         "\t\t\t\t\t\t      dcp_panel_receive_time(dcp) ?\n"
         "\t\t\t\t\t\t      KTIME_MIN : dcp->swap_start);\n"),
        ("\t\tdcp->ext26_rx_ns = received_ns;\n\tdcp_recv_msg(cookie, endpoint, message);\n",
         "\t\tdcp->ext26_rx_ns = received_ns;\n"
         "\t/* The receive queue is ordered: this message's callbacks run below. */\n"
         "\tif (endpoint == IOMFB_ENDPOINT)\n\t\tdcp->iomfb_rx_ns = received_ns;\n"
         "\tdcp_recv_msg(cookie, endpoint, message);\n"
         "\tif (endpoint == IOMFB_ENDPOINT)\n\t\tdcp->iomfb_rx_ns = 0;\n"),
    ],
    DRM + "dcp-internal.h": [
        ("\tktime_t swap_start;\n",
         "\tktime_t swap_start;\n"
         "\t/* Arrival of the IOMFB message being handled, 0 outside of one. */\n"
         "\tu64 iomfb_rx_ns;\n"),
        ("bool dcp_has_panel(struct apple_dcp *dcp);\n",
         "bool dcp_has_panel(struct apple_dcp *dcp);\n"
         "ktime_t dcp_swap_complete_time(struct apple_dcp *dcp);\n"),
    ],
    DRM + "iomfb_template.c": [
        ("ns_to_ktime(dcp->ext26_rx_ns) : ktime_get();\n",
         "ns_to_ktime(dcp->ext26_rx_ns) :\n\t\t\t\t\t  dcp_swap_complete_time(dcp);\n"),
    ],
}


def edited(name, text):
    for old, new in EDITS[name]:
        if text.count(old) != 1:
            raise ValueError(f"{name}: {text.count(old)} matches for {old[:60]!r}")
        text = text.replace(old, new)
    return text


def build():
    out = []
    for name in EDITS:
        old = (TREE / name).read_text()
        out += difflib.unified_diff(old.splitlines(True), edited(name, old).splitlines(True),
                                    "a/" + name, "b/" + name)
    return "".join(out)


if __name__ == "__main__":
    sys.stdout.write(build())
