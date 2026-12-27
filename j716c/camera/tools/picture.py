"""One question: do the driver's two exposure settings change flicker, noise and frame rate in this room?"""
import json, os, statistics, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab
from lab import Stop

HZ, PRIO = "Power Line Frequency", "Exposure, Dynamic Framerate"
# name: (mains setting, may the frame rate drop in dim light)
SETTINGS = {"50 Hz, rate may drop (today)": (1, 1), "60 Hz, rate may drop": (2, 1), "60 Hz, rate held": (2, 0)}


def wave(a, b):
    """Size of a flicker wave between two row profiles: a straight line removed, best sine fitted, in grey levels."""
    import math
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    xm, dm = (n - 1) / 2, statistics.fmean(d)
    k = sum((i - xm) * (v - dm) for i, v in enumerate(d)) / sum((i - xm) ** 2 for i in range(n))
    d = [v - dm - k * (i - xm) for i, v in enumerate(d)]
    best = 0
    for c in [x / 10 for x in range(5, 41)]:
        s = sum(v * math.sin(2 * math.pi * c * i / n) for i, v in enumerate(d)) * 2 / n
        o = sum(v * math.cos(2 * math.pi * c * i / n) for i, v in enumerate(d)) * 2 / n
        best = max(best, math.hypot(s, o))
    return round(best, 3)


def main(rehearse):
    lab.on_signals()
    res = {"what": "picture settings", "rehearsal": rehearse, "started": time.strftime("%F %T"), "complete": False, "runs": []}
    cam, before, rows = None, None, {}
    try:
        lab.preflight(rehearse)
        cam = lab.Camera(rehearse)
        klog = lab.KernelLog()
        res["kernel_notes"] = klog.notes
        before = cam.info()
        ids = {n: before["controls"][n]["id"] for n in (HZ, PRIO)}
        res["controls_before"] = {n: before["controls"][n]["value"] for n in (HZ, PRIO)}
        names = list(SETTINGS)
        for name in names + names[::-1]:
            hz, prio = SETTINGS[name]
            cam.set(1920, 1080, 30, **{f"c{ids[HZ]}": hz, f"c{ids[PRIO]}": prio})
            now = cam.info()["controls"]
            if (now[HZ]["value"], now[PRIO]["value"]) != (hz, prio):
                raise Stop(f"the camera did not take the setting {name}")
            print(f"{time.strftime('%T')}  camera light should be ON   {name}", flush=True)
            r = cam.stream(1920, 1080, 30, 6, 1, 3)
            print(f"{time.strftime('%T')}  camera light should be OFF", flush=True)
            klog.check(name)
            rows.setdefault(name, []).append(r["rows"])
            res["runs"].append({"setting": name, "start_ms": r["start_ms"], "timing": lab.timing(r),
                                "picture": lab.picture(r, 3000), "rows_drift": r["rows_drift"],
                                "exposures_100us": sorted({s["exposure_100us"] for s in r["stats"]}),
                                "gains": [min(s["gain"] for s in r["stats"]), max(s["gain"] for s in r["stats"])]})
        a, b, c = names
        # Same setting twice shows how much the scene itself moved; that is the yardstick for the others.
        res["flicker_wave_grey_levels"] = {
            "50 against 60": [wave(x, y) for x, y in zip(rows[a], rows[b])],
            "60 against 60 held": [wave(x, y) for x, y in zip(rows[b], rows[c])],
            "each against itself": [wave(*rows[n]) for n in names]}
        res["complete"] = True
    except Stop as e:
        res["stopped"] = str(e)
        print("STOPPED:", e, flush=True)
    finally:
        rows.clear()
        if before:
            try:
                res["restored"] = cam.set(before["current"]["width"], before["current"]["height"], before["fps"],
                                          **{f"c{before['controls'][n]['id']}": before["controls"][n]["value"]
                                             for n in (HZ, PRIO)})["got"]
                now = cam.info()["controls"]
                res["controls_after"] = {n: now[n]["value"] for n in (HZ, PRIO)}
            except Exception as e:
                res["restore_failed"] = str(e)
        path = lab.save("rehearsal-picture" if rehearse else "picture", res)
        print("\nresult:", path)
    for r in res["runs"]:
        p = r["picture"]
        print(f"{r['setting']:<30} {r['timing']['fps']:>5} fps  exposure {r['exposures_100us']} x0.1 ms  gain/256 "
              f"{p['gain']}  brightness {p['y']}  noise {p['noise_space']}/{p['noise_time']}  drift {r['rows_drift']}")
    print(json.dumps({k: res.get(k) for k in ("complete", "flicker_wave_grey_levels", "kernel_notes", "controls_before", "controls_after", "restored")}))
    return 0 if res["complete"] else 1


sys.exit(main("--rehearse" in sys.argv))
