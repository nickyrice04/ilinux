# Large arrays on the M5 Max

[ArrayPool](eyelinux_arrays.py) is an optional NumPy helper for repeated copies, scaling and additions of large FP64 arrays. It runs entirely in the caller’s local process on Linux. It uses the existing NumPy implementation and sleeping worker threads. It does not change the Python environment, library defaults or CPU settings for other applications.

## Run a checked example

From the Linux project, the private Python interpreter already has NumPy. The example allocates 192 MiB for three arrays plus space for verification.

```bash
cd ~/Projects/eyelinux
OPENBLAS_NUM_THREADS=1 ~/eyelinux/build/night/qvk/bin/python -I -B - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "adaptive/arrays"))
import numpy as np
from eyelinux_arrays import ArrayPool

a = np.arange(8 * 1024**2, dtype=np.float64)
b = np.empty_like(a)
c = np.empty_like(a)
with ArrayPool(6, spread=True) as pool:
    pool.copyto(b, a)
    pool.scale(c, b, 0.75)
    pool.add(b, a, c)
np.testing.assert_array_equal(b, 1.75 * a)
PY
```

Reuse the same pool across many calls. A pool with three workers uses CPUs 2, 8 and 15. Six workers add CPUs 4, 9 and 16. The suggested assignments apply to this 18-core J716c. They require those CPU numbers to be available to the caller. The constructor refuses incompatible layouts and leaves the caller’s CPU mask in place. With `spread=False` each worker inherits the caller’s available CPUs. Exit the context to join the workers and release the resources. Create a fresh pool after a fork.

## Scope and correctness

- Use regular native-endian `numpy.ndarray` buffers of dtype `float64`, aligned, C-contiguous and identical in shape. For scaling, pass a Python float. The destination must be writable and may not overlap any input. The two addition inputs may be the same array.
- Calls are synchronous. Avoid reading the destination or changing the arrays while work is running. A calculation that raises an exception may leave part of the destination updated. Recompute it before reuse. Concurrent callers of one pool are serialized.
- Small operations use one ordinary NumPy call. The two parallel choices are intended for repeated work where the arrays exceed CPU cache capacity. They use more CPU threads and may contend with other compute jobs.
- Each worker runs the original NumPy operation on a disjoint slice. No reduction or change in the order of operations is needed. Caller error settings with callbacks, printing or logging use a single call. Warnings in parallel mode can be emitted by more than one worker.
- [Automated checks](tests.py) cover 456 bit-for-bit comparisons, output boundaries, numerical exceptions, cleanup, simultaneous calls, restricted CPU availability and unsupported buffers. The [workload runner](case.py) changes an input every iteration. It checks all three arrays during warm-up and again at the end of each timing run.

Use the normal NumPy functions instead of opening a pool to opt out. Nothing starts at login. The [CPU and energy report](../RESULTS.md) separates the performance of this helper from default Linux behavior.
