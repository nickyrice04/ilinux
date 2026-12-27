#!/usr/bin/python3 -IB
"""Write caller.diff: wire graph-review/audiograph.py into live/run.py as live/audiograph.py.

Reads live/run.py and tests/test_offline.py as text and writes only graph-review/caller.diff. Every
edit is an exact, unique text replacement, so a change upstream makes this fail loudly instead of
producing a diff that applies somewhere else. Apply from summit/bridge79/media with
`patch -p1 --dry-run < graph-review/caller.diff` first.
"""
import difflib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BEFORE = HERE / 'before'

RUN_EDITS = [
    ("""Exit 0 pass, 1 a check or safety precondition failed, 2 refused, aborted by a guard or unavailable.
""",
     """Exit 0 pass, 1 a check or safety precondition failed, 2 refused, aborted by a guard, unavailable or
inconclusive (audio-graph: safe but no proven protected route, or a graph that cannot show either way).
"""),
    ("from live import bounded, cage, guard, metrics  # noqa: E402\n",
     "from live import audiograph, bounded, cage, guard, metrics  # noqa: E402\n"),
    ("""SINK, SENSE = 'sgv2.speaker.j716', 'sgv2.sense.j716'
PROTECT_IN, PROTECT_OUT, HOLD = 'alsa_output.platform-sound.RawSpeakers', 'sgv2.protect.j716.out', 'sgv2.hold.j716'
ALSA_PATH = re.compile(r'^(?:plug)?hw:(?:CARD=)?([A-Za-z0-9_]+)(?:,(?:DEV=)?(\\d+))?')


def _pcm(props, card_ids):
    \"\"\"(card, device) when a node drives an AppleJ716 PCM, from its ALSA path or ALSA properties.\"\"\"
    m = ALSA_PATH.match(str(props.get('api.alsa.path', '')))
    if m and m.group(1) in card_ids:
        return m.group(2)
    if str(props.get('alsa.id', props.get('api.alsa.card.id', ''))) in card_ids or \\
            str(props.get('alsa.card', props.get('api.alsa.card', ''))) in card_ids:
        dev = props.get('alsa.device', props.get('api.alsa.pcm.device'))
        return None if dev is None else str(dev)
    return None


def graph_checks(dump, card_index=None):
    \"\"\"Speaker-path invariants of a pw-dump graph. Returns (checks, topology by node names).\"\"\"
""",
     """# The speaker-route review is live/audiograph.py (from graph-review/). The names stay here for callers.
SINK, SENSE = audiograph.SINK, audiograph.SENSE
PROTECT_IN, PROTECT_OUT, HOLD = audiograph.PROTECT_IN, audiograph.PROTECT_OUT, audiograph.HOLD


def graph_checks(dump, card_index=None):
    \"\"\"v2 'audio-graph' rows and the evidence summary of a parsed pw-dump graph.

    Only a proven protected route passes every row; hold and powered-down are safe but leave the
    'protect-stage' row inconclusive. The summary carries no client names or object ids.\"\"\"
    result = audiograph.review(dump, card_index=card_index)
    return result['checks'], audiograph.summary(result)


def eval_graph(r, work, info=None):
    try:
        text = bounded.text(work / 'graph.json', bounded.GRAPH)
    except (OSError, ValueError):
        text = None
    result = audiograph.review_text(text, card_index=(info or {}).get('speaker_card_index'),
                                    ran=_ran(r, 'graph'))
    return {'audio-graph': result['checks']}, audiograph.summary(result)


def _old_graph_checks(dump, card_index=None):  # removed below
"""),
    ("""    ok = bool(passed) and all(passed.values())
    out.update(verdict='pass' if ok else 'fail', exit=0 if ok else 1)
""",
     """    ok = bool(passed) and all(passed.values())
    out.update(verdict='pass' if ok else 'fail', exit=0 if ok else 1)
    if name == 'audio-graph' and not ok and measured.get('safe') is not False:
        # Safe but unproven (hold, powered down) or a graph that cannot show either way: not a failure.
        out.update(verdict='inconclusive', exit=2)
"""),
    ("""        res['unavailable'] = 'a run was refused or aborted'
""",
     """        res['unavailable'] = 'a run was refused, aborted or inconclusive'
"""),
    ("""        if out.get('verdict') in ('pass', 'fail', 'aborted'):
""",
     """        if out.get('verdict') in ('pass', 'fail', 'aborted', 'inconclusive'):
"""),
]


def _drop_old_graph(text):
    """Remove the body of the old graph_checks and the old eval_graph (renamed by the edit above)."""
    start = text.index('def _old_graph_checks(dump, card_index=None):  # removed below\n')
    end_marker = """    checks, topo = graph_checks(dump, (info or {}).get('speaker_card_index'))
    return {'audio-graph': [metrics.check('pw-dump', _ran(r, 'graph')), *checks]}, topo
"""
    end = text.index(end_marker, start) + len(end_marker)
    body = text[start:end]
    if body.count('\ndef ') != 1 or '\ndef eval_graph(r, work, info=None):' not in body:
        raise SystemExit('unexpected old graph code: review by hand')
    before = text[:start].rstrip('\n') + '\n'
    return before + text[end:]


TEST_START = "def node(i, name, **props):\n"
TEST_END = """    def test_sink_without_protect_stage_fails(self):
        g = [x for x in safe_graph() if x['id'] not in (3, 4) and (x.get('info') or {}).get('output-node-id') != 4]
        self.assertFalse(self.verdict(g)[0])
"""
TEST_NEW = '''def node(i, name, state='suspended', **props):
    return {'id': i, 'type': 'PipeWire:Interface:Node',
            'info': {'state': state, 'props': {'node.name': name, 'client.id': 31, **props}}}


def link(a, b, state='active'):
    return {'id': 1000 + a * 10 + b, 'type': 'PipeWire:Interface:Link',
            'info': {'output-node-id': a, 'input-node-id': b, 'state': state}}


def safe_graph(state='protected'):
    """A whole synthetic pw-dump: core, a client, the sgv2 nodes, a jack sink, an app stream."""
    pair = {'node.link-group': 'filter-chain-1-1'}
    g = [{'id': 0, 'type': 'PipeWire:Interface:Core', 'info': {}},
         {'id': 31, 'type': 'PipeWire:Interface:Client', 'info': {'props': {}}},
         node(1, live.SINK, 'running' if state == 'protected' else 'suspended',
              **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=1'}),
         node(2, live.SENSE, 'running', **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=2'}),
         node(3, live.PROTECT_IN, **pair), node(4, live.PROTECT_OUT, **pair), node(5, live.HOLD),
         node(6, 'alsa_output.platform-audio.HiFi__Headphones__sink', **{'api.alsa.path': 'hw:AppleJ716HPAI,0'}),
         node(7, 'app'), link(2, 3), link(7, 3)]
    if state != 'powered-down':
        g.append(link(4, 1 if state == 'protected' else 5))
    return g


class AudioGraph(unittest.TestCase):
    def verdict(self, g, card=None):
        checks, summary = live.graph_checks(g, card)
        self.assertTrue(admission.complete('audio-graph', checks))     # always the v2 row contract
        return metrics.verdict(checks), summary, {c['name']: c['ok'] for c in checks}

    def test_safe_graphs(self):
        ok, summary, _ = self.verdict(safe_graph())
        self.assertTrue(ok)
        self.assertEqual((summary['verdict'], summary['protected_route']), ('protected', True))
        for state in ('hold', 'powered-down'):          # safe, but not proof of a protected route
            ok, summary, c = self.verdict(safe_graph(state))
            self.assertFalse(ok)
            self.assertEqual((summary['verdict'], summary['safe'], c['protect-stage']), (state, True, False))
        self.assertNotIn('app', json.dumps(self.verdict(safe_graph())[1]))  # only sgv2 topology is kept

    def test_empty_or_truncated_graph_is_not_a_pass(self):
        for g in ([], safe_graph()[1:], [x for x in safe_graph() if x['id'] != 4]):
            ok, summary, c = self.verdict(g)
            self.assertFalse(ok)
            self.assertEqual(summary['verdict'], 'inconclusive')
            self.assertFalse(c['pw-dump'])

    def test_bypass_link_fails(self):
        ok, summary, c = self.verdict(safe_graph() + [link(7, 1)])
        self.assertFalse(ok)
        self.assertFalse(c['speaker-inputs'])
        self.assertEqual(summary['verdict'], 'unsafe')

    def test_second_node_on_speaker_pcm_fails(self):
        for props in ({'api.alsa.path': 'hw:AppleJ716,1'}, {'api.alsa.path': 'plughw:CARD=AppleJ716,DEV=1'},
                      {'alsa.id': 'AppleJ716', 'alsa.device': 1}, {'api.alsa.path': 'hw:1,1'},
                      {'api.alsa.path': 'sysdefault:CARD=AppleJ716'}, {'api.alsa.path': 'dmix:CARD=AppleJ716,DEV=1'},
                      {'api.alsa.path': '_ucm0001.hw:AppleJ716,1'}, {'alsa.card': 1, 'alsa.device': 1}):
            ok, _, c = self.verdict(safe_graph() + [node(9, 'alsa_output.raw', **props)], card='1')
            self.assertFalse(ok, props)
            self.assertFalse(c['speaker-pcm-owner'], props)

    def test_sense_consumer_and_protect_outputs(self):
        self.assertFalse(self.verdict(safe_graph() + [link(2, 7)])[0])
        self.assertFalse(self.verdict(safe_graph() + [link(4, 7)])[0])

    def test_sink_without_protect_stage_fails(self):
        g = [x for x in safe_graph() if x['id'] not in (3, 4) and (x.get('info') or {}).get('output-node-id') != 4]
        self.assertFalse(self.verdict(g)[0])
        released = [x for x in safe_graph('powered-down') if x['id'] not in (3, 4, 1023, 1073)]   # released
        self.assertEqual(self.verdict(released)[1]['verdict'], 'powered-down')
'''


def edit(text, edits):
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f'anchor not found exactly once: {old[:60]!r}')
        text = text.replace(old, new)
    return text


def patched():
    run = (BEFORE / 'run.txt').read_text()
    new_run = _drop_old_graph(edit(run, RUN_EDITS))
    test = (BEFORE / 'test_offline.txt').read_text()
    start, end = test.index(TEST_START), test.index(TEST_END) + len(TEST_END)
    if test.count(TEST_START) != 1 or test.count(TEST_END) != 1:
        raise SystemExit('test anchors moved: review by hand')
    new_test = test[:start] + TEST_NEW + test[end:]
    module = (HERE / 'audiograph.py').read_text()
    return {'live/run.py': (run, new_run), 'tests/test_offline.py': (test, new_test),
            'live/audiograph.py': (None, module)}


def diff_text():
    out = []
    for path, (old, new) in patched().items():
        a = old.splitlines(keepends=True) if old is not None else []
        b = new.splitlines(keepends=True)
        out += difflib.unified_diff(a, b, '/dev/null' if old is None else f'a/{path}', f'b/{path}', n=3)
    return ''.join(out)


if __name__ == '__main__':
    text = diff_text()
    (HERE / 'caller.diff').write_text(text)
    sys.stdout.write(f'caller.diff: {len(text.splitlines())} lines\n')
