"""Tiny local MLX sanity check, no checkpoint or data access."""
import sys
from importlib.metadata import version
from pathlib import Path
import mlx.core as mx
device=mx.gpu if sys.argv[1]=='gpu' else mx.cpu
mx.set_default_device(device)
print('runtime',version('mlx-omarchy' if sys.argv[1]=='gpu' else 'mlx'),'device',mx.default_device(), flush=True)
assert mx.default_device()==device
x=mx.arange(1024,dtype=mx.float32).reshape(32,32)
y=(x@mx.eye(32)).astype(mx.float32)
mx.eval(y)
assert mx.array_equal(x,y).item()
print('matrix identity passed, fused delta',hasattr(mx.fast,'gated_delta_update'),flush=True)
if sys.argv[1]=='gpu':
    paths=Path('/proc/self/maps').read_text().splitlines()
    print('Vulkan mapped',any('libvulkan' in p for p in paths),'Apple ICD',any('libvulkan_asahi' in p for p in paths),flush=True)
from mlx_lm.models.gated_delta import gated_delta_update
print('mlx-lm',version('mlx-lm'),'operator import passed', flush=True)
