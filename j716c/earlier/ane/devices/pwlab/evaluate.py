#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the lab runs against expectations and write parsed evidence.

  python3 -I -B evaluate.py WORKDIR EVIDENCEDIR

Raw daemon logs stay in WORKDIR; EVIDENCEDIR receives summary.json/summary.txt
and filtered log lines only. Exit 0 when every check passes and the evidence
holds neither the real hostname nor the machine id.
"""
import importlib.util
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("readiness", HERE.parent / "readiness.py")
rd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rd)

CAM, SCREEN = "lab-synthetic-camera", "lab-synthetic-screen"
FORBIDDEN_DEV = re.compile(r"chardev: /dev/(video|media|v4l|snd|accel|dri|hidraw|bus)")
KEEP = re.compile(r"V4L2 device .* disabled|is no device|device is '|portal camera permissions|"
                  r"portal PM|Portal permission store|Failed to (create|activate)|"
                  r"failed to create proxy|assertion 'proxy' failed")
# client view -> (camera visible?, why)
VIEWS = {
    "native": (True, "host client, not portal-managed"),
    "portal-unset": (False, "sandboxed app, no permission-store entry"),
    "portal-yes": (True, "permission store devices/camera = yes for this app"),
    "portal-other-app": (False, "the entry is per app id"),
    "portal-host-app": (True, "empty app id = non-sandboxed, not gated (find-portal-access.lua)"),
    "portal-no-camera-role": (True, "no Camera media role = not gated (find-portal-access.lua)"),
    "portal-no": (False, "permission store devices/camera = no"),
}


def readiness(root):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = rd.main(["--root", str(root)])
    return code, json.loads(buf.getvalue())


def load(p):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def read(p):
    try:
        return p.read_text(errors="replace")
    except OSError:
        return ""


def view(out, name):
    v = load(out / f"{name}.json")
    names = [n["name"] for n in v["nodes"]] if v else []
    return {"synced": bool(v and v["synced"]), "camera_visible": CAM in names,
            "screen_visible": SCREEN in names, "webrtc_cameras": v["webrtc_cameras"] if v else None}


def check_run(run, want):
    """want: {"disabled": n, "attempted": [...]} for a v4l2 run, None for the views run."""
    out = run / "out"
    checks = []

    def ok(name, cond, detail=""):
        checks.append({"check": name, "pass": bool(cond), "detail": detail})

    code = read(out / "exit").strip()
    ok("sandbox exit 0", code == "0", code)
    iso = read(out / "isolation.txt")
    ok("no real device nodes in sandbox", iso and not FORBIDDEN_DEV.search(iso),
       "chardevs: " + " ".join(sorted(set(re.findall(r"chardev: (\S+)", iso)))))
    run_entries = set((re.search(r"^run: (.*)$", iso, re.M) or [None, ""])[1].split())
    ok("/run holds only the fixture udev db and the lab runtime dir", iso and run_entries <= {"udev", "lab"},
       " ".join(sorted(run_entries)))
    ok("fake hostname", "hostname: lab" in iso)
    wp = read(out / "wireplumber.log")
    disabled = re.findall(r"V4L2 device (\S+) disabled", wp)
    disabled_names = sorted(disabled)
    attempted = sorted(set(re.findall(r"(/dev/video\d+) is no device", wp)))
    stalls = len(re.findall(r"assertion 'proxy' failed", wp))
    if want is None:
        want = {"disabled": 0, "attempted": []}
        ok("v4l2 monitor off: no device handled", not disabled and not attempted and not stalls)
    else:
        ok("v4l2 devices disabled by the rule", len(disabled) == want["disabled"],
           f"{len(disabled)} (want {want['disabled']})")
        ok("disabled devices are the expected ones", disabled_names == want["disabled_names"],
           f"{disabled_names} (want {want['disabled_names']})")
        ok("device WirePlumber tried to create, in syspath order", attempted == want["attempted"],
           f"{attempted} (want {want['attempted']})")
        ok("a failed device creation stalls WirePlumber (0.5.18)", stalls == len(want["attempted"]),
           f"{stalls} assertion(s)")
    views = {"native": view(out, "native")}
    ok("native client sees the synthetic camera, libwebrtc lists 1",
       views["native"]["synced"] and views["native"]["camera_visible"] and views["native"]["webrtc_cameras"] == 1,
       json.dumps(views["native"]))
    if want["attempted"]:
        views["portal-during-stall"] = view(out, "portal-during-stall")
        ok("portal-managed client gets no permissions while WirePlumber is stalled",
           not views["portal-during-stall"]["synced"], json.dumps(views["portal-during-stall"]))
    else:
        for name, (vis, why) in VIEWS.items():
            if name == "native":
                continue
            views[name] = v = view(out, name)
            ok(f"{name}: camera {'visible' if vis else 'hidden'} ({why})",
               v["synced"] and v["camera_visible"] == vis and v["screen_visible"]
               and v["webrtc_cameras"] == (1 if vis else 0), json.dumps(v))
        store = read(out / "store-after-yes.txt")
        ok("lab permission store holds the test entry", "org.example.Lab" in store and "yes" in store,
           store.strip())
    kept = [ln for ln in wp.splitlines() if KEEP.search(ln)]
    return checks, views, {"disabled": len(disabled), "disabled_names": disabled_names, "attempted": attempted,
                           "stalls": stalls}, kept


VARIANTS = ("off", "prefix", "exact")


def tsv(p):
    return [ln.split("\t") for ln in read(p).splitlines() if ln]


def check_names(work):
    """WirePlumber's matcher (match_rules names) against the model in mkroot.py."""
    model = json.loads((work / "roots/names.json").read_text())
    checks, table = [], []
    for rule in ("prefix", "exact"):
        out = work / f"match-{rule}/out"
        got = {row[2]: row[0] == "disabled" for row in tsv(out / "names.tsv") if len(row) == 3}
        ok = read(out / "exit").strip() == "0" and len(got) == len(model)
        diff = [m["name"] for m in model if got.get(m["name"]) != m[rule]]
        checks.append({"check": f"{rule} rule: WirePlumber's matcher agrees with the model on {len(model)} names",
                       "pass": ok and not diff, "detail": f"differs: {diff}"})
        for m in model:
            m.setdefault("wireplumber", {})[rule] = "disabled" if got.get(m["name"]) else "kept"
    exact_disabled = sorted(m["name"] for m in model if m["wireplumber"]["exact"] == "disabled")
    rule_names = sorted(re.findall(r'device\.product\.name = "([^"]*)"',
                                   read(HERE.parent / "m2m-rule/51-apple-m2m-exact.conf")))
    checks.append({"check": "exact rule disables exactly its 8 names and no near miss",
                   "pass": exact_disabled == rule_names and len(rule_names) == 8, "detail": str(exact_disabled)})
    webcam = [m for m in model if m["name"] == "Apple ProRes Webcam"][0]["wireplumber"]
    checks.append({"check": "Apple ProRes Webcam: prefix rule disables it, exact rule keeps it",
                   "pass": webcam == {"prefix": "disabled", "exact": "kept"}, "detail": str(webcam)})
    avd = [m for m in model if m["name"] == "avd"][0]["wireplumber"]
    checks.append({"check": "avd (the AVD driver's card name): prefix rule misses it, exact rule disables it",
                   "pass": avd == {"prefix": "kept", "exact": "disabled"}, "detail": str(avd)})
    return checks, model


def check_config(work):
    """Merged WirePlumber configuration with (B) and without (A) the exact rule."""
    runs, bad = {}, []
    for c in "ABC":
        rows = tsv(work / f"config-{c}/out/sections.tsv")
        bad += [r[0][:40] for r in rows if len(r) != 3 or not re.fullmatch(r"[0-9a-f]{64}|null", r[1])]
        runs[c] = {r[0]: r[1] for r in rows if len(r) == 3 and re.fullmatch(r"[0-9a-f]{64}|null", r[1])}
    exits = {c: read(work / f"config-{c}/out/exit").strip() for c in "ABC"}
    null = "null"
    a, b, c = runs["A"], runs["B"], runs["C"]
    others = sorted(k for k in a if k != "monitor.v4l2.rules")
    changed = [k for k in others if a.get(k) != b.get(k)]
    audio = [k for k in others if k.startswith(("monitor.alsa", "monitor.bluez", "node.software-dsp")) and a[k] != null]
    frags = read(work / "config-A/out/fragments.txt").split()
    checks = [
        {"check": "merged config opened in all three runs (A user+system, B A+rule, C system+rule), hashes only",
         "pass": all(v == "0" for v in exits.values()) and bool(a) and set(a) == set(b) == set(c) and not bad,
         "detail": f"{exits}, malformed rows: {len(bad)}"},
        {"check": f"all {len(others)} other sections identical with and without the rule (incl. {len(audio)} audio rule sections)",
         "pass": bool(others) and not changed and len(audio) >= 1, "detail": f"changed: {changed}"},
        {"check": "monitor.v4l2.rules: absent without the rule, and only the rule's own entries with it",
         "pass": a.get("monitor.v4l2.rules") == null and b.get("monitor.v4l2.rules") == c.get("monitor.v4l2.rules") != null,
         "detail": ""},
    ]
    return checks, {"sections_compared": len(others), "audio_sections": audio, "user_fragments_bound": len(frags),
                    "changed": changed, "hashes": {"A": a, "B": b}}


def main(work, evid):
    work, evid = Path(work), Path(evid)
    scenarios = json.loads((work / "roots/scenarios.json").read_text())
    report, lines, fails, total = [], [], 0, 0

    def emit(title, checks):
        nonlocal fails, total
        lines.append(f"== {title}")
        for c in checks:
            total += 1
            fails += not c["pass"]
            lines.append(f"  {'PASS' if c['pass'] else 'FAIL'}  {c['check']}" +
                         ("" if c["pass"] else f"  [{c['detail']}]"))

    for scen in scenarios:
        code, rep = readiness(work / "roots" / scen["slug"] / "root")
        rd_ids = sorted({i["id"] for i in rep["issues"]})
        cams = sorted("/dev/" + n["node"] for n in rep["video_nodes"] if n["kind"] in ("camera", "uvc-metadata"))
        hidden = sorted(set(cams) - set(scen["keeps_prefix"]))
        want_hidden = ["/dev/video2"] if scen["slug"] == "external-capture-named-apple-prores-webcam" else []
        rchecks = [{"check": "readiness.py verdict and issues match the fixture tests",
                    "pass": code == scen["readiness_exit"] and rd_ids == sorted(set(scen["readiness_issues"])),
                    "detail": f"exit {code}, {rd_ids}"},
                   {"check": "readiness.py camera nodes are exactly the nodes the exact rule keeps",
                    "pass": cams == scen["keeps_exact"], "detail": f"{cams} vs {scen['keeps_exact']}"},
                   {"check": "camera nodes the prefix rule would hide: " + (", ".join(want_hidden) or "none"),
                    "pass": hidden == want_hidden, "detail": str(hidden)}]
        emit(f"{scen['scenario']}: readiness.py", rchecks)
        entry = {"scenario": scen["scenario"], "syspath_order": scen["syspath_order"],
                 "product_names": scen["product_names"],
                 "readiness": {"exit": code, "verdict": rep["verdict"], "issues": rd_ids,
                               "camera_like_nodes": cams, "prefix_rule_hides": hidden, "checks": rchecks},
                 "expected": {v: {"keeps": scen[f"keeps_{v}"], "disables": scen[f"disables_{v}"]} for v in VARIANTS},
                 "runs": {}}
        for rule in VARIANTS:
            run = work / f"run-{scen['slug']}-rule-{rule}"
            checks, views, mon, kept = check_run(run, scen[f"rule_{rule}"])
            emit(f"{scen['scenario']}: lab, {'no' if rule == 'off' else rule} rule", checks)
            entry["runs"][f"rule_{rule}"] = {"monitor": mon, "views": views, "checks": checks}
            (evid / f"{scen['slug']}-rule-{rule}.wp-filtered.log").write_text("\n".join(kept) + "\n")
        report.append(entry)
    checks, views, mon, kept = check_run(work / "run-views", None)
    emit("client permissions (v4l2 monitor off)", checks)
    (evid / "views.wp-filtered.log").write_text("\n".join(kept) + "\n")
    nchecks, names = check_names(work)
    emit("WirePlumber matcher on probe names (match_rules names)", nchecks)
    cchecks, config = check_config(work)
    emit("merged WirePlumber config with and without the exact rule (match_rules sections)", cchecks)
    summary = {"schema": "pwlab/2", "checks": total, "failed": fails, "scenarios": report,
               "views_run": {"views": views, "checks": checks},
               "matcher": {"names": names, "checks": nchecks}, "config": {**config, "checks": cchecks}}
    text = json.dumps(summary, indent=1) + "\n"
    # Privacy lint on what goes to evidence: the real hostname and machine id must not appear.
    secrets = []
    for p in ("/proc/sys/kernel/hostname", "/etc/machine-id"):
        s = read(Path(p)).strip()
        if len(s) >= 3:
            secrets.append(s)
    blobs = [text] + [read(f) for f in evid.glob("*.log")]
    leak = any(s in b for s in secrets for b in blobs)
    lines.append(f"privacy lint (real hostname, machine id in evidence): {'LEAK' if leak else 'clean'}")
    lines.append(f"{total - fails}/{total} checks pass")
    (evid / "summary.json").write_text(text)
    (evid / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if fails == 0 and not leak else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
