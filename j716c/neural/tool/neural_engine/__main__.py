# SPDX-License-Identifier: MIT
"""neural: run an ordinary neural network (an ONNX file) on the Neural Engine, or on the processor when that is not possible."""
import argparse
import sys
import time

import numpy as np

import neural_engine
from neural_engine import guard, model


def pairs(items, what):
    out = {}
    for x in items or ():
        name, sep, value = x.rpartition("=")
        if not sep:
            sys.exit(f"write {what} as NAME={'1,3,256,256' if what == '--size' else 'FILE.npy'}")
        out[name] = value
    return out


def load(args):
    sizes = {k: tuple(int(n) for n in v.replace("x", ",").split(",")) for k, v in pairs(args.size, "--size").items()}
    feeds = {k: np.load(v, allow_pickle=False) for k, v in pairs(args.input, "--input").items()}
    try:
        m = neural_engine.open(args.model, sizes, sample=feeds or None, tolerance=args.tolerance / 100, again=args.again,
                               engine=not args.processor, say=lambda text: print(f"  {text} ...", file=sys.stderr, flush=True))
    except neural_engine.NeedSizes as e:
        sys.exit(f"{e}: --size NAME=1,3,256,256")
    print(f"{args.model}: runs on the {m.where} ({m.why})")
    return m, feeds


def middle(run, count=50):
    times = []
    for _ in range(count):
        start = time.perf_counter()
        run()
        times.append(1e3 * (time.perf_counter() - start))
    return sorted(times[count // 5:])[len(times[count // 5:]) // 2]


# Measured on this laptop with one small model (blur/results). After each answer the kernel keeps memory and the chip's
# interconnect fast for a moment. So an answer on its own costs the engine about 0.1 J however small the model is, and from about
# 25 answers a second this extra is a steady 2.3 W. Calculating adds 5.5 W, one busy processor core draws about 12 W.
ALONE_J, STEADY_W, CALCULATING_W, CORE_W = 0.1, 2.3, 5.5, 12.0


def advice(engine_ms, core_ms):
    """When does the engine draw less than the processor? Rough: one model's numbers for all."""
    processor_j, engine_j = CORE_W * core_ms / 1e3, CALCULATING_W * engine_ms / 1e3
    if processor_j <= engine_j:
        return "the processor draws less"
    if processor_j >= ALONE_J:
        return "the engine draws less"
    return (f"the engine draws less for many answers in one go; spread out evenly, only from about "
            f"{STEADY_W / (processor_j - engine_j):.0f} a second, below that the processor does")


def check(args):
    m, feeds = load(args)
    with m:
        d = m.record.data if m.record else {}
        for name, c in d.get("check", {}).items():
            print(f"  {name}: typical difference from the 32-bit answer {100 * c['relative']:.2f}%, largest {c['largest']:.3g} "
                  f"(compared with {d['sample']})")
        rng = np.random.default_rng(2)
        feeds = feeds or {k: rng.random(s, np.float32) for k, s in m.inputs.items()}
        if m.where == "engine":
            engine = middle(lambda: m.run(feeds))
            m.processor()
            start = time.process_time()
            processor = middle(lambda: m.processor().run(feeds))
            core = 1e3 * (time.process_time() - start) / 50
            print(f"  loaded in {m.load_ms:.0f} ms; one answer takes {engine:.2f} ms on the engine, {processor:.2f} ms on "
                  f"{m.threads} processor cores")
            print(f"  power, a rough estimate: {advice(engine, core)}")


def run(args):
    m, feeds = load(args)
    with m:
        if sorted(feeds) != sorted(m.inputs):
            sys.exit("give every input with --input NAME=FILE.npy: " + ", ".join(m.inputs))
        start = time.perf_counter()
        out = m.run(feeds)
        print(f"  answered by the {m.last} in {1e3 * (time.perf_counter() - start):.2f} ms")
    if args.output:
        np.savez(args.output, **out)
    for k, v in out.items():
        print(f"  {k}: {'x'.join(map(str, v.shape))}, from {v.min():.4g} to {v.max():.4g}")


def listing(_):
    total = 0
    for r in model.records():
        d, size = r.data, r.size()
        total += size
        bad = [f"went wrong on kernel {k}: {v}" for k, v in d.get("runs", {}).items() if v != "ok"]
        where = "processor" if d["verdict"] != "engine" or bad else "engine"
        sizes = ", ".join(f"{k} {'x'.join(map(str, v))}" for k, v in d["inputs"].items())
        print(f"{r.folder.name[:8]}  {d['model']}  [{sizes}]  {where}: {bad[0] if bad else d['why']}  ({size / 1e6:.1f} MB)")
    print(f"{total / 1e6:.1f} MB in {model.STORE}")


def forget(args):
    import shutil
    for r in model.records():
        if args.which == "all" or r.folder.name.startswith(args.which) or r.data["model"] == args.which:
            shutil.rmtree(r.folder)
            print(f"forgot {r.data['model']} ({r.folder.name[:8]})")


def status(_):
    try:
        s = guard.state()
        guard.Guard().close()
        print(f"The engine is ready ({'off, no power used' if s['power'] == 'suspended' else 'powered'}); {s['jobs']} runs since start-up.")
    except guard.Unfit as e:
        print(f"Models run on the processor: {e}.")


def main():
    ap = argparse.ArgumentParser(prog="neural", description=__doc__.split(": ", 1)[1])
    sub = ap.add_subparsers(required=True, metavar="COMMAND")
    for name, do, text in (("check", check, "say where a model runs and why, how exact and how fast"), ("run", run, "run a model once")):
        p = sub.add_parser(name, help=text)
        p.set_defaults(do=do)
        p.add_argument("model")
        p.add_argument("--input", action="append", metavar="NAME=FILE.npy", help="real input; also used for the first comparison")
        p.add_argument("--size", action="append", metavar="NAME=1,3,256,256", help="needed when the model leaves sizes open")
        p.add_argument("--tolerance", type=float, default=100 * model.TOLERANCE, metavar="PERCENT", help="allowed typical difference")
        p.add_argument("--again", action="store_true", help="forget what is stored about it and start over")
        p.set_defaults(processor=False)
        if name == "run":
            p.add_argument("--processor", action="store_true", help="do not use the engine")
            p.add_argument("--output", metavar="FILE.npz")
    sub.add_parser("list", help="models seen so far, and where they run").set_defaults(do=listing)
    p = sub.add_parser("forget", help="delete what is stored about a model")
    p.set_defaults(do=forget)
    p.add_argument("which", help="number or file name from the list, or all")
    sub.add_parser("status", help="is the engine usable now").set_defaults(do=status)
    args = ap.parse_args()
    args.do(args)


if __name__ == "__main__":
    main()
