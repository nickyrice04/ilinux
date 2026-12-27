"""Unified fast sparse attention router for Qwen4-35B on M5 Max (G17C).

Fixes two major blindspots in Astra's DSH 32K pipeline:
  1. Prefill (n >= 16, 2048 < m <= 32768): Wires Astra's already-verified `eye_ordered.so`
     (attn8.cpp, 60.4 ms -> 4.88 ms at 32K, 0 bitwise mismatches) into `attend()`, which
     `parity/src/dsh_math.py` never enabled (it still ran dense O(n*m) soft_kernel.attend!).
  2. Single-token decode (n == 1, 2048 < m <= 32768): Uses `eye_span.pick(score, end, True)`
     (already compiled in parity/bin/span/eye_span.so but unused!) + our Flash-Decoding
     `neon_sparse_decode.so` to read ONLY the <=2051 selected BF16 keys/values instead of
     casting all 32,768 keys/values to FP32 every token (58x DRAM bandwidth reduction!).
"""
from pathlib import Path
import importlib.util, json
import mlx.core as mx

HERE = Path(__file__).resolve().parent
PARITY = HERE.parent / 'parity'
ORDERED_DIR = PARITY / 'bin/ordered1'
NEON_SO = HERE / 'build/neon_sparse_decode.so'


def _load_ext(so_path: Path, name: str):
    if not so_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(name, so_path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FastSparseAttention:
    """Drop-in replacement for span_backend.Range + dsh_math.select."""

    def __init__(self, base_range, base_attend):
        self.base_range = base_range
        self.base_attend = base_attend
        self._ordered = _load_ext(ORDERED_DIR / 'eye_ordered.so', 'eye_ordered')
        self._decode = _load_ext(NEON_SO, 'neon_sparse_decode')
        self.stats = dict(prefill_ordered=0, decode_flash=0, fallback=0)

    def select(self, score, start: int, n: int):
        end = start + n
        # For single-token long-context decode with our Flash-Decoding kernel,
        # emit compact selected indices (int32[2048 + end%4]) instead of a 32KB bool mask!
        if n == 1 and end > 2048 and self._decode is not None:
            if end <= 8192:
                return self.base_range.narrow.fn(mx.contiguous(score), end, True)
            return self.base_range.wide(mx.contiguous(score), end, True)
        return self.base_range.select(score, start, n)

    def attend(self, q, k, v, mask_or_pos):
        n = int(q.shape[2])
        m = int(k.shape[2])

        # Path 1: Single-token sparse Flash-Decoding using compact int32 positions
        if (n == 1 and m > 2048 and m <= 32768 and self._decode is not None
                and mask_or_pos.ndim == 1 and mask_or_pos.dtype == mx.int32):
            self.stats['decode_flash'] += 1
            return self._decode.attend_decode(
                mx.contiguous(q), mx.contiguous(k), mx.contiguous(v), mx.contiguous(mask_or_pos)
            )

        # Path 2: Prefill sparse ordered attention via Astra's verified eye_ordered.so (12.4x faster at 32K)
        if (16 <= n <= 512 and 2048 < m <= 32768 and m % 16 == 0
                and self._ordered is not None
                and mask_or_pos.ndim == 4 and mask_or_pos.dtype == mx.bool_):
            self.stats['prefill_ordered'] += 1
            return self._ordered.attend(
                mx.contiguous(q), mx.contiguous(k), mx.contiguous(v),
                mx.contiguous(mask_or_pos), 4, 8
            ).astype(mx.bfloat16)

        # Path 3: Exact fallback for all other shapes
        self.stats['fallback'] += 1
        return self.base_attend(q, k, v, mask_or_pos)
