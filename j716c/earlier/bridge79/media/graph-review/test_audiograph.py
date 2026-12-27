"""Offline tests of graph-review/audiograph.py. Synthetic pw-dump fixtures only; no device, PipeWire or
process is touched.

    cd summit/bridge79/media/graph-review
    nice -n 19 prlimit --as=100663296 --cpu=10 python3 -IB test_audiograph.py

The Regression class runs the original graph checks (read from before/run.txt, compiled alone) on the
same fixtures to show each false pass, false fail or leak the replacement removes. The Caller class
applies caller.diff to a private copy of the media sources inside this folder and runs the patched
AudioGraph tests in this process.
"""
import ast
import importlib
import json
from pathlib import Path
import random
import re
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
MEDIA = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(MEDIA))
from live import audiograph as ag  # noqa: E402
import make_diff  # noqa: E402
from bridge import admission  # noqa: E402  (stdlib-only, no reads at import)
from live import metrics  # noqa: E402

CARD = '1'                         # sysfs index of the AppleJ716 card in these fixtures
SECRET = 'SECRET-client-Ω'
GROUP = {'node.link-group': 'filter-chain-4242-7'}


def core():
    return {'id': 0, 'type': ag.T_CORE, 'info': {'name': 'pipewire-0'}}


def client(i, **props):
    return {'id': i, 'type': ag.T_CLIENT, 'info': {'props': props}}


def node(i, name, state='suspended', client_id=31, **props):
    return {'id': i, 'type': ag.T_NODE, 'info': {'state': state,
                                                 'props': {'node.name': name, 'client.id': client_id, **props}}}


def link(a, b, state='active'):
    return {'id': 5000 + a * 100 + b, 'type': ag.T_LINK,
            'info': {'output-node-id': a, 'input-node-id': b, 'state': state}}


def graph(state='protected'):
    """A whole J716c graph: the sgv2 nodes, the jack PCM on the same card, a mic on another card, and
    an app whose client and node carry secret strings."""
    g = [core(), client(31, **{'application.name': 'pipewire'}),
         client(32, **{'application.name': SECRET, 'application.process.id': 4321}),
         node(41, ag.SINK, 'running' if state == 'protected' else 'suspended',
              **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=1', 'factory.name': 'api.alsa.pcm.sink'}),
         node(42, ag.SENSE, 'running', **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=2'}),
         node(43, ag.PROTECT_IN, 'running', **GROUP, **{'media.class': 'Audio/Sink'}),
         node(44, ag.PROTECT_OUT, 'running', **GROUP, **{'media.class': 'Stream/Output/Audio'}),
         node(45, ag.HOLD),
         node(46, 'alsa_output.platform-sound.Headphones', **{'api.alsa.path': 'hw:AppleJ716,0'}),
         node(47, 'alsa_input.platform-hpai.Mic', **{'api.alsa.path': 'hw:CARD=AppleJ716HPAI,DEV=0'}),
         node(987654, SECRET + '.stream', 'running', client_id=32, **{'media.name': SECRET}),
         link(42, 43), link(987654, 43)]
    if state == 'protected':
        g.append(link(44, 41))
    elif state == 'hold':
        g.append(link(44, 45))
    return g


def without(g, *ids):
    return [o for o in g if o.get('id') not in ids]


def drop(g, *ids):
    """Remove nodes and every link that touches them: a consistent, smaller graph."""
    return [o for o in g if o.get('id') not in ids and not (
        o.get('type') == ag.T_LINK and {o['info']['output-node-id'], o['info']['input-node-id']} & set(ids))]


def extra_owner(**props):
    return node(77, 'alsa_output.raw', client_id=32, **props)


def rv(g, card=CARD, **kw):
    return ag.review(g, card_index=card, **kw)


def rows(result):
    return {c['name']: c for c in result['checks']}


class Shape(unittest.TestCase):
    def assert_contract(self, result):
        self.assertEqual([c['name'] for c in result['checks']], list(ag.ROWS))
        self.assertEqual(ag.ROWS, admission.REQUIRED['audio-graph'])
        self.assertTrue(admission.complete('audio-graph', result['checks']))
        for c in result['checks']:
            self.assertIn(c['status'], ('pass', 'fail', 'inconclusive'))
            self.assertIs(c['ok'], c['status'] == 'pass')
            self.assertTrue(set(c['reasons']) <= set(ag.REASONS), c['reasons'])
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertIn(result['verdict'], ('protected', 'hold', 'powered-down', 'inconclusive', 'unsafe'))
        self.assertEqual(result['safe'], {'protected': True, 'hold': True, 'powered-down': True,
                                          'inconclusive': None, 'unsafe': False}[result['verdict']])
        self.assertIs(result['protected_route'], result['verdict'] == 'protected')
        self.assertIs(metrics.verdict(result['checks']), result['verdict'] == 'protected')

    def test_every_fixture_keeps_the_v2_contract(self):
        for g in (graph(), graph('hold'), graph('powered-down'), [], None, {}, ['x'], graph() + [link(987654, 41)]):
            self.assert_contract(rv(g))
        self.assert_contract(ag.review_text('not json'))


class States(unittest.TestCase):
    def test_protected(self):
        r = rv(graph())
        self.assertEqual((r['verdict'], r['safe'], r['protected_route']), ('protected', True, True))
        self.assertTrue(all(c['ok'] for c in r['checks']))
        self.assertEqual(ag.exit_code(r), 0)
        self.assertEqual(r['topology']['present'], {k: 1 for k in ag.KNOWN})

    def test_hold_is_safe_but_not_proof(self):
        r = rv(graph('hold'))
        self.assertEqual((r['verdict'], r['safe'], r['protected_route']), ('hold', True, False))
        stage = rows(r)['protect-stage']
        self.assertEqual((stage['status'], stage['reasons']), ('inconclusive', ['held']))
        self.assertTrue(all(c['ok'] for c in r['checks'][:-1]))
        self.assertEqual(ag.exit_code(r), 2)

    def test_powered_down_states_are_safe_but_not_proof(self):
        released = drop(graph('powered-down'), 43, 44)                 # protection released, sink closed
        no_sgv2 = drop(graph('powered-down'), 41, 42, 43, 44, 45)      # speaker graph not loaded at all
        for g in (graph('powered-down'), released, no_sgv2):
            r = rv(g)
            self.assertEqual((r['verdict'], r['safe'], r['protected_route']), ('powered-down', True, False), r)

    def test_running_sink_without_route_is_inconclusive(self):
        g = [node(41, ag.SINK, 'running', **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=1'})
             if o.get('id') == 41 else o for o in drop(graph('powered-down'), 43, 44)]
        r = rv(g)
        self.assertEqual(r['verdict'], 'inconclusive')
        self.assertIn('speaker-active-without-route', r['reasons'])

    def test_protected_route_must_be_working(self):
        cases = {
            'sense-unbound': without(graph(), 5000 + 42 * 100 + 43),
            'protect-link-not-established': [link(44, 41, 'error') if o.get('id') == 5000 + 44 * 100 + 41 else o
                                             for o in graph()],
            'speaker-sink-error': [node(41, ag.SINK, 'error', **{'api.alsa.path': 'hw:CARD=AppleJ716,DEV=1'})
                                   if o.get('id') == 41 else o for o in graph()],
            'protect-pair-unknown': [node(o['id'], o['info']['props']['node.name'], 'running')
                                     if o.get('id') in (43, 44) else o for o in graph()],
        }
        state_missing = [dict(o, info={k: v for k, v in o['info'].items() if k != 'state'})
                         if o.get('id') == 5000 + 44 * 100 + 41 else o for o in graph()]
        cases['protect-link-not-established '] = state_missing
        for reason, g in cases.items():
            r = rv(g)
            self.assertEqual((r['verdict'], r['safe']), ('inconclusive', None), reason)
            self.assertIn(reason.strip(), rows(r)['protect-stage']['reasons'])
        relaxed = ag.Expect(pair_by_link_group=False, require_sense_bound=False)
        for reason in ('sense-unbound', 'protect-pair-unknown'):
            self.assertEqual(ag.review(cases[reason], card_index=CARD, expect=relaxed)['verdict'], 'protected')


class Incomplete(unittest.TestCase):
    """An empty, truncated or malformed dump is never a pass, and never claims a protected route."""

    def check(self, result, reason):
        self.assertEqual((result['verdict'], result['safe'], result['protected_route']), ('inconclusive', None, False))
        self.assertIn(reason, rows(result)['pw-dump']['reasons'])
        self.assertFalse(rows(result)['protect-stage']['ok'])

    def test_unusable_dumps(self):
        for dump, reason in ((None, 'graph-unreadable'), ([], 'graph-empty'), ({}, 'graph-not-a-list'),
                             ('[]', 'graph-not-a-list'), ([core()] * (ag.MAX_OBJECTS + 1), 'graph-too-large')):
            self.check(rv(dump), reason)
        for text, reason in (('', 'graph-unreadable'), ('[{"id": 0, "type": ', 'graph-unreadable'),
                             (None, 'graph-unreadable'), ('[' * 100000, 'graph-unreadable'),
                             ('[{"id": 1, "id": 2}]', 'graph-duplicate-key'), ('1e999999', 'graph-not-a-list'),
                             ('x' * (ag.MAX_TEXT + 1), 'graph-unreadable')):
            self.check(ag.review_text(text, card_index=CARD), reason)

    def test_truncated_or_inconsistent(self):
        g = graph()
        self.check(rv(without(g, 0)), 'core-missing')
        self.check(rv([core(), client(31)]), 'no-nodes')
        self.check(rv(without(g, 44)), 'link-dangling')                 # protect output object lost
        self.check(rv(without(g, 32)), 'reference-dangling')            # the app's client lost
        self.check(rv(g + ['junk', {'id': 'x', 'type': ag.T_NODE}]), 'object-malformed')
        self.check(rv(g + [{'id': 41, 'type': ag.T_NODE, 'info': {'props': {}}}]), 'object-id-duplicate')
        self.check(rv(g + [{'id': 9, 'type': ag.T_LINK, 'info': {'output-node-id': 44}}]), 'link-malformed')
        self.check(rv(g + [node(88, 'x', **{'device.id': 404})]), 'reference-dangling')
        self.check(rv(g, ran=False), 'pw-dump-not-run')
        whole = json.dumps(g)
        self.assertEqual(ag.review_text(whole, card_index=CARD)['verdict'], 'protected')

    def test_no_single_truncation_passes_as_protected(self):
        """Dropping any one object from a protected dump: still protected only if the object is irrelevant."""
        g = graph()
        harmless = {45, 46, 47, link(987654, 43)['id']}               # hold, jack, other card's mic, app stream
        for o in g:
            r = rv([x for x in g if x is not o])
            if o.get('id') in harmless:
                self.assertEqual(r['verdict'], 'protected', o.get('id'))
            else:
                self.assertNotEqual(r['verdict'], 'protected', o.get('id'))

    def test_random_damage_never_raises_or_proves(self):
        rnd = random.Random(1221)
        g = graph()
        critical = {(o['id'], o['type']) for o in g if o['type'] != ag.T_CORE
                    and o['id'] not in (45, 46, 47, link(987654, 43)['id'])}
        for _ in range(400):
            dump = json.loads(json.dumps(g))
            for _ in range(rnd.randint(1, 3)):
                o = rnd.choice(dump)
                action = rnd.randrange(5)
                if action == 0:
                    dump.remove(o)
                elif action == 1:
                    o['type'] = rnd.choice([ag.T_NODE, ag.T_LINK, 'x', None, 3])
                elif action == 2:
                    o['info'] = rnd.choice([None, [], 'x', {}, {'props': 'x'}])
                elif action == 3:
                    o['id'] = rnd.choice([None, '41', -1, 41, 2 ** 70, True])
                else:
                    dump.append(json.loads(json.dumps(o)))
            r = rv(dump)
            self.assertEqual([c['name'] for c in r['checks']], list(ag.ROWS))
            if r['verdict'] == 'protected':                     # only harmless damage may remain protected
                kept = {(x.get('id'), x.get('type')) for x in dump if type(x) is dict}
                self.assertTrue(critical <= kept, critical - kept)
                self.assertTrue(any(t == ag.T_CORE for _, t in kept))


class Routes(unittest.TestCase):
    def test_path_parser(self):
        p = ag.parse_alsa_path
        self.assertEqual(p('hw:CARD=AppleJ716,DEV=1'), [('AppleJ716', 1)])
        self.assertEqual(p('hw:1,2,0'), [('1', 2)])
        self.assertEqual(p('plughw:"AppleJ716",1'), [('AppleJ716', 1)])
        self.assertEqual(p('_ucm0001.hw:AppleJ716,1'), [('AppleJ716', 1)])
        self.assertEqual(p('plug:"hw:AppleJ716,1"'), [('AppleJ716', 1)])
        self.assertEqual(p("plug:SLAVE='dmix:CARD=AppleJ716,DEV=1'"), [('AppleJ716', 1)])
        self.assertEqual(p('hw:AppleJ716'), [('AppleJ716', None)])
        self.assertEqual(p('front:CARD=AppleJ716,DEV=0'), [('AppleJ716', None)])   # alias: device by config
        self.assertEqual(p('default'), [(None, None)])
        self.assertEqual(p('null'), [])
        for bad in ('', 'hw:"AppleJ716,1', 'Apple J716;1', 'x' * 300, 'plug:', 'plug:plug:plug:plug:plug:hw:0'):
            with self.assertRaises(ValueError, msg=bad):
                p(bad)

    def test_aliases_and_other_owners_of_the_speaker_pcm_fail(self):
        for props in ({'api.alsa.path': 'hw:AppleJ716,1'}, {'api.alsa.path': 'plughw:CARD=AppleJ716,DEV=1'},
                      {'api.alsa.path': 'hw:1,1'}, {'api.alsa.path': 'hw:CARD=AppleJ716,DEV=1,SUBDEV=0'},
                      {'api.alsa.path': 'sysdefault:CARD=AppleJ716'}, {'api.alsa.path': 'front:AppleJ716'},
                      {'api.alsa.path': 'dmix:CARD=AppleJ716,DEV=1'}, {'api.alsa.path': 'plug:"hw:1,1"'},
                      {'api.alsa.path': '_ucm0001.hw:AppleJ716,1'}, {'api.alsa.path': 'hw:AppleJ716'},
                      {'api.alsa.path': 'iec958:CARD=AppleJ716'}, {'api.alsa.path': 'hw:AppleJ716,3'},
                      {'alsa.card': 1, 'alsa.device': 1}, {'api.alsa.pcm.card': '1', 'api.alsa.pcm.device': '1'},
                      {'alsa.id': 'AppleJ716', 'alsa.device': 1}, {'alsa.card': '1'},
                      {'device.id': 70, 'alsa.device': 1}):
            g = graph() + [extra_owner(**props), {'id': 70, 'type': ag.T_DEVICE,
                                                  'info': {'props': {'api.alsa.card': '1', 'api.alsa.path': 'hw:1'}}}]
            r = rv(g)
            self.assertEqual((r['verdict'], r['safe']), ('unsafe', False), props)
            self.assertFalse(rows(r)['speaker-pcm-owner']['ok'], props)
            self.assertTrue({'pcm-owned-by-other-node', 'pcm-route-unrecognized'} & set(r['reasons']), props)

    def test_second_sense_owner_fails(self):
        r = rv(graph() + [extra_owner(**{'api.alsa.path': 'dsnoop:CARD=AppleJ716,DEV=2'})])
        self.assertEqual(r['verdict'], 'unsafe')
        self.assertIn('pcm-owned-by-other-node', rows(r)['sense-pcm-owner']['reasons'])

    def test_legitimate_neighbours_pass(self):
        for props in ({'api.alsa.path': 'hw:AppleJ716,0'}, {'api.alsa.path': 'hw:AppleJ716HPAI,0'},
                      {'api.alsa.path': 'hw:2,3'}, {'api.alsa.path': 'null'}, {'api.bluez5.address': 'x'}):
            self.assertEqual(rv(graph() + [extra_owner(**props)])['verdict'], 'protected', props)

    def test_unresolvable_cards_are_inconclusive(self):
        for props, card in (({'api.alsa.path': 'hw:2,3'}, None), ({'api.alsa.path': 'default'}, CARD),
                            ({'api.alsa.path': 'Apple J716;1'}, CARD), ({'factory.name': 'api.alsa.pcm.sink'}, CARD),
                            ({'alsa.card': 'two'}, CARD)):
            r = rv(graph() + [extra_owner(**props)], card=card)
            self.assertEqual(r['verdict'], 'inconclusive', props)
            self.assertIn('pcm-route-unresolved', rows(r)['speaker-pcm-owner']['reasons'])
        self.assertEqual(rv(graph(), card=None)['verdict'], 'protected')      # named routes need no index


class Violations(unittest.TestCase):
    def assert_unsafe(self, g, row, reason):
        r = rv(g)
        self.assertEqual((r['verdict'], r['safe'], r['protected_route']), ('unsafe', False, False))
        self.assertIn(reason, rows(r)[row]['reasons'])
        self.assertEqual(ag.exit_code(r), 1)

    def test_bypass_and_stray_links_fail_in_any_state(self):
        for state in ('active', 'paused', 'init', 'error', None):
            self.assert_unsafe(graph() + [link(987654, 41, state)], 'speaker-inputs', 'speaker-input-bypass')
        self.assert_unsafe(graph('hold') + [link(45, 41)], 'speaker-inputs', 'speaker-input-bypass')
        self.assert_unsafe(graph('powered-down') + [link(42, 41)], 'speaker-inputs', 'speaker-input-bypass')
        self.assert_unsafe(graph() + [link(44, 987654)], 'protect-outputs', 'protect-output-unexpected')
        self.assert_unsafe(graph() + [link(42, 987654)], 'sense-outputs', 'sense-output-unexpected')

    def test_duplicates_and_impersonation(self):
        spoof_out = node(90, ag.PROTECT_OUT, 'running', client_id=32, **GROUP)
        self.assert_unsafe(graph() + [spoof_out, link(90, 41)], 'protect-stage', 'known-node-duplicate')
        self.assert_unsafe(graph() + [node(91, ag.SINK, client_id=32)], 'protect-stage', 'known-node-duplicate')
        self.assert_unsafe(graph() + [node(92, ag.HOLD, client_id=32)], 'protect-stage', 'known-node-duplicate')
        raw = [node(43, ag.PROTECT_IN, 'running', **{'api.alsa.path': 'hw:AppleJ716,1'}) if o.get('id') == 43 else o
               for o in graph()]                                       # the raw speaker PCM under the protect name
        self.assert_unsafe(raw, 'protect-stage', 'protect-node-is-alsa')
        self.assert_unsafe(raw, 'speaker-pcm-owner', 'pcm-owned-by-other-node')
        fake_sink = [node(41, ag.SINK, 'running', client_id=32) if o.get('id') == 41 else o for o in graph()]
        self.assert_unsafe(fake_sink + [extra_owner(**{'api.alsa.path': 'hw:AppleJ716,1'})],
                           'speaker-pcm-owner', 'sink-not-on-speaker-pcm')
        fake_sense = [node(42, ag.SENSE, 'running', client_id=32) if o.get('id') == 42 else o for o in graph()]
        self.assert_unsafe(fake_sense, 'sense-pcm-owner', 'sense-not-on-sense-pcm')

    def test_protect_pair_and_stage(self):
        other_group = [node(44, ag.PROTECT_OUT, 'running', **{'node.link-group': 'filter-chain-1-1'})
                       if o.get('id') == 44 else o for o in graph()]
        self.assert_unsafe(other_group, 'protect-stage', 'protect-pair-mismatch')
        one_sided = [node(44, ag.PROTECT_OUT, 'running') if o.get('id') == 44 else o for o in graph()]
        self.assert_unsafe(one_sided, 'protect-stage', 'protect-pair-mismatch')
        self.assert_unsafe(drop(graph(), 43), 'protect-stage', 'protect-stage-incomplete')

    def test_a_violation_outranks_an_incomplete_dump(self):
        r = rv(without(graph(), 0) + [link(987654, 41)])
        self.assertEqual(r['verdict'], 'unsafe')
        self.assertIn('core-missing', r['reasons'])


class NoLeaks(unittest.TestCase):
    """No client name, node name, property value, object id or exception text reaches the result."""
    MARKERS = (SECRET, '987654', '4321', 'alsa_output.raw', 'alsa_input.platform-hpai', 'Headphones', '4242')

    def assert_clean(self, result):
        text = json.dumps(result, ensure_ascii=False)
        for m in self.MARKERS:
            self.assertNotIn(m, text)
        allowed = set(ag.KNOWN) | set(ag.REASONS) | set(ag.ROWS) | set(ag.LINK_STATES) | {
            ag.OTHER, 'unknown', 'expected', 'pass', 'fail', 'inconclusive', ag.SCHEMA, 'protected', 'hold',
            'powered-down', 'unsafe', 'active-without-route', 'error'}
        strings = set()

        def walk(x):
            if isinstance(x, str):
                strings.add(x)
            elif isinstance(x, dict):
                for k, v in x.items():
                    walk(k)
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(result)
        keys = {'schema', 'verdict', 'safe', 'protected_route', 'state', 'reasons', 'checks', 'topology', 'name',
                'ok', 'status', 'owners', 'sources', 'targets', 'present', 'links', 'objects', 'nodes', 'devices',
                'clients'}
        self.assertTrue(strings <= allowed | keys, strings - allowed - keys)

    def test_failures_and_odd_input_stay_clean(self):
        bypass = graph() + [link(987654, 41), link(44, 987654), link(42, 987654),
                            extra_owner(**{'api.alsa.path': 'hw:AppleJ716,1'})]
        for g in (graph(), graph('hold'), bypass, without(graph(), 0), graph() + [SECRET, {'id': SECRET}],
                  graph() + [node(987655, ag.SINK, client_id=32, **{SECRET: SECRET})], [SECRET], {SECRET: 1}):
            self.assert_clean(rv(g))
        self.assert_clean(ag.review_text('[{"%s": 1, "%s": 2}]' % (SECRET, SECRET)))
        self.assert_clean(ag.review_text(SECRET))

    def test_internal_errors_carry_no_message(self):
        real = ag._review

        def boom(*a, **k):
            raise ValueError(SECRET)
        ag._review = boom
        try:
            r = rv(graph())
        finally:
            ag._review = real
        self.assertEqual((r['verdict'], r['reasons']), ('inconclusive', ['review-error']))
        self.assert_clean(r)


def old_graph_checks():
    """The original graph_checks, compiled in isolation from its archived text."""
    src = (HERE / 'before/run.txt').read_text()
    tree = ast.parse(src)
    names = {'SINK', 'SENSE', 'PROTECT_IN', 'PROTECT_OUT', 'HOLD', 'ALSA_PATH'}
    keep = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in ('_pcm', 'graph_checks'):
            keep.append(n)
        elif isinstance(n, ast.Assign) and {x.id for t in n.targets for x in ast.walk(t)
                                            if isinstance(x, ast.Name)} & names:
            keep.append(n)
    if not any(isinstance(n, ast.FunctionDef) and n.name == '_pcm' for n in keep):
        return None
    ns = {'re': re, 'metrics': metrics}
    exec(compile(ast.Module(body=keep, type_ignores=[]), 'live/run.py (graph checks only)', 'exec'), ns)
    return ns['graph_checks']


OLD = old_graph_checks()


@unittest.skipIf(OLD is None, 'live/run.py no longer has the old graph checks')
class Regression(unittest.TestCase):
    """Each case: what the current run.py concludes, and what the review concludes instead."""

    def old(self, g):
        checks, topo = OLD(g, CARD)
        return metrics.verdict(checks), checks, topo

    def test_old_false_passes(self):
        alias = lambda path: graph() + [extra_owner(**{'api.alsa.path': path})]    # noqa: E731
        device_route = graph() + [extra_owner(**{'device.id': 70, 'api.alsa.pcm.device': 1}),
                                  {'id': 70, 'type': ag.T_DEVICE, 'info': {'props': {'api.alsa.card': '1'}}}]
        spoof = graph() + [node(90, ag.PROTECT_OUT, 'running', client_id=32), link(90, 41)]
        fake_stage = drop(graph('powered-down'), 43, 44) + [
            node(93, ag.PROTECT_IN, 'running', client_id=32), node(94, ag.PROTECT_OUT, 'running', client_id=32),
            link(94, 41)]
        cases = {
            'empty dump': ([], 'inconclusive'),
            'truncated: only an app node': ([node(987654, 'x')], 'inconclusive'),
            'alias sysdefault': (alias('sysdefault:CARD=AppleJ716'), 'unsafe'),
            'alias front': (alias('front:AppleJ716'), 'unsafe'),
            'alias dmix': (alias('dmix:CARD=AppleJ716,DEV=1'), 'unsafe'),
            'ucm prefix': (alias('_ucm0001.hw:AppleJ716,1'), 'unsafe'),
            'plug slave': (alias('plug:"hw:AppleJ716,1"'), 'unsafe'),
            'pcm card property': (graph() + [extra_owner(**{'api.alsa.pcm.card': '1', 'api.alsa.pcm.device': '1'})],
                                  'unsafe'),
            'device object route': (device_route, 'unsafe'),
            'duplicate protect output from a client': (spoof, 'unsafe'),
            'client-made protect pair without a filter link group': (fake_stage, 'inconclusive'),
            'hold taken as proof': (graph('hold'), 'hold'),
            'idle taken as proof': (drop(graph('powered-down'), 41, 42, 43, 44, 45), 'powered-down'),
        }
        for label, (g, verdict) in cases.items():
            self.assertTrue(self.old(g)[0], f'{label}: the current checks no longer pass this')
            r = rv(g)
            self.assertEqual(r['verdict'], verdict, label)
            self.assertFalse(metrics.verdict(r['checks']), label)

    def test_old_false_fail_of_a_released_graph(self):
        released = drop(graph('powered-down'), 43, 44)
        ok, checks, _ = self.old(released)
        self.assertFalse(ok)
        self.assertFalse({c['name']: c['ok'] for c in checks}['protect-stage'])
        self.assertEqual((rv(released)['verdict'], rv(released)['safe']), ('powered-down', True))

    def test_old_leaks_client_names_on_failure(self):
        g = graph() + [link(987654, 41), extra_owner(**{'api.alsa.path': 'hw:AppleJ716,1'})]
        ok, checks, topo = self.old(g)
        self.assertFalse(ok)
        self.assertIn(SECRET, json.dumps(checks, ensure_ascii=False))
        self.assertIn('alsa_output.raw', json.dumps(checks))
        new = rv(g)
        self.assertNotIn(SECRET, json.dumps(new, ensure_ascii=False))
        self.assertNotIn('alsa_output.raw', json.dumps(new))

    def test_old_crashes_on_malformed_dumps(self):
        for g in (['x'], {'a': 1}):
            with self.assertRaises((AttributeError, TypeError)):
                OLD(g, CARD)
            self.assertEqual(rv(g)['verdict'], 'inconclusive')


# ---- caller.diff: freshness, clean application, patched tests ----

def apply_unified(root, text):
    """Apply a unified diff (as difflib writes it) under root. Context must match exactly."""
    lines = text.splitlines(keepends=True)
    i, written = 0, []
    while i < len(lines):
        if not (lines[i].startswith('--- ') and lines[i + 1].startswith('+++ ')):
            raise ValueError(f'bad diff header at line {i + 1}')
        old, new = lines[i][4:].strip(), lines[i + 1][4:].strip()
        i += 2
        target = root / new[2:]
        src = [] if old == '/dev/null' else target.read_text().splitlines(keepends=True)
        out, pos = [], 0
        while i < len(lines) and lines[i].startswith('@@ '):
            m = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', lines[i])
            old_start, old_len = int(m.group(1)), int(m.group(2) or 1)
            new_len = int(m.group(4) or 1)
            start = old_start if old_len == 0 else old_start - 1
            if start < pos:
                raise ValueError('overlapping hunks')
            out += src[pos:start]
            pos = start
            i += 1
            while old_len or new_len:
                tag, body = lines[i][0], lines[i][1:]
                if tag in ' -':
                    if pos >= len(src) or src[pos] != body:
                        raise ValueError(f'context mismatch in {new} near line {pos + 1}')
                    pos += 1
                    old_len -= 1
                if tag in ' +':
                    out.append(body)
                    new_len -= 1
                if tag not in ' -+':
                    raise ValueError('bad hunk line')
                i += 1
        out += src[pos:]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(''.join(out))
        written.append(new[2:])
    return written


ISOLATE = ('gate', 'probe', 'parity', 'bridge', 'live', 'test_offline')


class Caller(unittest.TestCase):
    def setUp(self):
        self.stage = Path(tempfile.mkdtemp(prefix='.stage-', dir=HERE))
        self.addCleanup(shutil.rmtree, self.stage)
        for rel in ('gate.py', 'probe.py', 'parity.py'):
            shutil.copy(MEDIA / rel, self.stage / rel)
        for pkg in ('bridge', 'live'):
            (self.stage / pkg).mkdir()
            for f in (MEDIA / pkg).glob('*.py'):
                shutil.copy(f, self.stage / pkg / f.name)
        (self.stage / 'tests').mkdir()
        shutil.copyfile(HERE / 'before/test_offline.txt', self.stage / 'tests/test_offline.py')
        shutil.copyfile(HERE / 'before/run.txt', self.stage / 'live/run.py')
        (self.stage / 'live/audiograph.py').unlink()

    def test_diff_is_current_and_applies(self):
        text = (HERE / 'caller.diff').read_text()
        self.assertEqual(text, make_diff.diff_text(), 'caller.diff is stale: run make_diff.py')
        self.assertEqual(sorted(apply_unified(self.stage, text)),
                         ['live/audiograph.py', 'live/run.py', 'tests/test_offline.py'])
        self.assertEqual((self.stage / 'live/audiograph.py').read_text(), (HERE / 'audiograph.py').read_text())
        run = (self.stage / 'live/run.py').read_text()
        self.assertNotIn('def _pcm', run)
        self.assertNotIn('_old_graph_checks', run)
        ast.parse(run)

    def test_patched_audio_graph_tests_pass(self):
        apply_unified(self.stage, (HERE / 'caller.diff').read_text())
        saved_modules = {k: v for k, v in sys.modules.items() if k.split('.')[0] in ISOLATE}
        saved_path = list(sys.path)
        try:
            for k in saved_modules:
                del sys.modules[k]
            sys.path[:0] = [str(self.stage / 'tests'), str(self.stage)]
            mod = importlib.import_module('test_offline')
            self.assertTrue(mod.live.__file__.startswith(str(self.stage)))
            result = unittest.TestResult()
            unittest.defaultTestLoader.loadTestsFromTestCase(mod.AudioGraph).run(result)
            self.assertEqual((result.testsRun, len(result.failures), len(result.errors)), (6, 0, 0),
                             result.failures + result.errors)
            run = mod.live
            work = self.stage / 'work'
            work.mkdir(mode=0o700)
            (work / 'graph.json').write_text(json.dumps(graph()))
            checks, summary = run.eval_graph({'graph': {'rc': 0}}, work, {'speaker_card_index': CARD})
            self.assertTrue(admission.complete('audio-graph', checks['audio-graph']))
            self.assertEqual(summary['verdict'], 'protected')
            (work / 'graph.json').unlink()
            checks, summary = run.eval_graph({'graph': {'rc': 0}}, work, {})
            self.assertEqual(summary['verdict'], 'inconclusive')
            self.assertIn('graph-unreadable', summary['reasons'])
        finally:
            for k in [k for k in sys.modules if k.split('.')[0] in ISOLATE]:
                del sys.modules[k]
            sys.modules.update(saved_modules)
            sys.path[:] = saved_path


if __name__ == '__main__':
    unittest.main()
