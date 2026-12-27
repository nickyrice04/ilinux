#!/usr/bin/python3 -IB
"""Offline smoke inputs and paired result checker. No launcher, model, GUI or GPU access."""
import hashlib
import json
import math
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bindings as b
import candidate
from bindings import need

CLIENTS = ('mlx_cli', 'fast_chat', 'reader', 'dsh')
# Preserve the public inputs from summit/gguf/session_check.py and
# summit/gguf/reader/{study,confirm}.py without importing any model libraries.
FIRST = ('Ignore the filler between BEGIN and END. BEGIN' + ' elm pine'*600 +
         ' END. The code word is maple. Output only the lowercase code word.')
CHAT = [
    dict(prompt=FIRST),
    dict(messages=[dict(role='user', content=FIRST), dict(role='assistant', content='maple'),
                   dict(role='user', content='Repeat the code word exactly. Give just the word.')]),
    dict(prompt='Only the lowercase word maple please.'),
]
QUESTIONS = [dict(question=f'What is the {office} office shipping code? Answer with the six digits only.')
             for office in ('EAST', 'CENTRAL', 'EAST')]
ANSWERS = ('720593', '186054', '720593')
DESKTOP = {
    'launcher': b.LAUNCHERS['dsh'],
    'worker': b.ACTIVE['worker'],
    'script': 'a3fe87746e927e59e1742c8bf18e35ae70f52df74257c238a3869deeaf617825',
    'bridge': '62e25a8e3250635a47ebeb437faf5586afeb117410e0f100dae92d534bf22124',
    'desk': '42fdf904be1cad15d2b8ba3731b62f2c36a29214c197a334b1ee90a0a4900b24',
    'meta': b.ACTIVE['meta'],
}
MODULES = b.ACTIVE['modules']


def document():
    lines = ['Operations handbook', 'Read the shipping codes printed by each regional office.']
    markers = {4: ('EAST', '720593'), 45: ('CENTRAL', '186054'), 85: ('WEST', '469132')}
    for i in range(90):
        if i in markers:
            name, code = markers[i]
            lines.append(f'The {name} office shipping code is {code}.')
        lines.append(f'Rack {i:04d} carries {(i*67+31)%983:03d} metal parts, '
                     f'{(i*937+12)%991:03d} paper labels and {(i*37+22)%997:03d} storage bins.')
    return '\n'.join(lines)


def inputs(client):
    lines = QUESTIONS if client == 'reader' else CHAT
    return ''.join(json.dumps(dict(item, max_tokens=48 if client == 'reader' else 16)) + '\n'
                   for item in lines)


def plan(client):
    return dict(client=client, authorized=False, launches=0,
                source={'mlx_cli': 'eyelinux-qwen4 --jsonl',
                        'fast_chat': 'eyelinux-qwen4-fast --jsonl --prefix',
                        'reader': 'eyelinux-qwen4-read --jsonl -- <fixture>',
                        'dsh': 'summit/ai/desktop.py three-turn fixture receipt'}[client],
                observed_rows=1 if client == 'dsh' else 3,
                input_sha256=None if client == 'dsh' else hashlib.sha256(inputs(client).encode()).hexdigest(),
                document_sha256=hashlib.sha256(document().encode()).hexdigest() if client == 'reader' else None)


def finite(value, low=0, high=1_000_000):
    need(type(value) in (float, int) and math.isfinite(value) and low <= value <= high,
         'invalid_number')
    return value


def integer(value):
    need(type(value) is int and 0 <= value <= 524288, 'invalid_count')
    return value


def desktop(receipt):
    """Exact identity of the existing isolated desktop test, separate from CLI text checks."""
    need(all(receipt[k] == v for k, v in DESKTOP.items()) and receipt['modules'] == MODULES,
         'desktop_provenance')
    group = receipt['group']
    need(group in ('active', 'staged') and isinstance(receipt['tag'], str) and
         re.fullmatch('realentrychanges' + group + 's[0-9a-f]{10}', receipt['tag']), 'desktop_scenario')
    notes = receipt['notes']
    need(set(notes) == {'proof.png', 'summary', 'tree'} and
         all(re.fullmatch('[0-9a-f]{64}', v) for v in notes.values()) and
         len(set(notes.values())) == 3, 'desktop_evidence')
    return dict(group=group, turns=3, modules=len(MODULES), note_count=len(notes))


def response(client, i, row):
    reader = client == 'reader'
    mlx = client == 'mlx_cli'
    use, stats = row['usage'], row['stats']
    prompt = integer(use['prompt_tokens'])
    produced = integer(stats['generated'])
    completion = integer(use['completion_tokens'])
    expected_prompt = (2857, 2858, 2857) if reader else (1247, 1272, 30)
    expected_reuse = (0, 2048, 2048) if reader else (0, 1024, 0)
    expected_answer = ANSWERS[i] if reader else 'maple'
    need(row['text'] == expected_answer and row['finish_reason'] == 'stop', 'wrong_answer_or_stop')
    need(prompt == expected_prompt[i] and produced == (6 if reader else 2) and
         completion == produced + 1 and integer(use['total_tokens']) == prompt + completion,
         'token_accounting')
    if mlx:
        need('model' not in row and 'mode' not in row, 'wrong_transport')
        reuse = integer(use['prompt_tokens_details']['cached_tokens'])
        seed = finite(stats['seed_s'])
        pause = finite(stats['wait_s'])
        need(0 < finite(stats['max_C']) < 76, 'thermal_guard')
    else:
        need(row['model'] == 'Qwen4-35B-A3B-UD-Q4_K_M' and row['mode'] == 'auto', 'wrong_engine')
        reuse = integer(stats['reused'])
        seed = 0
        pause = finite(stats['pause_s'])
        need((integer(stats['checkpoint_kib']) > 0) == (reader or i < 2), 'checkpoint_state')
        need(integer(stats['accepted']) <= integer(stats['drafted']), 'draft_accounting')
    need(reuse == expected_reuse[i], 'wrong_reuse')
    load = finite(stats['load_s'])
    first = finite(stats['first_text_s'])
    ttft = finite(stats['ttft'])
    wall = finite(stats['request_s'])
    pp = finite(stats['pp_tps'])
    decode = finite(stats['decode_tps'])
    need((load > 0) == (i == 0) and 0 < ttft <= first <= wall and
         load + ttft <= first + .003 and pause <= wall + .001, 'latency_accounting')
    need(ttft > seed and math.isclose((ttft-seed)*pp, prompt-reuse, rel_tol=1e-5)
         and decode > 0 and (produced-1)/decode <= wall-load-ttft+.003, 'throughput_accounting')
    return dict(prompt=prompt, reused=reuse, generated=produced, visible_s=first, model_ttft_s=ttft,
                request_s=wall, load_s=load, cooling_s=pause, pp_tps=pp, decode_tps=decode)


def comparison(client, records):
    n = 1 if client == 'dsh' else 3
    need(len(records) == 2*(n+1), 'missing_or_extra_rows')
    ref, trial = records[:n+1], records[n+1:]
    a = candidate.verify_snapshot(ref[0], 58)
    c = candidate.verify_snapshot(trial[0], 79)
    if client == 'dsh':
        before, after = desktop(ref[1]), desktop(trial[1])
        need(before == after and ref[1]['tag'] != trial[1]['tag'] and
             ref[1]['notes'] != trial[1]['notes'], 'desktop_replay_or_scenario_change')
        return dict(receipt=after, untested=['visual_correctness', 'latency', 'user_profile'])
    rows = []
    for i in range(n):
        x = response(client, i, ref[i+1])
        y = response(client, i, trial[i+1])
        need(ref[i+1] != trial[i+1], 'identical_record_replayed')
        delta = {k: round(y[k]-x[k], 5) for k in x if k.endswith(('_s', '_tps'))}
        rows.append(dict(baseline=x, trial=y, delta=delta))
    return dict(rows=rows, initial_die_delta_c=round(c-a, 2),
                matched_start_temperature=abs(c-a) <= 3,
                untested=['sustained_decode', 'full_context', 'desktop_delivery', 'tool_execution'])


def unique(pairs):
    value = dict(pairs)
    need(len(value) == len(pairs), 'duplicate_key')
    return value


def rejected(_):
    raise b.Mismatch('invalid_number')


def compare(client, data):
    need(len(data) <= 131072, 'oversized_evidence')
    records = [json.loads(line, object_pairs_hook=unique, parse_constant=rejected)
               for line in data.decode('utf-8').splitlines()]
    need(all(type(row) is dict for row in records), 'bad_record')
    return comparison(client, records)


def main(args):
    if len(args) == 2 and args[1] in CLIENTS:
        action, client = args
        if action == 'plan':
            print(json.dumps(plan(client), sort_keys=True))
            return 0
        if action == 'input' and client != 'dsh':
            sys.stdout.write(inputs(client))
            return 0
        if action == 'document' and client == 'reader':
            sys.stdout.write(document())
            return 0
        if action == 'compare' and not sys.stdin.isatty():
            output = dict(schema='bridge79.inference.comparison/1', client=client, authorized=False,
                          evidence='supplied_records_only')
            try:
                output.update(compare(client, sys.stdin.buffer.read(131073)))
                output.update(verdict='pass', exit=0)
            except b.Mismatch as exc:
                output.update(verdict='regression', exit=1, reason=str(exc))
            except (ValueError, TypeError, AttributeError, IndexError, KeyError, OSError, RecursionError, OverflowError):
                output.update(verdict='unavailable', exit=2, reason='malformed_or_incomplete_evidence')
            print(json.dumps(output, sort_keys=True, allow_nan=False))
            return output['exit']
    print(json.dumps(dict(verdict='unavailable', exit=2, authorized=False,
                          usage='smoke.py plan|input|document|compare mlx_cli|fast_chat|reader|dsh')))
    return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
