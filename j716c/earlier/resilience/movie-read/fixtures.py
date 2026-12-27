"""Tiny synthetic Shots batches and in-memory copies of the reviewed sources. No media or child processes."""
import gc
import hashlib
import importlib.abc
import importlib.util
from pathlib import Path
import sys
import tracemalloc

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'large-projects'))
import candidate

MEDIA = candidate.ROOT/candidate.PREFIX
FILES = {name: ('shots/' if name in ('encode', 'inputs', 'ledger', 'native', 'timeline') else '')+name+'.py'
         for name in ('encode', 'inputs', 'ledger', 'native', 'timeline', 'frames', 'movie', 'runtime', 'studio')}

# Reviewed sources that the combined proposal does not pin itself.
PINS = {'shots/timeline.py': '599ad96713dc43da19de3973938a2698c8bc737187096f271a0a70f68c076a2e',
        'movie.py': '866e0f5484dad55c88caeb04be53b822b35787e68ec9542c7171044540e145f2',
        'shots/encode.py': '5c12e8047ca7aaa85af060a9e1716addff782e901464a501aa832ae6b6b630cf'}


class Loader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Serve the listed modules from text, with their real file names, so nothing is written."""
    def __init__(self, texts):
        self.texts = texts

    def find_spec(self, name, path=None, target=None):
        if name in FILES:
            return importlib.util.spec_from_file_location(name, MEDIA/FILES[name], loader=self)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name = module.__name__
        exec(compile(self.texts[FILES[name]], str(MEDIA/FILES[name]), 'exec'), module.__dict__)


def modules(texts):
    """Import one consistent set of modules, then forget the names so another set can be loaded."""
    finder = Loader(texts)
    kept = sys.path[:]
    sys.meta_path.insert(0, finder)
    try:
        return {name: importlib.import_module(name) for name in FILES}
    finally:
        sys.meta_path.remove(finder)
        sys.path[:] = kept
        for name in FILES:
            sys.modules.pop(name, None)


def texts(proposed):
    """The six files of the combined proposal, or the current ones, with the other reviewed sources."""
    before, _, after = candidate.prepare()
    chosen = dict(after if proposed else before)
    for rel in FILES.values():
        chosen.setdefault(rel, candidate.read(MEDIA/rel, PINS.get(rel)))
    return chosen


STATS = dict(clipped_high=1234567, clipped_low=1234567, composited_pixels=123456789, feed_ns=1234567890,
             frames=8, output_bytes=66355200, pipe_bytes=1048576, setup_ns=1234567890, wall_ns=12345678901,
             worker_pack_ns=1234567890, worker_read_ns=1234567890, worker_view_ns=1234567890, workers=4)


def batch(mods, base, shots, variants=('edit', 'proxy', 'review'), title='Scene shot take', wav=lambda i: True,
          first=0, mark=lambda i: None):
    """Write tiny stand-in deliveries and return data shaped like shots.prepare() before timeline.write()."""
    from fractions import Fraction
    rate = Fraction(30000, 1001)
    encode, inputs, timeline, ledger = (mods[n] for n in ('encode', 'inputs', 'timeline', 'ledger'))
    start = timeline.timecode_frame('00:00:59;28', rate)
    data = dict(tool='eyelinux-shots', version=1, build={'cli': 'a'*64, 'converter': 'b'*64}, fps=str(rate),
                variants=list(variants), total_frames=8*shots, start_tc='00:00:59;28', conform=False,
                display='Rec.1886', output='BT.709 limited', vse=None, shots=[])
    digest = hashlib.sha256(b'synthetic').hexdigest()
    for mode in variants:
        (base/mode).mkdir()
    for i in range(1, shots+1):
        name = inputs.safe_name(i, title)
        offset = (i-1)*8
        code = timeline.frame_timecode(start+offset, rate, True)
        outputs = {}
        for mode in variants:
            rel = encode.relative_name(name, mode)
            (base/rel).write_bytes(b'synthetic')
            outputs[mode] = dict(file=rel, size=[1920, 1080], profile=None if mode == 'review' else 'standard',
                                 encoder='prores_aw', audio='copy' if wav(i) else 'none',
                                 timecode=None if mode == 'review' else code, bytes=9, sha256=digest)
        row = dict(name=name, title=title+(mark(i) or ''), source='exr', first=first, last=first+7, count=8,
                   format=dict(kind='exr', layer='ViewLayer.Combined', width=1920, height=1080, alpha=True, bits=16,
                               space='linear709', metadata='chromaticities', rate_n=30000, rate_d=1001),
                   view='AgX', look='None', exposure=0., alpha='premultiplied', matte=None, wav=bool(wav(i)),
                   workers=4, encoder_threads=4, offset=offset, raw_format='yuv422p10le', tuned_x264=True,
                   outputs=outputs, fingerprint=f'{i:064x}', processing=dict(STATS), reused=False,
                   conversion_s=1.23456, total_s=2.34567)
        data['shots'].append(row)
    data['elapsed_s'] = 12.34567
    return data


def traced(call):
    """Peak and retained Python bytes of one call, over what was already allocated."""
    gc.collect()
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        result = call()
        gc.collect()
        now, peak = tracemalloc.get_traced_memory()
        return result, peak-base, now-base
    finally:
        tracemalloc.stop()


def proposal(texts, edit=lambda text: text):
    """Apply movie-read.patch with exact context to the combined proposal, in memory."""
    patch = candidate.read(HERE/'movie-read.patch')
    out = dict(texts)
    for rel in ('shots/ledger.py', 'shots/timeline.py'):
        out[rel] = candidate.apply(texts[rel], rel, patch)
    out['shots/timeline.py'] = edit(out['shots/timeline.py'])
    return out
