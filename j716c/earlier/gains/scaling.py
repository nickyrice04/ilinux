"""Aggregate response of the AC controller from validated application trials."""
from bisect import bisect_left, bisect_right
from collections import Counter
import math
import statistics

STOCK_MHZ = (1992, 1992, 1980)


def check(value, why):
    if not value:
        raise ValueError(why)


def idle(sample):
    return (sample["request"] == sample["applied"] == 2100 and
            tuple(sample["high"]) == STOCK_MHZ)


def above_stock(sample):
    """Count clusters with a reported current frequency above their stock ceiling.

    scaling_cur_freq can be a driver request or estimate. This is distinct from
    both the configured scaling_max_freq and measured cycles on a worker.
    """
    values = sample["cur"]
    check(len(values) == 3 and all(type(mhz) is int and mhz > 0 for mhz in values),
          "invalid frequency sample")
    return sum(value > ceiling for value, ceiling in zip(values, STOCK_MHZ))


def sample_jobs(items, trace):
    """Use only ordinary study jobs with measured busy CPU count and recovery.

    Keep probes, separate PMU harnesses, setup and compile steps out of the
    response distribution. A busy job has >=4 busy CPUs on average for >=1s.
    That is a summary group, not a simulation of controller eligibility.
    """
    times = [q["t"] for q in trace]
    check(all(a < b for a, b in zip(times, times[1:])), "clock order")
    rows = []
    jobs = [item for item in items if item.get("event") == "job"]
    for index, item in enumerate(jobs):
        stats = item.get("stats", {})
        if "raised_pct" not in stats:
            continue
        start, end = (item["job"][k] for k in ("begin", "end"))
        left, right = bisect_left(times, start), bisect_right(times, end)
        check(0 < left < right < len(times), "job outside sampled interval")
        samples = trace[left:right]
        mode = samples[0]["mode"]
        check(idle(trace[left-1]) and all(q["mode"] == mode for q in samples),
              "start conditions or CPU selection")
        high = [q for q in samples if q["high"][0] > STOCK_MHZ[0]]
        counts = [above_stock(q) for q in samples]
        clock = [q["t"] for q, n in zip(samples, counts) if n]
        before = trace[left-1]
        check(above_stock(before) == 0, "frequency already raised before launch")
        stop = bisect_right(times, end + 7)
        if index + 1 < len(jobs):
            stop = min(stop, bisect_left(times, jobs[index+1]["job"]["begin"]))
        check(stats["s"] == end - start and
              stats["busy"] == statistics.mean(q["busy"] for q in samples),
              "CPU load summary")
        first = high[0]["t"] - start if high else None
        check(first == stats["raised_s"], "boost onset")
        release = None
        if high:
            # A subsequent job cannot count as a return to the idle limits.
            for i in range(right, stop):
                if idle(trace[i]):
                    release = times[i] - end
                    break
            check(release is not None and release == stats["restored_s"],
                  "controller did not release during recovery")
        back = None
        if clock:
            back = next((q["t"] - end for q in trace[right:stop]
                         if idle(q) and above_stock(q) == 0), None)
        rows.append(dict(mode=mode, busy=stats["busy"], elapsed=end-start,
                         current=clock[0]-start if clock else None,
                         recovered=back, all_clusters=3 in counts,
                         clock_pct=100 * len(clock) / len(samples),
                         first=first, release=release, covered=100*len(high)/len(samples)))
    return rows


def metrics(rows):
    def series(key):
        values = sorted(r[key] for r in rows if r[key] is not None)
        if not values:
            return None
        return dict(n=len(values), median=statistics.median(values),
                    p95=values[math.ceil(.95*len(values))-1], maximum=values[-1])
    return dict(jobs=len(rows), raised=sum(r["first"] is not None for r in rows),
                returned=sum(r["release"] is not None for r in rows),
                first_s=series("first"), release_s=series("release"),
                time_with_raised_ceiling_pct=series("covered"),
                current_mhz_observations=dict(
                    exceeded_stock=sum(r["current"] is not None for r in rows),
                    all_three_at_once=sum(r["all_clusters"] for r in rows),
                    recovered=sum(r["recovered"] is not None for r in rows),
                    first_s=series("current"), recovery_s=series("recovered"),
                    samples_over_stock_pct=series("clock_pct")))


def report(rows, intervals):
    spans = sorted(intervals, key=lambda x: x["first"])
    check(all(x["last"] < y["first"] for x, y in zip(spans, spans[1:])),
          "overlapping observations")
    services = {k: sorted({tuple(r["services"][k]) for r in spans}) for k in spans[0]["services"]}
    normal = [r for r in rows if r["mode"] == "H"]
    busy = [r for r in normal if r["elapsed"] >= 1 and r["busy"] >= 4]
    return dict(modes=dict(Counter(r["mode"] for r in rows)),
                observation_span_s=spans[-1]["last"]-spans[0]["first"],
                service_pid_and_restarts=services, panel_values=sorted({r["panel"] for r in spans}),
                adaptive=metrics(normal), parallel=metrics(busy),
                stock=metrics([r for r in rows if r["mode"] == "S"]))
