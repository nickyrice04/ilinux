# PipeWire speaker protection checks (21 December 2026)

**Integrated offline.** The project now uses [live/audiograph.py](../live/audiograph.py).
No audio session was opened. The live suites remain on hold.
Revision 2 requires the same client and link group for both halves of the filter.
All observed speaker and sense links must be established. The
[PipeWire link states](https://docs.pipewire.org/group__pw__link.html)
distinguish setup, format negotiation and buffer allocation from paused or active
links. Only the latter two states count for topology. A route feeding both the
hold sink and speaker is inconclusive. The comparator rejects incomplete and
contradictory evidence, and reports a safety failure on either build even when
their results agree.

**Dec 22 follow-up.** The split-output study shows a configuration where the service also feeds its own running, silent sink during normal playback. Its unapplied proposal requires both sets of six links to agree, proves the owner and destination types, and rejects any extra link. On the synthetic faults it admitted zero of 345 incorrect routes. Two simpler rules wrongly admitted 204 and 186. Confirm the four runtime properties with the owner before changing the verdict. A configuration alone cannot prove speaker protection or permission to play sound. The incident hold remains in effect.

This folder preserves the original evaluator proposal and tiny synthetic pw-dump
fixtures. The historical patch `caller.diff` was applied to the project, then
strengthened. Do not apply it again. The `Caller` tests reproduce it using the
text snapshots in `before/`, archived `audiograph.py` and `make_diff.py`.
Run `python3 -IB test_audiograph.py` from this folder to check them.

## Problems with the original checks

The `Regression` test class compares the original function in `before/run.txt`
with the integrated evaluator on the same fixtures.

**False passes:**
- **Empty or truncated dumps pass.** Examples: `[]`, or a dump holding only an application node.
  There is no check for a core object, for links that point at missing nodes, or for references to
  clients or devices that aren't in the dump.
- **PCM routes the regex doesn't recognize pass.** `ALSA_PATH` only matches `hw`/`plughw` at the start
  of the path. So another node can open the speaker PCM without being caught, through:
  - `sysdefault:`, `front:`, `dmix:`;
  - `plug:"hw:…"`;
  - the UCM prefix `_ucm0001.hw:…`;
  - the `api.alsa.pcm.card` and `api.alsa.pcm.device` properties;
  - a node whose card is only named on its PipeWire Device object (`device.id`).
- **Duplicate protection nodes pass.** If a client creates a second node named `sgv2.protect.j716.out`
  and links it into the speaker sink, the graph still reads as "protected".
- **A client-made protect pair passes.** Two client nodes named like the protect input and output,
  with no filter link group, wired into the speaker sink, pass as "protected". The review returns
  `inconclusive` (`protect-pair-unknown`).
- **Idle and hold count as proof.** A graph with no speaker sink (`idle`) or a held output passes every
  row. The v2 run then reports `pass`, even though no protected route was shown.

**False fail:**
- **The legitimate "protection released" state fails.** Here the speaker sink is suspended and the
  protect stage has been torn down. It fails `protect-stage`, but it is safe.

**Leaks:**
- **Client data leaks on failure.** The rows copy raw node names into the evidence (`nodes`,
  `sources`, `targets`). Those names include application stream names. Evidence is written for failed
  runs too.

**Crash:**
- **A malformed dump crashes the check.** A non-object entry, or a dict at the top level, raises
  `AttributeError` or `TypeError` instead of returning rows. The review returns `inconclusive`.

## The replacement

The result is JSON-safe:

```
{'schema': 'bridge79-audio-graph-review/1',
 'verdict': 'protected' | 'hold' | 'powered-down' | 'inconclusive' | 'unsafe',
 'safe': True | False | None,      # None = the graph cannot show either way
 'protected_route': bool,          # True only for 'protected'
 'state': ..., 'reasons': [codes], 'checks': [7 rows], 'topology': {counts and sgv2-only links}}
```

**v2 compatibility.** The `checks` are exactly `admission.REQUIRED['audio-graph']`, in order. Every
row has a boolean `ok`, so `admission.complete()` holds for every input, including garbage. Each row
also gets:
- `status`: `pass`, `fail` or `inconclusive`;
- `reasons`: fixed codes, each explained in `REASONS`.

`metrics.verdict()` is true only for `protected`.

**`unsafe` (`safe: False`).** Any of these:
- something other than the protect output links into the speaker sink, in any link state;
- the protect output or the sense source links to anything else;
- a second owner of the speaker PCM or the sense PCM;
- an alias or an unknown device on the AppleJ716 card;
- a duplicated protection node name;
- a protect or hold node that is really an ALSA device;
- a speaker or sense name used by a node that is not on that PCM;
- a protect input/output pair whose `node.link-group` differs;
- a protect output that feeds the speaker with no protect input.

A violation outranks an incomplete dump.

**`inconclusive` (`safe: None`).** Any of these:
- the dump is unreadable, not an array, empty, too large, or has duplicate JSON keys;
- objects are malformed, or two objects share an id;
- the core object is missing, or there are no nodes;
- links point at missing nodes, or `client.id`/`device.id` names a missing object;
- an ALSA card can't be resolved (a numeric index with no sysfs index, `default`, an unparseable path);
- the protected route is wired but can't be proven to work:
  - its link is in `error`, `unlinked`, or has no state;
  - the speaker sink is in `error`;
  - there is no link group to pair the protect input and output;
  - sense is not linked into the protect input;
- a running speaker sink with no route into it.

**`hold` and `powered-down` (`safe: True`, not proof).** Either the protect stage holds its output, or
there is no speaker sink, or the sink is suspended or idle with nothing feeding it. The `protect-stage`
row stays `inconclusive` with reason `held` or `powered-down`.

**No leaks.** The result only ever carries:
- the five sgv2 names;
- `other` or `unknown`;
- fixed reason codes;
- link states from a fixed set;
- counts and booleans.

It never includes an object id, a client or node name, a property value, a path or exception text,
including on malformed input. The `NoLeaks` tests check every string in the result against that
allowlist.

## Caller integration (`caller.diff`)

**`live/run.py`:**
- `eval_graph` reads the dump with `bounded.text` as before, then calls `audiograph.review_text()`.
  Unreadable input becomes `graph-unreadable`.
- `graph_checks` stays as a shim returning `(rows, summary)`. `SINK` and the other names are
  re-exported.
- The old `_pcm`, `ALSA_PATH` and the topology code are removed. `measured` becomes the review summary
  (schema, verdict, safe, protected_route, state, reasons, topology).

**New run outcome.** In `execute`, an audio-graph run that isn't `protected` and isn't `unsafe` now
ends as **`verdict: 'inconclusive'`, exit 2**, not `fail`, exit 1. `main()` saves evidence for
`inconclusive`, and `compare()` names it in its `unavailable` message. A protected graph still
passes. Nothing else changes: safety preconditions, holds, the cage, the lease and records are
untouched.

**`tests/test_offline.py`:**
- The fixtures become a whole dump: core, client, link groups, link states.
- New expectations: hold and powered-down are safe but not passing, and empty or truncated dumps are
  inconclusive.
- More alias cases are added.

**Verified here.** In a private copy of the media sources inside this folder:
- `caller.diff` applies exactly;
- the patched `AudioGraph` tests pass (6 of 6);
- the patched `eval_graph` turns a graph file into v2-complete rows.

The archived first revision is preserved only for reproducibility.
The additional `GraphEvidence` tests in `../tests/test_offline.py` exercise the current runner.

## Assumptions to confirm in one supervised read (not done here)

1. **Link group.** The sgv2 protect input and output come from one filter-chain and share
   `node.link-group`, which filter-chain sets by default. If they don't, every protected or held graph
   will be `inconclusive` with `protect-pair-unknown`. Confirm stable attribution before changing any policy.
2. **Sense linked.** A working protected route has sense linked into the protect input
   (`require_sense_bound`). Until sense is bound, for example during start-up, the route reads as
   `inconclusive` (`sense-unbound`).
3. **Device numbers.** Device 0 on AppleJ716 ("Primary", the jack) is legitimate for other nodes; any
   other unknown device on that card fails. This follows `expect.PCMS`.
4. **Link states.** pw-dump writes link `state` and node `state` with the strings used here.

## Limits

- **Origin can't be authenticated.** Node names, link groups and client ids are all chosen by
  clients. A client that recreates the whole sgv2 graph consistently would read as `protected`. The
  graph review shows wiring, not who built it. The genuine safety stops stay where they are and still
  apply: the unlock parameter (`admission.speakers_locked()`, checked before and after a run), the
  speaker self-check precondition, and the lease and cage in `run.py`.
- **The graph can't see processes outside PipeWire.** A process that opens ALSA directly, outside
  PipeWire, won't appear in the graph at all.
- **Powered-down means "nothing in this dump reaches the speaker".** A dump captured mid-restart
  that cleanly lacks the whole speaker graph looks the same as one where the graph isn't loaded.
