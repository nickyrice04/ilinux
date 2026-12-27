"""Synthetic CLI evidence plus the existing public desktop, Fast Chat and Reader fixtures."""
import copy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bindings as b
import smoke
from reviewed_mlx import BASELINE
from test_probe import example


def replies(client, initial):
    n = (2857, 2858, 2857) if client == 'reader' else (1247, 1272, 30)
    hits = (0, 2048, 2048) if client == 'reader' else (0, 1024, 0)
    answers = smoke.ANSWERS if client == 'reader' else ['maple']*3
    rows = []
    for i, (prompt, reused, word) in enumerate(zip(n, hits, answers)):
        load = 3. if i == 0 else 0.
        count = 6 if client == 'reader' else 2
        seed = .01 if client == 'mlx_cli' else 0
        stats = dict(load_s=load, first_text_s=load+initial+.03, ttft=initial,
                     pp_tps=(prompt-reused)/(initial-seed), decode_tps=20.,
                     request_s=load+initial+.5, generated=count)
        use = dict(prompt_tokens=prompt, completion_tokens=count+1, total_tokens=prompt+count+1)
        row = dict(usage=use, stats=stats, text=word, finish_reason='stop')
        if client == 'mlx_cli':
            stats.update(seed_s=seed, wait_s=.05, max_C=60.)
            use.update(prompt_tokens_details={'cached_tokens': reused})
        else:
            row.update(model='Qwen4-35B-A3B-UD-Q4_K_M', mode='auto')
            stats.update(pause_s=.05, reused=reused, checkpoint_kib=800 if prompt > 1024 else 0,
                         accepted=2, drafted=7)
        rows.append(row)
    return rows


def data(client):
    return [example(58), *replies(client, .4), example(79), *replies(client, .48)]


def lines(rows):
    return ''.join(json.dumps(r)+'\n' for r in rows).encode()


class Comparison(unittest.TestCase):
    def test_apples_to_apples(self):
        for client in ('mlx_cli', 'fast_chat', 'reader'):
            result = smoke.compare(client, lines(data(client)))
            self.assertTrue(result['matched_start_temperature'])
            self.assertEqual(result['rows'][1]['delta']['visible_s'], .08)
            self.assertEqual(result['rows'][0]['baseline']['load_s'], 3.)
            self.assertEqual(result['rows'][1]['trial']['load_s'], 0.)
            self.assertNotIn('maple', json.dumps(result))

    def test_bad_headers(self):
        for changes in [dict(exit=True), dict(authorized=True), dict(regressions=['err']),
                        dict(kernel=dict(build=79, uptime_s=1000)), dict(stack='changed'),
                        dict(verdict='regression'), dict(workloads={}), dict(holds=['not_ready'])]:
            rows = data('fast_chat')
            rows[4].update(changes)
            self.assertRaises(b.Mismatch, smoke.compare, 'fast_chat', lines(rows))
        rows = data('fast_chat')
        self.assertRaises(b.Mismatch, smoke.compare, 'fast_chat', lines(rows[4:]+rows[:4]))
        rows[5] = rows[1]
        self.assertRaises(b.Mismatch, smoke.compare, 'fast_chat', lines(rows))

    def test_temperature_matching(self):
        rows = data('reader')
        rows[4]['snapshot']['die_c'] = 48.1
        self.assertFalse(smoke.compare('reader', lines(rows))['matched_start_temperature'])
        rows[4]['snapshot']['die_c'] = 80
        self.assertRaises(b.Mismatch, smoke.compare, 'reader', lines(rows))

    def test_response_corruption(self):
        for client in ('mlx_cli', 'fast_chat', 'reader'):
            for group, key, value in [
                    (None, 'finish_reason', 'length'), (None, 'text', 'wrong'),
                    ('usage', 'total_tokens', True), ('usage', 'completion_tokens', 2),
                    ('usage', 'prompt_tokens', -1), ('stats', 'load_s', 1.1),
                    ('stats', 'generated', 99), ('stats', 'pp_tps', 500),
                    ('stats', 'ttft', float('inf')), ('stats', 'decode_tps', float('nan')),
                    ('stats', 'first_text_s', 0), ('stats', 'request_s', 0),
                    ('stats', 'decode_tps', -.1), ('stats', 'decode_tps', .001)]:
                with self.subTest(client=client, group=group, key=key):
                    rows = data(client)
                    row = rows[6]
                    target = row[group] if group else row
                    target[key] = value
                    self.assertRaises(b.Mismatch, smoke.compare, client, lines(rows))

    def test_gguf_guards(self):
        for group, key, value in [('stats', 'reused', 0), ('stats', 'accepted', 12),
                                  ('stats', 'checkpoint_kib', 0), ('stats', 'checkpoint_kib', 524289),
                                  ('stats', 'pause_s', 1000), (None, 'mode', 'plain'),
                                  (None, 'model', 'unexpected')]:
            rows = data('reader')
            row = rows[6]
            (row[group] if group else row)[key] = value
            self.assertRaises(b.Mismatch, smoke.compare, 'reader', lines(rows))

    def test_mlx_guard(self):
        for key, value in [('wait_s', -1), ('seed_s', 0.5), ('max_C', 76)]:
            rows = data('mlx_cli')
            rows[5]['stats'][key] = value
            self.assertRaises(b.Mismatch, smoke.compare, 'mlx_cli', lines(rows))
        rows = data('mlx_cli')
        rows[6]['usage']['prompt_tokens_details']['cached_tokens'] = 0
        self.assertRaises(b.Mismatch, smoke.compare, 'mlx_cli', lines(rows))

    def test_input_rejection(self):
        good = lines(data('fast_chat'))
        for payload in [b'{}\n', good+good, good[good.index(b'\n')+1:], b'a'*131073,
                        b'{"secret":1,"secret":2}\n', b'{"invalid": NaN}\n']:
            self.assertRaises(b.Mismatch, smoke.compare, 'fast_chat', payload)

    def test_fixture_digests(self):
        self.assertEqual(smoke.plan('reader')['document_sha256'],
                         'cf9dbe4b6745ee65eb5bf989c7d6485e182dd154581ccb73b0e75722a655cacd')
        self.assertEqual(smoke.plan('reader')['input_sha256'],
                         'ad50224160d7e4cc1e250454858ead1736d66bd6f67dac01c6a3d412850738ba')
        for client in smoke.CLIENTS:
            self.assertIs(smoke.plan(client)['authorized'], False)
            self.assertEqual(smoke.plan(client)['launches'], 0)


class PublicEvidence(unittest.TestCase):
    """Use only the bundled synthetic lab reports, no new live call or private transcript."""
    def test_desktop(self):
        path = HERE.parents[1]/'logs/gui-q4-jdfuw822-realentrychangesactives80cd328232.json'
        report = json.loads(path.read_bytes())
        if BASELINE != b.ACTIVE:
            self.assertRaises(b.Mismatch, smoke.desktop, report)
            # Synthetic parser case only. Keep the archived receipt untouched.
            report.update(smoke.DESKTOP, modules=smoke.MODULES)
        self.assertEqual(smoke.desktop(report)['modules'], len(smoke.MODULES))
        copied = copy.deepcopy(report)
        records = [example(58), report, example(79), copied]
        self.assertRaises(b.Mismatch, smoke.compare, 'dsh', lines(records))
        # Change both required run-specific fields in memory for the good parser control.
        copied.update(tag='realentrychangesactives1234567890')
        copied['notes']['proof.png'] = '5'*64
        self.assertEqual(smoke.compare('dsh', lines(records))['receipt']['turns'], 3)
        for key in ('worker', 'launcher', 'script', 'bridge', 'meta', 'desk'):
            self.assertRaises(b.Mismatch, smoke.desktop, {**report, key: 'a'*64})
        self.assertRaises(b.Mismatch, smoke.desktop, {**report, 'group': 'activestock'})
        self.assertRaises(b.Mismatch, smoke.desktop, {**report, 'modules': report['modules'][:-1]})

    def test_published_stats(self):
        # Prior reports contain measured stats only. Add known fixture answers and
        # budgets for parser checks. Never submit them as a matched kernel run.
        for client, name, key, field, binary in [
            ('reader', 'reading-l6ftil0_', 'stream', 'binary', 'qwen4-read'),
            ('fast_chat', 'turns-_f8uopy7', 'rows', 'launcher', 'qwen4-fast')]:
            raw = json.loads((HERE.parents[1]/'logs'/(name+'.json')).read_bytes())
            self.assertEqual(raw[field], b.LAUNCHERS[binary])
            self.assertEqual(len(raw[key]), 3)
            for i, row in enumerate(replies(client, .6)):
                row['stats'] = raw[key][i]
                passed = smoke.response(client, i, row)
                self.assertEqual(passed['visible_s'], raw[key][i]['first_text_s'])


if __name__ == '__main__':
    unittest.main()
