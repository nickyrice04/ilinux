#!/usr/bin/python3 -IB
"""Link offline return transcripts to the saved 58, 79, 58 observations.

No boot actions, current-machine queries, subprocesses or inference decisions.
Use a challenge retained separately from the unsigned capture record.
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import check as observations
import screening
from return_proof import proof

SCHEMA = 'eye79-return-series/1'
INCOMPLETE = (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError,
              RuntimeError, AttributeError, screening.Stop, proof.Stop)


def result(code, reason, findings=()):
    return code, dict(schema=SCHEMA, result=('matched', 'contradiction', 'inconclusive')[code],
                      reason=reason, transcript_findings=list(findings), scope='saved-records',
                      present_state=False, approval=False)


def load_visits(key):
    """Walk the exact links. Never choose the newest trial or a file by timestamp."""
    back = observations.load(key)
    screening.require(back['build'] == '58' and back['after_trial'] and back['reference'],
                      'missing return')
    trial = observations.load(back['after_trial'])
    base = observations.load('58-' + back['reference'])
    observations.lineage([base, trial, back])
    return base, trial, back


def check(key, raw, status, binding, challenge, plan):
    # Preserve a known contradiction even when the return observation is incomplete.
    rc, report = proof.verify(raw, status, plan)
    if rc:
        return result(rc, 'transcripts', report['findings'])
    try:
        base, trial, back = load_visits(key)
    except INCOMPLETE:
        return result(2, 'observation-series')
    if not isinstance(binding, bytes) or not 0 < len(binding) <= proof.MAX:
        return result(2, 'missing-capture')
    rc, report = proof.verify(raw, status, plan, binding, back['boot'], challenge)
    if rc or report['scope'] != 'bound-capture':
        return result(rc or 2, 'capture', report['findings'])
    # The single-transcript check knows only that the trial and return differ.
    # Here the recorded trial must also be the one referenced by the return.
    capture = screening.decode(binding)
    if capture['trial_boot'] != trial['boot']:
        return result(2, 'trial-boot')
    if challenge in (base['boot'], trial['boot'], back['boot'], proof.PLAN_SHA,
                     observations.token(base)[3:], observations.token(trial)[3:], key[3:]):
        return result(2, 'challenge-reuses-id')
    # The runbook reads raw and status first on the return boot. Compare only
    # times in that boot's CLOCK_BOOTTIME domain, never two boots' uptimes.
    if capture['status']['end'] > back['start']:
        return result(2, 'capture-after-observation')
    return result(0, 'return-and-trial-linked')


def main(argv=None):
    try:
        parser = proof.Parser(description=__doc__, allow_abbrev=False)
        for arg in ('return-key', 'raw', 'status', 'binding', 'challenge'):
            parser.add_argument('--' + arg, required=True)
        args = parser.parse_args(argv)
        def read(path):
            return observations.safe_file(Path(path).absolute(), proof.MAX)
        raw, status = read(args.raw), read(args.status)
        plan = read(proof.PLAN)
        try:
            binding = read(args.binding)
        except INCOMPLETE:
            binding = None
        rc, report = check(args.return_key, raw, status, binding, args.challenge, plan)
    except INCOMPLETE:
        rc, report = result(2, 'invalid-input')
    print(json.dumps(report, sort_keys=True))
    return rc


if __name__ == '__main__':
    sys.exit(main())
