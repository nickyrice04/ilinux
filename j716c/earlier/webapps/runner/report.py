#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Turn one trial's evidence into a per-mode verdict and a per-app profile suggestion.

  python3 -I -B runner/report.py [EVIDENCE_DIR]     (default: newest evidence/trial-*)

A GPU mode is "qualified" when the browser ran sandboxed without abort or GPU
process trouble, WebGL 2 ran on the hardware renderer, and every WebGL 2,
canvas, video and WebCodecs check passed with steady pacing (rAF median within
16.7 +- 2 ms, jank <= 5 %). WebGPU may be unavailable (Chromium does not offer
it for this GPU without unsafe flags); if offered it must pass. The suggestion is
the first qualified mode of default, angle-gl, angle-vulkan, else software when
its canvas, video and WebCodecs checks pass. Headless qualification is necessary,
not sufficient: Wayland presentation is not exercised, so confirm by use.
Reads only the evidence directory; prints, writes nothing.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORDER = ("default", "angle-gl", "angle-vulkan")
ROUTES = {"wl-default": "default", "wl-gl": "angle-gl", "wl-vulkan": "angle-vulkan",
          "x11": "xwayland"}
NEED_GPU = ("webgl2", "canvas2d", "video", "webcodecs")
NEED_SW = ("canvas2d", "video", "webcodecs")


def page_ok(p):
    return bool(p) and not p.get("timeout") and not p.get("error") and p.get("failed", 1) == 0 and p.get("passed", 0) > 0


def pacing_ok(p,hz=60):
    pace = (p.get("metrics") or {}).get("raf_interval_ms") or {}
    if not pace.get("n"):
        return True
    return hz in (60,120) and abs(pace.get("median", 0) - 1000/hz) <= 120/hz and pace.get("jank_pct", 100) <= 5


def judge(m):
    why = []
    if m.get("errors") or m.get("exit_code", 0) != 0:
        why.append("browser or fixture error")
    if m["mode"].startswith("wl-") and m.get("surface") != "xdg_shell":
        why.append("Wayland surface unconfirmed")
    if m["mode"] == "x11" and m.get("surface") != "xwayland":
        why.append("XWayland surface unconfirmed")
    if m.get("compositor") == "gles2" and not (m.get("class") or {}).get("accelerated"):
        why.append("hardware browser compositing unavailable")
    if not m.get("browser"):
        why.append("browser did not start")
    if m.get("aborted"):
        why.append(f"aborted: {m['aborted']}")
    if not (m.get("sandbox") or {}).get("adequate"):
        why.append("sandbox not confirmed adequate")
    aux = (m.get("gpu") or {}).get("aux") or {}
    if aux.get("sandboxed") is not True or aux.get("inProcessGpu") is not False:
        why.append("GPU process sandbox not independently confirmed")
    if (m.get("gpu_process") or {}).get("verdict") != "ok":
        why.append(f"gpu process {(m.get('gpu_process') or {}).get('verdict')}")
    pages = m.get("pages", {})
    need = NEED_GPU if m["mode"] != "software" else NEED_SW
    for name in need:
        p = pages.get(name) or {}
        if p.get("page", name) != name or p.get("mode", m["mode"]) != m["mode"]:
            why.append(f"{name} wrong page or mode")
        elif not page_ok(p):
            why.append(f"{name} not passing")
        elif ((name in ("webgl2", "canvas2d") and
               ((p.get("metrics") or {}).get("raf_interval_ms") or {}).get("n", 0) < 100) or
              not pacing_ok(p,m.get("refresh",60))):
            why.append(f"{name} pacing unsteady")
    w = pages.get("webgpu") or {}
    if w.get("adapter") and not page_ok(w):
        why.append("webgpu offered but failing")
    elif w.get("timeout") or w.get("error") or w.get("failed") or not w:
        why.append("webgpu failed to report availability")
    if "webwork" in pages and not (page_ok(pages["webwork"]) and pacing_ok(pages["webwork"],m.get("refresh",60))):
        why.append("extended compute or rendering failed")
    if m["mode"] != "software":
        ren = (pages.get("webgl2") or {}).get("renderer") or {}
        if not ren or ren.get("software"):
            why.append("WebGL 2 not on the hardware renderer")
    return not why, why


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    d = Path(argv[0]) if argv else max((ROOT / "evidence").glob("trial-*"), default=None)
    if not d or not (d / "results.json").exists():
        print("no trial evidence found", file=sys.stderr)
        return 2
    modes = {m["mode"]: m for m in json.loads((d / "results.json").read_text())["modes"]}
    guard = json.loads((d / "guard.json").read_text()) if (d / "guard.json").exists() else {}
    print(f"evidence {d.name}: aborted {guard.get('aborted') or 'no'}, SoC die max {guard.get('soc_die_c_max')} C, "
          f"modes not run {guard.get('modes_not_run') or 'none'}")
    verdict = {}
    for name, m in modes.items():
        ok, why = judge(m)
        verdict[name] = ok
        print(f"{name:13} {'QUALIFIED' if ok else 'not qualified'}" + (f": {'; '.join(why)}" if why else ""))
    desktop = any(k.startswith("wl-") or k == "x11" for k in modes)
    if desktop:
        pick = next((v for k,v in ROUTES.items() if verdict.get(k)), None)
    else:
        pick = next((k for k in ORDER if verdict.get(k)), None) or ("software" if verdict.get("software") else None)
        print("Headless result only. A private Wayland trial is needed before choosing a desktop profile.")
    if guard.get("aborted") or guard.get("refused"):
        pick = None
    elif desktop:
        gpu = [v for k,v in ROUTES.items() if verdict.get(k) and
               hardware_webgpu(modes[k])]
        print("Directly tested desktop profiles with hardware WebGPU:", ", ".join(gpu) or "none")
    print(f"\nsuggested per-app profile: {pick or 'none (keep apps as they are)'}")
    if pick:
        print(f"  perapp/webapp_gfx.py plan NAME URL --profile {pick}   (then install --apply after review)")
    return 0


def hardware_webgpu(m):
    w = m["pages"].get("webgpu") or {}
    a = w.get("adapter") or {}
    return (page_ok(w) and w.get("page")=="webgpu" and w.get("mode")==m["mode"]
            and a.get("software") is False and a.get("fallback") is False
            and (w.get("metrics",{}).get("raf_interval_ms") or {}).get("n",0) >= 100
            and pacing_ok(w,m.get("refresh",60)))


if __name__ == "__main__":
    sys.exit(main())
