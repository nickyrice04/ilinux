"""Check the December 22 review in place. The only executable option replays archived data."""
from pathlib import Path
import io, re, sys, zipfile
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
CHECKS = HERE / "checks"
sys.path[:0] = list(map(str, [HERE, CHECKS, CHECKS/"release", HERE/"dayone", HERE/"dispatch"]))
from archives import ROOT, decode, need, read, sha, text
import audit, identity, pack, ready, replay, selftest
# Commit to the precise set of readers, tests, assignments and change proposals.
BOOKS = {
    "replay.json":"7be2ddf2c684dfff134d424192a45af08dff30e7a9f89498934ecb7bd08fa24a",
    "selftest.json":"b7d92d224e46dfc05e64a166664e5dbc878a59c2fec370016995bd4f685fb3c3",
    "dispatch/runtime.json":"73aef14168ae35084d2eb1d9952396a87221e1de558cb296b7c6448b8b362a65",
    "dayone/ledger.json":"c606905411db6a4e3c6ddca189373f59e18fbca22fd4cc3e60640d9b4818f937"
}
DOCS = """README.md NEXT.md VERIFY.md TRACKER.md CROSSCHECK.md tools/transition/README.md
checks/startup/mixed/README.md checks/startup/recovery/README.md checks/startup/README.md
checks/health/preview/README.md checks/health/README.md checks/release/README.md
checks/build-input/README.md checks/build-input/PLAN.md""".split()

def frozen(name):
    raw = read(HERE/name)
    need(sha(raw) == BOOKS[name], "review index changed: " + name)
    return decode(raw)

def indexes(results, tests):
    pairs = [(replay.rel(b), replay.rel(a)) for a,b,_ in replay.comparisons()]
    need(len(pairs) == len(results) == len(dict(pairs)) == 55 and
         {k:r["verifier"] for k,r in results.items()} == dict(pairs), "result set")
    for key, row in results.items():
        need(sha(read(HERE/key)) == row["result"] and
             sha(read(HERE/row["verifier"])) == row["source"], "result or verifier changed: " + key)
    suites = tests["suites"]
    names = selftest.SUITES.split()
    need(len(suites) == len(names) == 38 and set(suites) == set(names), "suite set")
    for name,row in suites.items():
        need(type(row["tests"]) is int and row["tests"] > 0 and
             sha(read(HERE/(name+".py"))) == row["sha256"], "test changed: " + name)
    need(sum(r["tests"] for r in suites.values()) == tests["verified"] == 486, "test count")
    return len(results), len(suites), tests["verified"]

def sources(ledger):
    summary = identity.inspect(identity.Tree(ROOT), ledger)
    need(summary["ok"] and not summary["overlap"] and len(summary["changes"]) == 6,
         "candidate sources, shared edits or rollback inputs changed")
    for name,c in summary["changes"].items():
        need(c["state"] == ("no patch" if name == "camera strip" else "ready"),
             "checkout is no longer the December 22 base: " + name)
    return len(summary["changes"])

def release_diffs(names, observed):
    want = {name:"different" for name in names}
    need(len(names) == len(want) == 10 and ready.PROGRAM in want and
         "summit/ai/release_once.py" in want, "release entries")
    want[ready.PROGRAM] = "previous executable"
    want["summit/ai/release_once.py"] = "missing"
    need(observed == want, "checkout diverged from the reviewed baseline")
    return len(want)

def package():
    regenerated = pack.artifact()
    need(read(pack.OUT) == regenerated, "inert release changed")
    plan = ready.book()
    with zipfile.ZipFile(io.BytesIO(regenerated)) as z:
        count = release_diffs(z.namelist(), ready.check(ROOT, plan))
    return len(plan), count

def local_links(p, body):
    count = 0
    for url in re.findall(r"\]\(([^)]+)\)", body):
        d = urlsplit(url)
        if d.scheme in ("https","http"): continue
        need(not d.scheme and not d.netloc, "unexpected link type in " + p.name)
        if not d.path: continue
        dest = (p.parent / unquote(d.path)).resolve()
        need(dest.is_relative_to(ROOT) and dest.exists(), "local link in "+p.name+": "+d.path)
        count += 1
    return count

def publication():
    import report
    data = report.measures()
    generated = report.verify(report.full(data), False)
    need((generated+"\n").encode() == read(HERE/"index.html"), "rendered report differs")
    report.verify(report.inline(data), True)
    return sum(local_links(HERE/p,read(HERE/p).decode("utf8")) for p in DOCS)

def exact(name, value):
    need(text(value).encode() == read(HERE/name), "regenerated index differs: "+name)

def run(deep=False):
    counts = indexes(frozen("replay.json"),frozen("selftest.json"))
    assignments = audit.audit(frozen("dispatch/runtime.json"))
    need(len(assignments)==76 and all(
        r["state"]=="succeeded" and r["stage"]=="settled" and
        r["settings"]["runtime"]=={"model":"claude-opus-5-6","effort":"xhigh","source":"admitted"}
        for r in assignments.values()), "worker admissions")
    base = sources(frozen("dayone/ledger.json"))
    inputs,changes = package()
    links = publication()
    if deep:
        exact("replay.json", replay.run())
        exact("selftest.json", selftest.test())
    return dict(archive_matches=True, replayed=deep, results=counts[0], suites=counts[1],
                tests=counts[2], assignments=len(assignments), candidate_groups=base,
                local_links=links, release_inputs=inputs, checkout_differences=changes,
                installed_state_checked=False, deployment_authorized=False)

def main(args):
    if args not in ([],["--json"],["--replay"],["--replay","--json"]):
        print("Usage: python3 -IBS review.py [--replay] [--json]",file=sys.stderr)
        return 2
    try:
        result = run("--replay" in args)
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,ImportError,zipfile.BadZipFile) as exc:
        print("Review unavailable:",str(exc)[:250], file=sys.stderr)
        return 1
    if "--json" in args:
        print(text(result),end="")
    else:
        verb = "Replayed" if result["replayed"] else "Checked saved identities for"
        print(verb, "{results} results and {tests} tests across {suites} suites.".format(**result))
        print("{assignments} worker assignments, {candidate_groups} source groups and {local_links} local links match.".format(**result))
        print("The reviewed package covers {release_inputs} paths. The checkout still differs in {checkout_differences} as expected.".format(**result))
        print("No installed file or device was checked. This does not authorize an update.")
    return 0

if __name__=="__main__": raise SystemExit(main(sys.argv[1:]))
