"""Compare only local synthetic workload receipts."""
import json
from pathlib import Path

def need(ok,why):
    if not ok:raise ValueError(why)

# The model runs with a private cache as HOME. Locate controls from this checkout.
raw=Path(__file__).resolve().parents[4]/'eyelinux/build/match/raw/native2-gpu-r-all-i1p2/check.out'

def accepted(job):
    expected=[json.loads(x) for x in raw.read_bytes().splitlines() if b'output_sha256' in x]
    expected=[x for x in expected if x.get('protocol')=='split-last' and x.get('batch')==job['batch']
              and x['prompt_tokens']==job['prompt_tokens'] and x['cached_tokens']==0 and x['tokens_per_lane']==64]
    need(len(expected)==3 and all(all(x[k]==job[k] for k in ('input_sha256','output_sha256'))for x in expected),
         'input or selection changed after CPU adjustment')

