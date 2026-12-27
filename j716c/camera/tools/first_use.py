"""One question: what changes at the camera's first use after a start, and what does 1080p30 cost?"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab
from lab import Stop

STRICT = {"width": {"exact": 1280}, "height": {"exact": 720}, "resizeMode": {"exact": "none"}}


def main(rehearse):
    lab.on_signals()
    res = {"what": "first use", "rehearsal": rehearse, "started": time.strftime("%F %T"), "complete": False,
           "steps": [], "windows": {}}
    cam = sampler = None
    touched = False

    def light(expect, why):
        line = f"{time.strftime('%T')}  camera light should be {expect:<3}  {why}"
        print(line, flush=True)
        res["steps"].append(line)

    try:
        lab.preflight(rehearse)
        cam = lab.Camera(rehearse)
        klog = lab.KernelLog()
        res["kernel_notes"] = klog.notes
        res["first_use_still_ahead"] = first = not cam.detected()
        res["power_before"] = cam.powered()

        light("OFF", "asking the driver which sizes it has")
        res["before"] = cam.info()
        if first:
            light("OFF", "a headless page insists on 1280x720, which should be refused")
            res["browser_before"] = lab.browser({**STRICT}, fake=rehearse)
        klog.check("questions before first use")
        res["questions_woke_camera"] = cam.detected() if first else None
        res["power_after_questions"] = cam.powered()

        sampler = lab.Sampler(cam)
        sampler.start()

        def idle(name, seconds):
            light("OFF", f"idle for {seconds} s")
            t0 = time.monotonic()
            time.sleep(seconds)
            res["windows"][name] = lab_window(t0 + 3, t0 + seconds)

        def lab_window(a, b):
            return sampler.window(a, b)

        def stream(name, w, h, seconds, every):
            nonlocal touched
            touched = True
            light("ON", f"{w}x{h} for {seconds} s")
            r = cam.stream(w, h, 30, seconds, every)
            light("OFF", "stopped")
            # t_start and t_stop are CLOCK_MONOTONIC, as time.monotonic().
            if seconds > 8:
                res["windows"][name] = lab_window(r["t_start"] / 1e3 + 4, r["t_stop"] / 1e3)
            own = (r["cpu_ms"] - r["stats_cpu_ms"]) / (r["t_stop"] - r["t_start"])
            res[name] = {k: r[k] for k in ("asked", "got", "rate", "frames", "open_ms", "start_ms", "first_frame_ms",
                                           "stop_ms", "cpu_ms", "stats_cpu_ms", "copy_ms")}
            res[name].update(timing=lab.timing(r), capture_cores=round(own, 4),
                             start=lab.picture({**r, "stats": r["stats"][:2]}), settled=lab.picture(r, 3000),
                             brightness_by_time=[[round(r["ts"][s["n"]]), round(s["y"], 1), s["gain"],
                                                  s["exposure_100us"]] for s in r["stats"]][:60])
            klog.check(name)
            return r

        idle("idle_1", 13)
        r = stream("first_1080p", 1920, 1080, 20, 15)
        stop = r["t_stop"] / 1e3
        idle("idle_2", 13)
        off = [x[0] - stop for x in sampler.rows if x[0] > stop and x[4] == "suspended"]
        res["camera_power_off_after_s"] = round(off[0], 1) if off else None

        res["after"] = after = cam.info()
        stream("then_720p", 1280, 720, 14, 15)
        for s in after["sizes"]:
            if (s["width"], s["height"]) not in ((1920, 1080), (1280, 720)):
                stream(f"then_{s['width']}x{s['height']}", s["width"], s["height"], 2.5, 15)
        idle("idle_3", 11)
        light("ON", "the same strict page again, about 2 s")
        res["browser_after"] = lab.browser({**STRICT}, fake=rehearse)
        light("OFF", "finished")
        klog.check("browser after first use")
        res["complete"] = True
    except Stop as e:
        res["stopped"] = str(e)
        print("STOPPED:", e, flush=True)
    finally:
        if sampler:
            sampler.done.set()
        if cam and touched:
            try:
                b = res["before"]
                res["restored"] = cam.set(b["current"]["width"], b["current"]["height"], b["fps"])["got"]
            except Exception as e:
                res["restore_failed"] = str(e)
        path = lab.save("rehearsal-first-use" if rehearse else "first-use", res)
        print("\nresult:", path)
    w = res["windows"]
    print(json.dumps({
        "complete": res["complete"], "sizes_before": len(res.get("before", {}).get("sizes", [])),
        "sizes_after": len(res.get("after", {}).get("sizes", [])),
        "strict_page_before": res.get("browser_before"), "strict_page_after": res.get("browser_after"),
        "windows_median_watts_sd_busy_cores": {k: v and [v["watts_median"], v["watts_sd"], v["busy_cores"]] for k, v in w.items()},
        "timing": res.get("first_1080p", {}).get("timing"), "start_ms": res.get("first_1080p", {}).get("start_ms"),
        "kernel_notes": res.get("kernel_notes")}, indent=1))
    return 0 if res["complete"] else 1


sys.exit(main("--rehearse" in sys.argv))
