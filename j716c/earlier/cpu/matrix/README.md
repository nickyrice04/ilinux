# CPU matrix multiplication on J716c

Use this for dense FP32 matrix products with the shapes below. It runs under the selected CPU policy, including the [automatic AC service](../../adaptive/README.md). It requires Arm SME with 16 streaming FP32 lanes, the current kernel's userspace support and native NumPy. It leaves NumPy, BLAS, GPU libraries, models and login configuration unchanged.

## Use from Python

The local interpreter has NumPy. From this folder, run the following example.

```bash
~/eyelinux/build/night/qvk/bin/python -I -B - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,str(Path.home()/'Projects/eyelinux/cpu/matrix'))
import numpy as np
from eyelinux_sgemm import matmul
a = np.ones((32,256,256),dtype=np.float32)
b = np.eye(256,dtype=np.float32)
assert np.array_equal(matmul(a,b),a)
PY
```

Use `matmul(a,b)` for automatic worker selection or set `workers=1` through `18` explicitly. It returns a new array with the product and never takes ownership of the inputs.

- Use aligned, C-contiguous native `float32` NumPy arrays. Pass two dimensions, or an additional leading batch dimension. A two-dimensional matrix can be shared by all members of a batch. Two explicit batch counts must match.
- For A of shape M × K and B of shape K × N, M and N must be multiples of 32 and K a multiple of 16. Dimensions must be positive and at most 8,192, with at most 1,048,576 batch entries and 4 GiB of output.
- Choose the ordinary NumPy path for other shapes, types or processors. Invalid arguments raise an exception. Do not mutate or resize buffers during a call. This private library runs native code and assumes genuine, valid arrays. Use the Python interface for validation.
- Dense finite inputs were tested. Floating-point results can differ from BLAS when the summation order differs. Bitwise equivalence for all inputs, signed zero, exceptional values and subnormals has not been established.

## Repeated products

For many products, create the pool once and close it with the context manager. With the same imports and inputs as above, each call returns its own array.

```python
from eyelinux_sgemm import MatmulPool
with MatmulPool(3, spread=True) as multiply:
    for scale in (1, 2, 3):
        result = multiply(a * scale, b)
        assert np.array_equal(result, a * scale)
```

Use this choice on J716c for workloads similar to [the two tested shapes](../../adaptive/RESULTS.md#reusing-workers-for-repeated-matrices). The three threads use CPUs 2, 8 and 15, one in each group. The caller keeps its existing CPU assignment. If the calling thread lacks access to any required CPU, this mode refuses to run. For unrestricted placement use `MatmulPool(3)`. In that mode the caller does part of the work. Ordinary `matmul` continues to use the original library.

Workers sleep between calls. Calls to one pool are serialized. Close the pool before discarding it, and create a new pool in a child process after a fork. Inputs must stay valid until the call finishes. More workers can be substantially slower for some shapes.

Use these checks from this directory. The setup and removal commands below work only on the verified local copies, with no sudo.

```bash
python3 -I -B ../../adaptive/matrix/option.py check
~/eyelinux/build/night/qvk/bin/python -I -B test_team.py
~/eyelinux/build/night/qvk/bin/python -I -B test_spread.py
```

To remove just the pool after closing clients, run `python3 -I -B ../../adaptive/matrix/option.py remove`. Run the same command with `install` to add it back. The [pool build](../../adaptive/matrix/lanes/build.py) compiles into a private staging area with pinned sources. The original build script below still builds only the original kernel and checker.

## How the CPU path works

[The kernel](sme.c) transposes 32-row panels of A, then forms four 16 × 16 tiles at once with FP32 outer products. It reads B directly in the selected version and includes packing A and storing C in the measurement. [The batch entry point](batch.c) shares work dynamically between ordinary POSIX threads, allocating temporary buffers per call. It leaves affinity and priorities alone. See [the kernel's SME interface](https://docs.kernel.org/arch/arm64/sme.html) and [Arm ACLE](https://arm-software.github.io/acle/main/acle.html).

## Checks and evidence

```bash
bash build.sh
~/eyelinux/build/night/qvk/bin/python -I -B test_api.py
python3 -I -B measure.py --report ../runs/matcheck-jaqtpbkm
python3 -I -B run_numpy.py --report ../runs/pythonmm-pmmndx8v
```

- The C test compares every output element against a scalar-source, compiler-vectorized ordered calculation on six patterns and two packing choices. All 786,432 entries were bitwise identical. The timed workers also check a known output hash. The C timing uses repeated 256 × 256 pairs in cache with independent work units. Screening covered two packing methods and worker placement. Eight measured runs used 36,000 products per job.
- The Python test covers 320 valid calls on varying matrix sizes, batching modes and worker counts including simultaneous callers. It compares with a float64 calculation at absolute tolerance 0.00021, requires identical results between worker counts, and exercises invalid inputs. The application test performs 512 calls on batches of 32 dense 256 × 256 matrices. It changes the input on each call. Dyadic input values make the exact dot products representable in FP32. Each trial verifies the initial and last entire output hashes and a changing element from every call. Normal draws are covered separately by the float64 check.
- The NumPy comparator used 12 OpenBLAS threads, the best of the short batched screen. The second size screen used 1,024 × 1,024 matrices. Both screens are preliminary. The application timing includes dispatch, return-array allocation and input changes. The system energy measurement adds interpreter startup, setup and six seconds of recovery. All eight runs were at the original CPU limits with the lit panel held constant.
- For a new measured run use `python3 -I -B measure.py 1 12 0` for C or `python3 -I -B run_numpy.py batched 512 12 0` for Python. Each takes about 90 seconds on AC. Stop if a temperature or power check fails. Keep the desktop steady. The lab trusts only a recorded build of the C checker. Review any change before updating a binary digest.

Removing this directory removes the optional module. Nothing is preloaded or installed into another Python environment.
