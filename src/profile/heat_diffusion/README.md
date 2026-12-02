# Heat diffusion: profiling and incremental optimisation

Ten **independent Python scripts** demonstrate successive improvements to a 2D explicit heat diffusion solver. Each script includes its own imports, initial-condition generation, argument parsing, numerical solver and result output. No `common.py`, shared reference implementation, benchmarking harness or timing code is needed.

## Physics and numerical method

We solve the 2D heat equation

$$\frac{\partial T}{\partial t}=D\left(\frac{\partial^2 T}{\partial x^2}+\frac{\partial^2 T}{\partial y^2}\right)$$

on an $N\times N$ grid with a Gaussian hot spot and fixed zero-temperature boundaries. An explicit five-point finite-difference stencil gives

$$T_{i,j}^{n+1}=T_{i,j}^n+D\Delta t\left[\frac{T_{i-1,j}^n-2T_{i,j}^n+T_{i+1,j}^n}{\Delta x^2}+\frac{T_{i,j-1}^n-2T_{i,j}^n+T_{i,j+1}^n}{\Delta x^2}\right].$$

Here $D$ is the diffusion coefficient, $\Delta t$ is the time step and $\Delta x=1/(N-1)$ is the grid spacing on a unit square. Stability requires $D\Delta t/\Delta x^2\le 1/4$. The symbol $\alpha$ is deliberately **not introduced in V0**; it is introduced as a precomputed coefficient in V1. Every step reads the old field and writes a separate new field, never updating in place.

## Run a version

```bash
python -m pip install -r requirements.txt
python v0_baseline.py --n 128 --steps 20
python v3_buffers.py --n 128 --steps 20
python v5_numpy.py --n 128 --steps 20
```

`--n` is the side length of the square grid; `--steps` is the number of updates; `--D` is the diffusion coefficient (default 1), and `--dt` is the physical time step (default $10^{-6}$). Grid spacing `dx=1/(n-1)` is computed from the grid size. All scripts print the final field sum and central temperature as a quick sanity check. Use the same options when comparing versions.

## Versions and teaching points

| Script | Improvement | What to inspect |
|---|---|---|
| `v0_baseline.py` | Deliberately inefficient: two `second_derivative()` calls per cell, repeated powers/divisions, new copy each step | Function-call count and slow lines |
| `v1_coefficients.py` | Rearrange stencil, introduce `alpha=D*dt/dx**2` and `beta=1-4*alpha` | Less arithmetic but still one `stencil()` call per cell |
| `v2_inline.py` | Inline the tiny stencil function | Remove Python call overhead |
| `v3_buffers.py` | Allocate output once; swap two array references | Avoid full array copies on every step |
| `v4_cache_order.py` | Compare `ij`/`ji` loop nesting and C/F array layouts | Spatial locality and stride; Python overhead may hide effects |
| `v5_numpy.py` | Vectorised NumPy slices | Move inner loops to native code; note temporary arrays |
| `v6_numba.py` | Numba `@njit` on a fused loop | Compiled scalar operations, no slice temporaries |
| `v7_numba_parallel.py` | Numba `prange` for independent rows | Thread parallelism and memory-bandwidth limits |
| `v8_numba_cache.py` | Compiled `ij` vs `ji` with C/F layouts | Isolate cache-order effects from Python loop overhead |

| `v9_cupy.py` | CuPy vectorised GPU stencil | GPU memory traffic, kernel launches and asynchronous execution |

### Why each change matters

**V0 → V1:** The original code uses `D`, `dt`, `dx` and `dy` directly in the finite-difference expression. In V1, introduce $\alpha=D\Delta t/\Delta x^2$ once and $\beta=1-4\alpha$. The update becomes $\beta T_{i,j}+\alpha(T_\mathrm{north}+T_\mathrm{south}+T_\mathrm{west}+T_\mathrm{east})$. This removes repeated divisions and powers from the inner loop.

**V1 → V2:** `stencil()` is called for every interior cell and time step. Inline its arithmetic to eliminate millions of Python calls.

**V2 → V3:** Replace `out = T.copy()` inside the time loop with a single initial copy and `T, out = out, T`. Boundary values stay zero in both arrays.

**V3 → V4:** A C-contiguous array stores adjacent columns together, so `for i` then `for j` traverses contiguous locations; Fortran-contiguous layout reverses the preferred order. Compare all four combinations:

```bash
python v4_cache_order.py --n 256 --steps 30 --dt 1e-6 --layout C --order ij
python v4_cache_order.py --n 256 --steps 30 --dt 1e-6 --layout C --order ji
python v4_cache_order.py --n 256 --steps 30 --dt 1e-6 --layout F --order ij
python v4_cache_order.py --n 256 --steps 30 --dt 1e-6 --layout F --order ji
```

**V4 → V5:** Array slices eliminate the Python spatial loops. Intermediate NumPy arrays may still increase memory traffic.

**V5 → V6:** `@njit` compiles the fused stencil. The first call includes JIT compilation; run the program a second time for a cleaner comparison of steady-state behaviour, but note that a new process still needs compilation. For rigorous steady-state timing, call the compiled solver twice in one Python process and time only the second invocation (e.g. later in Jupyter).

**V6 → V7:** `prange` parallelises independent rows within each step. Try `NUMBA_NUM_THREADS=1`, `2`, `4`, `8`; very small grids may be slower because of parallel overhead.

**V7 → V8:** Compare the same loop orders and layouts after compilation:

```bash
python v8_numba_cache.py --n 512 --steps 100 --dt 1e-7 --layout C --order ij
python v8_numba_cache.py --n 512 --steps 100 --dt 1e-7 --layout C --order ji
python v8_numba_cache.py --n 512 --steps 100 --dt 1e-7 --layout F --order ij
python v8_numba_cache.py --n 512 --steps 100 --dt 1e-7 --layout F --order ji
```

## Profiling cookbook

### 1. cProfile: where does the program spend time?

```bash
python -m cProfile -s cumulative v0_baseline.py --n 128 --steps 20
python -m cProfile -s tottime v1_coefficients.py --n 128 --steps 20
python -m cProfile -s tottime v2_inline.py --n 128 --steps 20
```

`ncalls` counts calls, `tottime` excludes called functions, and `cumtime` includes them. Notice `second_derivative()` in V0 and `stencil()` in V1 disappearing in V2. cProfile introduces overhead and is less informative inside Numba-compiled loops.

### 2. line_profiler / kernprof: which lines are expensive?

All files are standalone and **do not require an `@profile` decorator**. Use `kernprof` with `-p` to select the solver function:

```bash
kernprof -l -v -p solve v0_baseline.py --n 64 --steps 10
kernprof -l -v -p solve v2_inline.py --n 64 --steps 10
kernprof -l -v -p solve v5_numpy.py --n 128 --steps 20
```

`-l` enables line profiling; `-v` prints results; `-p solve` selects the named function. If your installed `kernprof` version does not support `-p`, temporarily add `@profile` directly above `def solve(...)` and run `kernprof -l -v ...` instead. For V0 you can also profile `second_derivative` by decorating it. Line profiling can slow scalar loops substantially, so use smaller grids. Compiled Numba operations are not broken down into Python source lines by these profilers.

### 3. Scalene: Python vs native time and memory

```bash
scalene run --cpu --memory -- v0_baseline.py --n 128 --steps 20
scalene run --cpu --memory -- v5_numpy.py --n 256 --steps 50
```

Scalene's command-line syntax can vary by version: check `scalene --help` if necessary. Look at Python vs native execution and memory allocation. Native NumPy and Numba work will not have the same Python-line detail as the original loops.

### 4. Simple shell timing (outside the scripts)

```bash
/usr/bin/time -p python v0_baseline.py --n 128 --steps 20
/usr/bin/time -p python v2_inline.py --n 128 --steps 20
/usr/bin/time -p python v5_numpy.py --n 128 --steps 20
```

On systems without `/usr/bin/time`, use the shell's `time` command. This measures **whole-process wall time**, including imports, setup, and Numba JIT compilation. For Numba comparisons, use an in-process warm-up and timed second call later in Jupyter. Do not compare profiler-instrumented times to unprofiled runs.

## Classroom questions

1. Why can a tiny helper function dominate runtime when called millions of times?
2. What arithmetic is invariant across all cells and time steps?
3. Why is swapping array references cheaper than copying an array?
4. Why does the preferred traversal order depend on C vs Fortran memory layout?
5. Why can compiled Numba loops beat NumPy vectorisation?
6. Why can adding threads make a small problem slower?

**Correctness:** Compare `sum` and `center` across versions using identical arguments. Small floating-point differences are possible. For full numerical validation, compare the returned arrays with `np.testing.assert_allclose` in a notebook.

## V9: CuPy GPU execution

Install the CuPy package appropriate for your CUDA environment (for CUDA 13, for example, `python -m pip install cupy-cuda13x`). CuPy is optional and is not included in the CPU requirements. Run on a GPU allocation:

```bash
python v9_cupy.py --n 1024 --steps 1000 --dt 1e-7
```

V9 mirrors V5 using CuPy instead of NumPy. Both buffers and intermediate arrays reside on the GPU; only the final diagnostic scalars are copied to the CPU. Vectorised expressions can launch several kernels per step and create temporary arrays. A fused custom kernel would be a further optimisation.

For steady-state benchmarking, warm up and synchronise before and after the timed call (GPU execution is asynchronous):

```python
import time
import cupy as cp
from v9_cupy import initial_field, solve

n = 1024
T = initial_field(n)
dx = 1.0 / (n - 1)
solve(T.copy(), 1.0, dx, 1e-7, 1)
work = T.copy()
cp.cuda.get_current_stream().synchronize()
start = time.perf_counter()
result = solve(work, 1.0, dx, 1e-7, 1000)
cp.cuda.get_current_stream().synchronize()
print(time.perf_counter() - start)
```

Bash `time` instead measures the whole process, including GPU initialisation.

## Optional PNG output (V0–V9)

Install Matplotlib with `pip install matplotlib` if plotting is needed.

```bash
python v0_baseline.py --n 128 --steps 200 --png baseline.png
python v9_cupy.py --n 128 --steps 200 --png cupy.png
time python v9_cupy.py --n 128 --steps 200
```

All versions save the final field using the same fixed colour scale (0–1), physical coordinates and simulation time. The non-interactive Agg backend works on headless cluster nodes. Matplotlib is imported only when `--png` is supplied. V9 transfers the full final grid to the host only when plotting. Omit `--png` for timing and profiling.
