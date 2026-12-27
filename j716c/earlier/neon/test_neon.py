#!/usr/bin/env python3
"""Lightweight unit tests for Neon optimization modules (CPU-only, <100 ms, safe during idle)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cpu_policy_v2
import dsh_turbo


def test_rolling_suffix_matches_exact():
    # Build a 4,096-token sequence with an exact repeated 16-token span
    prompt = [(i * 31 + 7) % 1000 for i in range(4096)]
    pattern = prompt[1200:1220]
    gen = list(prompt) + pattern[:12]

    rs = dsh_turbo.RollingSuffix(prompt)
    for tok in pattern[:12]:
        rs.append(tok)
    guess = rs.guess(3)
    assert guess == pattern[12:15], f'Expected {pattern[12:15]}, got {guess}'

    # Non-matching tail returns None
    rs.append(999999)
    assert rs.guess(3) is None


def test_adaptive_thermal_guard():
    temps = [50.0, 65.0, 73.5, 76.0, 79.0]
    idx = [0]
    def fake_sensor():
        val = temps[min(idx[0], len(temps) - 1)]
        idx[0] += 1
        return val

    g = dsh_turbo.AdaptiveThermalGuard(sensor_fn=fake_sensor)
    # Below 74 C: factor MUST be 0.0 (unlike Astra's dsh_schedule.py which slept 1.56x-3.26x at 65-68 C!)
    assert g.factor(55.0) == 0.0
    assert g.factor(68.0) == 0.0
    assert g.factor(74.0) == 0.0
    assert g.factor(77.0) > 0.0
    g.mode = 'reply'
    assert g.factor(76.0) == 0.0
    assert g.factor(79.0) > 0.0


def test_hybrid_decoder_greedy_equivalence():
    """Verify HybridSpecDecoder emits bit-exact target tokens across lookup, MTP, and fallback."""
    target_stream = [10, 20, 30, 40, 50, 60, 70, 80, 90, 10, 20, 30, 40, 50, 60, 70, 80, 90, 999]
    STOP = {999}

    class FakeNet:
        def __init__(self):
            self.pos = 0
            self.last_hidden = 'H0'
        def guard(self): pass
        def reset(self): self.pos = 0
        def forward(self, batch):
            tok = target_stream[self.pos]
            self.pos += 1
            return [tok]

    class FakeCtx:
        def __init__(self):
            self.net = FakeNet()
        def prefill(self, ids, store=True):
            self.net.pos = 0
            return self.net.forward([ids])

    class FakeDraft:
        def suggest(self, toks, hidden):
            # Predict the next token correctly on even positions, miss on odd
            p = ctx.net.pos
            return [target_stream[p] if p % 2 == 0 else 12345]

    def verify_k(inputs):
        base = ctx.net.pos
        scores = []
        for i, _ in enumerate(inputs):
            scores.append(target_stream[min(base + i, len(target_stream) - 1)])
        return scores, [base + i + 1 for i in range(len(inputs))], ['H'] * len(inputs)

    def commit_fn(net, inputs, tree, count):
        net.pos = tree[count - 1]

    ctx = FakeCtx()
    out = []
    ended = dsh_turbo.hybrid_generate(
        ctx, [1, 2, 3, 10, 20, 30, 40, 50, 60, 70, 80, 90], 32, out.append,
        draft=FakeDraft(), verify2=verify_k, verify4=verify_k,
        commit_fn=commit_fn, stop_ids=STOP, choose_fn=lambda s: list(s),
    )
    assert ended is True
    assert out == target_stream[:-1], f'Mismatch: {out} vs {target_stream[:-1]}'
    assert ctx.hybrid_stats['mtp_calls'] > 0
    assert ctx.hybrid_stats['lookup_calls'] > 0


if __name__ == '__main__':
    cpu_policy_v2.self_test()
    test_rolling_suffix_matches_exact()
    test_adaptive_thermal_guard()
    test_hybrid_decoder_greedy_equivalence()
    print('ALL NEON UNIT TESTS PASSED.')
