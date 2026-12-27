# Faster native builds

## Method

I used the first 26 C and C++ compilation units from the actual ggml compilation database. The replay checks the database digest, source location, compiler binary, permitted switches, compile command, target paths and all 26 existing object digests. Each trial compiles into a new directory. Cache hits and misses must account for all compiled files and **every object must match its existing counterpart byte for byte**. No checkout or existing build directory is modified.

An empty cache is different from cold disk reads. The data can be in the operating system's page cache throughout. Populated-cache trials use the same compiler, command line apart from output paths, and unchanged source content. They demonstrate a repeat compilation after a clean, configuration switch or branch switch. They do not measure a full project build. A normal incremental build with no work to do should avoid the compiler entirely. Generating build files, linking targets, testing and installing also affect real projects.

The [ccache manual](https://ccache.dev/manual/latest.html) describes the tradeoffs of direct and preprocessor mode. Direct lookup avoids a compiler pass but can miss a newly introduced header. The more conservative mode runs the preprocessor before reusing an object. I use content checks for compiler identity, no remote cache and a 2 GB target. The benchmark uses separate 1 GB test stores and leaves the regular cache alone. The measurements include process startup, object verification and the cache accounting calls. Power integration uses the [same whole-system method](README.md) as the other Linux trials.

## What changed time and energy

Four interleaved blocks used 12 compiler slots, 16 fresh processes and 416 verified outputs. The first and last two rows describe the cost of compiling the same 26 files when the build system requests them again. The second row started with an empty direct-mode cache each time. The two populated stores came from separate priming runs.

| Condition | Elapsed | Compiler CPU seconds | Finish + 7 s | 38 s |
|---|---:|---:|---:|---:|
| Plain | 6.920 s | 41.06 | 242.0 J | 455.1 J |
| Direct, empty | 7.149 s | 43.10 | 248.7 J | 456.6 J |
| Preprocessed, populated | 0.442 s | 2.40 | 70.8 J | 341.1 J |
| Direct, populated | 0.177 s | 0.21 | 63.5 J | 341.6 J |

The preprocessed mode saved 93.4–93.8% of elapsed time and 23.7–26.5% of equal-time energy across the four pairs. Direct mode saved another 0.26 seconds on the median but made little difference to equal-time energy. I chose the conservative mode. A cache is overhead when nearly every object is new. The 93.7% median saving applies only when all these compilations hit.


## How many compiler jobs to run

Four more interleaved blocks compiled the 26 units with an empty output directory and no cache. None of these trials changed kernel placement.

| Concurrent jobs | Elapsed | Finish + 7 s | 44 s | Peak °C |
|---|---:|---:|---:|---:|
| 6 | 8.852 s | 267.3 J | 511.0 J | 55.6 |
| 12 | 6.964 s | 240.2 J | 502.6 J | 54.9 |
| 16 | 6.451 s | 233.6 J | 498.5 J | 55.0 |
| 18 | 6.338 s | 231.1 J | 495.9 J | 55.0 |

For an isolated build of this size on AC, I would allow 18 jobs. Against 12 this saved 9.0% in elapsed time and 3.9% in energy through recovery. The equal-time advantage was 1.4% and small enough to be sensitive to desktop activity, although positive in all four pairs. This workload has independent translation units. One compiler finishing early does not hold every other worker at a barrier, as can happen during [parallel inference](INFERENCE.md). Limits appropriate to individual projects, memory-heavy link steps and concurrent jobs still apply.


## Cost of a new build with the selected settings

I repeated the plain, empty and populated conditions using only the conservative preprocessor mode. Six complete blocks included all six possible orders, with 468 additional object comparisons. I changed the equal-time window to 25 s for this series. Within a series it is the same for all treatments.

| 12 concurrent jobs | Elapsed | Finish + 7 s | 25 s |
|---|---:|---:|---:|
| Plain | 6.875 s | 241.3 J | 337.6 J |
| Empty | 7.116 s | 248.2 J | 343.3 J |
| Populated | 0.441 s | 70.9 J | 225.7 J |

All six first fills cost extra. In paired medians, the cold penalty was 4.2% in time and 2.0% in equal-time energy. With the same inputs already cached, the savings were 93.7% of elapsed time, 70.5% through recovery and 33.0% over 25 seconds. One complete reuse more than offsets the initial fill for this workload. The smaller absolute energy totals compared with the 38-second test include less time at idle.

## Installed for this user

* [ccache 4.14.1](tools/deliver.py) and its private libraries come from SHA-256 pinned, signature-verified Arch Linux ARM packages. The launcher passes a private library directory only to its loader. The compiler and its child processes keep their original library search. Configuration uses preprocessed hits, compiler content checks, a local target of 2 GB and no remote storage.
* The [unmodified CMake 4.5.1 command suite](tools/development.py) comes from the cached ARM64 wheel with [the publisher's SHA-256](https://pypi.org/project/cmake/4.5.1/#files). Ninja 1.13.2 comes from the signature-verified ARM repository. The user owns both installations. The launchers are `cmake`, `ctest`, `cpack`, `ninja` and `ccache` in `~/.local/bin`. Those commands were absent. The current shell and systemd user manager both search `/usr/bin` first. A future package of the same name there takes priority. System updates do not maintain the copies under `~/.local/share/eyelinux`.
* Installation checked the versions and configuration, added a header that had been absent, edited it, changed the compiler flags, restored them and compared outputs against plain C++. A second test built a C and C++ project with Ninja and CTest. The unchanged incremental build ran no commands. Editing a header caused the expected change in program behavior. Restoring it restored a byte-identical executable. Both installers passed installation and removal in a temporary home before live use.

### Use in projects

The local ggml project checks for ccache by default on configuration. Other projects differ. Existing build trees, selected generators and compilers were left intact. For a **new** trusted CMake project without automatic cache discovery, the [documented launcher variables](https://cmake.org/cmake/help/latest/envvar/CMAKE_LANG_COMPILER_LAUNCHER.html) set the compiler wrapper locally. For example, from the source directory use an unused output directory.

```sh
cmake -S . -B out -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache
cmake --build out --parallel 18
ccache --show-stats
```

No environment variable is required for the operating system. Avoid publishing the cache. Compiled objects may contain paths, data or debug information from local projects.

### Verification and removal

Run from `~/Projects/eyelinux`. Verification checks the exact files and links without launching a build. The manifests are the cache receipt and the tool receipt.

```sh
python3 -I -B gains/tools/deliver.py verify cache
python3 -I -B gains/tools/development.py verify
```

To remove only the additions, first reconfigure active projects that depend on them. The removal commands reject modified files and leave any cache data in `~/.cache/ccache` alone.

```sh
python3 -I -B gains/tools/development.py remove
python3 -I -B gains/tools/deliver.py remove cache
```

## Does a project actually pick it up?

After installation I built the actual ggml-base target with the delivered binaries and default user configuration. A temporary CMake parent included the unmodified ggml directory as a subdirectory, the way it is shipped with llama.cpp. An initial attempt as a standalone project failed before compilation because this copy omits `ggml.pc.in`. The successful test turns off the CPU backend, examples and tests to isolate the base static library. It uses no forced compiler launcher or flags for cache discovery.

Each of four processes received an empty home with the five installed commands, system tools, the verified cache configuration and a read-only source tree. Each configured a Release build with Ninja, built the nine objects, removed all outputs, rebuilt, and required a subsequent incremental run to do no work. There were two orders. The comparator explicitly disabled the project's cache detection. All **eight static archives** were byte-identical. Each automatic run reported nine initial misses followed by nine hits.

| Build mode | First build | Clean rebuild | Whole sequence | Finish + 7 s | 29 s |
|---|---:|---:|---:|---:|---:|
| Cache disabled | 4.568 s | 4.517 s | 9.828 s | 269.4 J | 375.7 J |
| Unmodified project detection | 4.663 s | 0.146 s | 5.551 s | 174.8 J | 319.3 J |

With the first fill included, the sequence took 42.7–44.3% less time and used 14.7–15.3% less energy over the same 29 seconds. These tests use fresh build directories. Existing user projects still control whether to use the tool.

