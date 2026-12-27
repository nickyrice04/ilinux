# Inference preflight for the guarded trial

Run from the project root as the desktop owner.

```sh
python3 -IB summit/bridge79/inference/probe.py
```

The read-only check prints one JSON object to stdout, reads only fixed program files, receipts and system metadata, and opens no device node or model. It does not invoke the launchers, import their code, write a marker or claim a lock. It takes no overrides.

| Key | Meaning |
|---|---|
| `schema` | `bridge79.inference.probe/1` |
| `verdict`, `exit` | `pass` and 0, `regression` and 1, or `unavailable` and 2 |
| `kernel` | `build` is `58`, `79` or `other`. Known builds also expose `uptime_s`. |
| `checks`, `regressions`, `unavailable` | Observations plus machine-readable issue codes |
| `snapshot`, `holds` | Transient conditions such as an adaptive clock before CPU handoff, AC status, cooldown and allocation headroom |
| `workloads`, `blockers`, `untested` | Status of each distinct workload and the remaining qualification steps |
| `authorized` | Always false. A successful probe on 79 means the expected restrictions are present. |

For all four clients the current deployment intentionally rejects the private Vulkan driver on 79. A pass cannot authorize a live run, rearm a trial or replace the normal launch guards. See the parent trial runbook for boot verification and the watchdog deadline.

## Follow-up interfaces

The [packed computation](shape/README.md) is a separate foreground tool. It accepts no model or user input. Only the explicit run command uses hardware. The check command receives the exact current graphics pointer and a same-day local deadline. A 79 check additionally requires the matching 58 packed receipt. Read the pointer from the project root so the canonical path contains no parent-directory traversal.

The tool emits one JSON object with schema `bridge79.inference.shape-trial/1` and the fields `exit`, `verdict`, `scope`, `attempted`, `hardware_tested` and `authorized`. A successful run adds the exact `result`, aggregate `meter`, receipt path and SHA-256. Every result has zero model launches and no client authorization. The live budget is 45 seconds and the guarded hardware stop is 450 seconds of uptime. The passive inventory may be collected outside that gate.

See [the release review and smoke inputs](README.md) and [the recorded checks](EVIDENCE.md).
