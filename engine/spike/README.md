# The CUDA spike

One measurement, not the engine. It answers the question [D-0004](../../decisions/D-0004.md) rests on and was never tried: **does a Rust engine compile a CUDA plugin when it starts?** It also takes the figures [T-0005](../../tasks/T-0005.md) asks for.

D-0004's reversal condition names this: "if plugins cannot be compiled at start in a workable way, the stack is reconsidered". So the spike had to come before anything was built on that decision.

## Running it

The toolkit's own `CUDA_PATH` is read by `build.rs`, so nothing is written down. Rust on Windows links with MSVC, which is not on the path by default:

```sh
# cmd, from this directory
"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
cargo build --release
set PATH=%CUDA_PATH%\bin\x64;%PATH%
target\release\cuda-spike.exe          REM every measurement
target\release\cuda-spike.exe probe    REM the memory probe alone
```

No crate is used: the CUDA driver API and NVRTC are declared as foreign functions in `src/main.rs`. A spike that needs a crate registry is a spike that cannot be reproduced offline.

## What it does

1. Opens the card and reports its compute capability and memory.
2. Compiles the kernel in `KERNEL` **in this process**, with NVRTC, twice: once to machine code for the card (`sm_86`) and once to PTX (`compute_86`). It loads each and reports which the driver accepts.
3. Adds up the bytes of one parcel from the fields of [docs/ENGINE.md](../../docs/ENGINE.md), so the figure is a sum of named parts.
4. Times one step of direct gravity at four sizes, in 32-bit and in 64-bit, and compares the two energy sums.
5. Finds the largest number of parcels whose state and one working copy fit in the card's memory, by halving the interval rather than by arithmetic on the free figure.

The kernel sums every parcel against every other. That is exact and is the wrong way to do it; the timing shows why, and the figure is the measurement behind the rule in `docs/ENGINE.md` that distant gravity needs a grid or a tree.

## What it is not

It runs no physics. The parcels sit on a fixed spiral, with no seed, because the spike measures cost and a seed would suggest it measures something about matter. The kernel is not a plugin of the engine and has no manifest.

## Two things worth knowing before writing the engine

- **Compile to machine code for the card, not to PTX.** This machine's driver supports CUDA 13.2 and its toolkit is 13.4, so the driver refuses the PTX that the newer NVRTC emits. Machine code for a card that is already present needs nothing further from the driver. An engine that shipped PTX alone would fail here.
- **MSVC is needed to link the Rust binary, and not for the kernel.** NVRTC turns CUDA C++ into machine code without a host compiler, so a plugin stays a text file the engine reads at start.

The measured figures are recorded in [T-0005](../../tasks/T-0005.md) with their date.
