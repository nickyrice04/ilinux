"""One question: with the fixed driver, does the very first camera use after a start work at a strict 1280x720?"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab
from lab import Stop

STRICT = {"width": {"exact": 1280}, "height": {"exact": 720}, "resizeMode": {"exact": "none"}}
FIVE = {(1920, 1080), (640, 480), (1280, 720), (1280, 960), (1080, 1080)}
FIXED = "2dfe6b2de5d410cde1005295f3e48b86f5929bc8"


def running():
    with open("/sys/module/apple_isp/notes/.note.gnu.build-id", "rb") as f:
        return f.read()[16:].hex()


def main(rehearse):
    lab.on_signals()
    res = {"what": "after fix", "rehearsal": rehearse, "started": time.strftime("%F %T"), "complete": False, "steps": []}
    cam, touched = None, False
    if rehearse and not os.environ.get("REHEARSE_OLD"):
        os.environ["FAKECAM_FIXED"] = "1"

    def light(expect, why):
        line = f"{time.strftime('%T')}  camera light should be {expect:<3}  {why}"
        print(line, flush=True)
        res["steps"].append(line)

    def sizes():
        s = [(x["width"], x["height"]) for x in cam.info()["sizes"]]
        if len(s) != len(FIVE) or set(s) != FIVE:
            raise Stop(f"expected the five call sizes, got {s}")
        return s

    try:
        lab.preflight(rehearse)
        if not rehearse and running() != FIXED:
            raise Stop("the fixed driver is not the one running: install it and restart first")
        cam = lab.Camera(rehearse)
        klog = lab.KernelLog()
        res["kernel_notes"] = klog.notes
        if cam.detected():
            raise Stop("the camera was already used since this start, so the first use cannot be tested. Restart first")
        light("OFF", "asking the driver which sizes it has")
        res["before"] = cam.info()
        res["sizes_before_first_use"] = sizes()
        if cam.detected():
            raise Stop("asking for sizes woke the camera")
        klog.check("questions")
        light("ON", "about 2 s: a headless page insists on 1280x720, the first use since the start")
        touched = True
        res["strict_page_first_use"] = page = lab.browser({**STRICT}, fake=rehearse)
        light("OFF", "page closed")
        klog.check("strict page")
        if not page.get("ok"):
            raise Stop(f"the strict page did not get the camera: {page}")
        res["sizes_after_first_use"] = sizes()
        for w, h in ((1280, 720), (1920, 1080)):
            light("ON", f"{w}x{h} for 6 s")
            r = cam.stream(w, h, 30, 6, 15)
            light("OFF", "stopped")
            klog.check(f"{w}x{h}")
            res[f"{w}x{h}"] = {**{k: r[k] for k in ("asked", "got", "frames", "start_ms", "first_frame_ms", "stop_ms")},
                               "timing": lab.timing(r), "picture": lab.picture(r, 3000)}
            t = res[f"{w}x{h}"]["timing"]
            if t["lost"] or t["bad"]:
                raise Stop(f"{w}x{h}: {t['lost']} lost and {t['bad']} damaged frames")
        res["complete"] = True
    except Stop as e:
        res["stopped"] = str(e)
        print("STOPPED:", e, flush=True)
    finally:
        if cam and touched and "before" in res:
            try:
                b = res["before"]
                res["restored"] = cam.set(b["current"]["width"], b["current"]["height"], b["fps"])["got"]
            except Exception as e:
                res["restore_failed"] = str(e)
        print("\nresult:", lab.save("rehearsal-after-fix" if rehearse else "after-fix", res))
    print(json.dumps({k: v for k, v in res.items() if k not in ("steps", "before")}, indent=1))
    return 0 if res["complete"] else 1


sys.exit(main("--rehearse" in sys.argv))
