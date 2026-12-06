//! Does a Rust engine compile a CUDA kernel at run time, and what fits on this card?
//!
//! D-0004 fixes a Rust engine with CUDA plugins and says the engine compiles a plugin
//! when it starts. That was never tried. Its reversal condition names this: "if plugins
//! cannot be compiled at start in a workable way, the stack is reconsidered". This spike
//! answers it, and measures what T-0005 asks for: bytes per parcel, time per step, and
//! the largest number of parcels the card holds.
//!
//! Nothing here is the engine. It is one measurement, kept so that the numbers in the
//! records can be reproduced:
//!
//!     cargo run --release            every measurement
//!     cargo run --release -- probe   the memory probe alone
//!
//! The kernel is compiled by NVRTC from the string below, in this process. NVRTC turns
//! CUDA C++ into PTX and needs no host compiler, so a plugin is a text file the engine
//! reads at start. MSVC is still needed to link this Rust binary, which is how Rust
//! works on Windows and has nothing to do with CUDA.

use std::ffi::{c_char, c_int, c_uint, c_void, CStr, CString};
use std::time::Instant;

// ---------------------------------------------------------------- the foreign functions

type CUdevice = c_int;
type CUcontext = *mut c_void;
type CUmodule = *mut c_void;
type CUfunction = *mut c_void;
type CUdeviceptr = u64;
type NvrtcProgram = *mut c_void;

// The driver API is versioned in its symbol names: the toolkit's headers rename
// cuMemAlloc to cuMemAlloc_v2, and the import library carries the suffixed name.
#[link(name = "cuda")]
extern "C" {
    fn cuInit(flags: c_uint) -> c_int;
    fn cuDeviceGet(device: *mut CUdevice, ordinal: c_int) -> c_int;
    fn cuDeviceGetCount(count: *mut c_int) -> c_int;
    fn cuDeviceGetName(name: *mut c_char, len: c_int, dev: CUdevice) -> c_int;
    fn cuDeviceGetAttribute(pi: *mut c_int, attrib: c_int, dev: CUdevice) -> c_int;
    fn cuCtxCreate_v2(pctx: *mut CUcontext, flags: c_uint, dev: CUdevice) -> c_int;
    fn cuMemGetInfo_v2(free: *mut usize, total: *mut usize) -> c_int;
    fn cuModuleLoadData(module: *mut CUmodule, image: *const c_void) -> c_int;
    fn cuModuleGetFunction(f: *mut CUfunction, m: CUmodule, name: *const c_char) -> c_int;
    fn cuMemAlloc_v2(dptr: *mut CUdeviceptr, bytes: usize) -> c_int;
    fn cuMemFree_v2(dptr: CUdeviceptr) -> c_int;
    fn cuMemcpyHtoD_v2(dst: CUdeviceptr, src: *const c_void, bytes: usize) -> c_int;
    fn cuMemcpyDtoH_v2(dst: *mut c_void, src: CUdeviceptr, bytes: usize) -> c_int;
    #[allow(clippy::too_many_arguments)]
    fn cuLaunchKernel(f: CUfunction, gx: c_uint, gy: c_uint, gz: c_uint, bx: c_uint, by: c_uint,
                      bz: c_uint, shared: c_uint, stream: *mut c_void,
                      params: *mut *mut c_void, extra: *mut *mut c_void) -> c_int;
    fn cuCtxSynchronize() -> c_int;
    fn cuGetErrorString(err: c_int, s: *mut *const c_char) -> c_int;
}

#[link(name = "nvrtc")]
extern "C" {
    fn nvrtcCreateProgram(prog: *mut NvrtcProgram, src: *const c_char, name: *const c_char,
                          n_headers: c_int, headers: *const *const c_char,
                          include_names: *const *const c_char) -> c_int;
    fn nvrtcCompileProgram(prog: NvrtcProgram, n_options: c_int,
                           options: *const *const c_char) -> c_int;
    fn nvrtcGetPTXSize(prog: NvrtcProgram, size: *mut usize) -> c_int;
    fn nvrtcGetPTX(prog: NvrtcProgram, ptx: *mut c_char) -> c_int;
    fn nvrtcGetCUBINSize(prog: NvrtcProgram, size: *mut usize) -> c_int;
    fn nvrtcGetCUBIN(prog: NvrtcProgram, cubin: *mut c_char) -> c_int;
    fn nvrtcGetProgramLogSize(prog: NvrtcProgram, size: *mut usize) -> c_int;
    fn nvrtcGetProgramLog(prog: NvrtcProgram, log: *mut c_char) -> c_int;
    fn nvrtcGetErrorString(result: c_int) -> *const c_char;
    fn nvrtcVersion(major: *mut c_int, minor: *mut c_int) -> c_int;
}

// ---------------------------------------------------------------- errors, reported not panicked

/// What went wrong, in words a reader of the record can act on.
type Fail = String;

fn cu(code: c_int, what: &str) -> Result<(), Fail> {
    if code == 0 {
        return Ok(());
    }
    let mut s: *const c_char = std::ptr::null();
    let name = unsafe {
        if cuGetErrorString(code, &mut s) == 0 && !s.is_null() {
            CStr::from_ptr(s).to_string_lossy().into_owned()
        } else {
            format!("driver error {}", code)
        }
    };
    Err(format!("{}: {}", what, name))
}

fn nv(code: c_int, what: &str) -> Result<(), Fail> {
    if code == 0 {
        return Ok(());
    }
    let name = unsafe {
        let s = nvrtcGetErrorString(code);
        if s.is_null() {
            format!("nvrtc error {}", code)
        } else {
            CStr::from_ptr(s).to_string_lossy().into_owned()
        }
    };
    Err(format!("{}: {}", what, name))
}

// ---------------------------------------------------------------- the kernel, as a string

/// Direct gravity, every parcel against every other. Two kernels, so that the cost of
/// double precision on this card is measured and not guessed: `gravity_f32` holds the
/// state in 32-bit and accumulates the energy sum in 64-bit, which is what D-0003 rule 5
/// asks for; `gravity_f64` holds everything in 64-bit, for comparison.
///
/// Direct summation is here because it is exact, not because the engine would use it:
/// its cost is the square of the number of parcels, and the measurement below shows why
/// distant gravity has to be computed another way.
const KERNEL: &str = r#"
// A struct of four doubles rather than CUDA's double4, which the toolkit's headers
// now deprecate in favour of alignment-specific names. One plain struct keeps the
// kernel free of a warning and of a name that moves between toolkit versions.
struct D4 { double x, y, z, w; };

extern "C" __global__
void gravity_f32(const float4* __restrict__ pos, float4* acc, double* pe,
                 int n, float g, float eps2)
{
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    const float4 a = pos[i];
    float ax = 0.0f, ay = 0.0f, az = 0.0f;
    double p = 0.0;                      // the ledger's sum, in 64-bit
    for (int j = 0; j < n; ++j) {
        if (j == i) continue;
        const float4 b = pos[j];
        const float dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z;
        const float inv = rsqrtf(dx*dx + dy*dy + dz*dz + eps2);
        const float f = g * b.w * inv * inv * inv;
        ax += f * dx; ay += f * dy; az += f * dz;
        p -= 0.5 * (double)(g * a.w * b.w) * (double)inv;
    }
    acc[i] = make_float4(ax, ay, az, 0.0f);
    pe[i] = p;
}

extern "C" __global__
void gravity_f64(const D4* __restrict__ pos, D4* acc, double* pe,
                 int n, double g, double eps2)
{
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    const D4 a = pos[i];
    double ax = 0.0, ay = 0.0, az = 0.0, p = 0.0;
    for (int j = 0; j < n; ++j) {
        if (j == i) continue;
        const D4 b = pos[j];
        const double dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z;
        const double inv = rsqrt(dx*dx + dy*dy + dz*dz + eps2);
        const double f = g * b.w * inv * inv * inv;
        ax += f * dx; ay += f * dy; az += f * dz;
        p -= 0.5 * g * a.w * b.w * inv;
    }
    D4 out; out.x = ax; out.y = ay; out.z = az; out.w = 0.0;
    acc[i] = out;
    pe[i] = p;
}
"#;

// ---------------------------------------------------------------- one parcel's state

/// The fields of docs/ENGINE.md, version 1 of the state description, as bytes. Written
/// out so that the figure in T-0005 is a sum of named parts and not a guess.
const STATE: &[(&str, usize)] = &[
    ("id (u32)", 4),
    ("cell (3 x i32)", 12),
    ("offset in cell (3 x f32)", 12),
    ("momentum (3 x f32)", 12),
    ("species, matter and antimatter (44 x f32)", 176),
    ("internal energy (f32)", 4),
    ("radiation energy (f32)", 4),
    ("support size (f32)", 4),
    ("provenance (2 x f32)", 8),
    ("step level, padded (u32)", 4),
];

fn bytes_per_parcel() -> usize {
    STATE.iter().map(|(_, n)| n).sum()
}

// ---------------------------------------------------------------- the measurements

struct Device {
    name: String,
    major: c_int,
    minor: c_int,
    sms: c_int,
    total: usize,
    free: usize,
}

fn device() -> Result<(CUdevice, Device), Fail> {
    cu(unsafe { cuInit(0) }, "cuInit")?;
    let mut count: c_int = 0;
    cu(unsafe { cuDeviceGetCount(&mut count) }, "cuDeviceGetCount")?;
    if count == 0 {
        return Err("no CUDA device is present".into());
    }
    let mut dev: CUdevice = 0;
    cu(unsafe { cuDeviceGet(&mut dev, 0) }, "cuDeviceGet")?;
    let mut raw = [0i8; 256];
    cu(unsafe { cuDeviceGetName(raw.as_mut_ptr(), raw.len() as c_int, dev) }, "cuDeviceGetName")?;
    let name = unsafe { CStr::from_ptr(raw.as_ptr()) }.to_string_lossy().into_owned();

    let attr = |a: c_int| -> Result<c_int, Fail> {
        let mut v: c_int = 0;
        cu(unsafe { cuDeviceGetAttribute(&mut v, a, dev) }, "cuDeviceGetAttribute")?;
        Ok(v)
    };
    // 75, 76 and 16 are compute capability major, minor and multiprocessor count.
    let (major, minor, sms) = (attr(75)?, attr(76)?, attr(16)?);

    let mut ctx: CUcontext = std::ptr::null_mut();
    cu(unsafe { cuCtxCreate_v2(&mut ctx, 0, dev) }, "cuCtxCreate")?;
    let (mut free, mut total) = (0usize, 0usize);
    cu(unsafe { cuMemGetInfo_v2(&mut free, &mut total) }, "cuMemGetInfo")?;
    Ok((dev, Device { name, major, minor, sms, total, free }))
}

fn nvrtc_version() -> Result<String, Fail> {
    let (mut vmaj, mut vmin) = (0, 0);
    nv(unsafe { nvrtcVersion(&mut vmaj, &mut vmin) }, "nvrtcVersion")?;
    Ok(format!("NVRTC {}.{}", vmaj, vmin))
}

/// Compile the kernel in this process. This is the question D-0004 rests on.
///
/// `arch` is either `sm_86`, which asks for the card's own machine code (a cubin), or
/// `compute_86`, which asks for PTX that the driver compiles further when the module is
/// loaded. The difference matters here: this machine's driver supports CUDA 13.2 and its
/// toolkit is 13.4, so the driver refuses PTX that the newer NVRTC emits, while machine
/// code for the card it already has loads without the driver compiling anything.
fn compile(arch: &str) -> Result<(Vec<u8>, String), Fail> {
    let cubin = arch.starts_with("sm_");
    let src = CString::new(KERNEL).map_err(|e| e.to_string())?;
    let name = CString::new("gravity.cu").map_err(|e| e.to_string())?;
    let mut prog: NvrtcProgram = std::ptr::null_mut();
    nv(unsafe {
        nvrtcCreateProgram(&mut prog, src.as_ptr(), name.as_ptr(), 0,
                           std::ptr::null(), std::ptr::null())
    }, "nvrtcCreateProgram")?;

    // Compile for the card actually present, not for a baseline.
    let target = CString::new(format!("--gpu-architecture={}", arch)).map_err(|e| e.to_string())?;
    let line = CString::new("--std=c++17").map_err(|e| e.to_string())?;
    let options = [target.as_ptr(), line.as_ptr()];
    let built = unsafe { nvrtcCompileProgram(prog, options.len() as c_int, options.as_ptr()) };

    // The log is read whether the compilation succeeded or failed: a warning is worth
    // seeing, and a failure is only useful with its message.
    let mut log_size = 0usize;
    nv(unsafe { nvrtcGetProgramLogSize(prog, &mut log_size) }, "nvrtcGetProgramLogSize")?;
    let mut log = String::new();
    if log_size > 1 {
        let mut buf = vec![0i8; log_size];
        nv(unsafe { nvrtcGetProgramLog(prog, buf.as_mut_ptr()) }, "nvrtcGetProgramLog")?;
        log = unsafe { CStr::from_ptr(buf.as_ptr()) }.to_string_lossy().trim().to_owned();
    }
    if built != 0 {
        return Err(format!("the kernel did not compile: {}\n{}",
                           nv(built, "nvrtcCompileProgram").unwrap_err(), log));
    }

    let mut size = 0usize;
    if cubin {
        nv(unsafe { nvrtcGetCUBINSize(prog, &mut size) }, "nvrtcGetCUBINSize")?;
    } else {
        nv(unsafe { nvrtcGetPTXSize(prog, &mut size) }, "nvrtcGetPTXSize")?;
    }
    let mut buf = vec![0i8; size];
    if cubin {
        nv(unsafe { nvrtcGetCUBIN(prog, buf.as_mut_ptr()) }, "nvrtcGetCUBIN")?;
    } else {
        nv(unsafe { nvrtcGetPTX(prog, buf.as_mut_ptr()) }, "nvrtcGetPTX")?;
    }
    let bytes = buf.iter().map(|&c| c as u8).collect::<Vec<u8>>();

    let kind = if cubin { "machine code for the card" } else { "PTX for the driver to compile" };
    let note = if log.is_empty() {
        format!("{} bytes of {}", bytes.len(), kind)
    } else {
        format!("{} bytes of {}; log: {}", bytes.len(), kind, log)
    };
    Ok((bytes, note))
}

struct Timing {
    ms: f64,
    pairs_per_s: f64,
    energy: f64,
}

/// Run one kernel at one size and time it. The state is a sphere of parcels with a fixed
/// pattern, not a random one: the spike measures cost, and a seed would suggest it
/// measures physics.
fn time_step(func: CUfunction, n: usize, wide: bool, steps: usize) -> Result<Timing, Fail> {
    let vec_bytes = if wide { 32usize } else { 16usize };
    let mut host = vec![0u8; n * vec_bytes];
    for i in 0..n {
        // A deterministic spiral, so that no two parcels sit at one point.
        let t = i as f64 * 0.7548776662466927;
        let r = (i as f64 / n as f64).cbrt();
        let (x, y, z) = (r * t.cos(), r * t.sin(), r * (t * 0.5).sin());
        let m = 1.0 / n as f64;
        let at = i * vec_bytes;
        if wide {
            for (k, v) in [x, y, z, m].iter().enumerate() {
                host[at + k * 8..at + k * 8 + 8].copy_from_slice(&v.to_ne_bytes());
            }
        } else {
            for (k, v) in [x as f32, y as f32, z as f32, m as f32].iter().enumerate() {
                host[at + k * 4..at + k * 4 + 4].copy_from_slice(&v.to_ne_bytes());
            }
        }
    }

    let (mut pos, mut acc, mut pe): (CUdeviceptr, CUdeviceptr, CUdeviceptr) = (0, 0, 0);
    cu(unsafe { cuMemAlloc_v2(&mut pos, n * vec_bytes) }, "cuMemAlloc pos")?;
    let free_all = |pos: CUdeviceptr, acc: CUdeviceptr, pe: CUdeviceptr| unsafe {
        for p in [pos, acc, pe] {
            if p != 0 {
                cuMemFree_v2(p);
            }
        }
    };
    if let Err(e) = cu(unsafe { cuMemAlloc_v2(&mut acc, n * vec_bytes) }, "cuMemAlloc acc") {
        free_all(pos, 0, 0);
        return Err(e);
    }
    if let Err(e) = cu(unsafe { cuMemAlloc_v2(&mut pe, n * 8) }, "cuMemAlloc pe") {
        free_all(pos, acc, 0);
        return Err(e);
    }

    let mut run = || -> Result<(f64, f64), Fail> {
        cu(unsafe {
            cuMemcpyHtoD_v2(pos, host.as_ptr() as *const c_void, n * vec_bytes)
        }, "cuMemcpyHtoD")?;

        let mut ni = n as c_int;
        let block: c_uint = 128;
        let grid = ((n as c_uint) + block - 1) / block;

        // One warm-up launch: the first launch of a module pays for its load.
        let mut g32: f32 = 1.0;
        let mut e32: f32 = 1.0e-4;
        let mut g64: f64 = 1.0;
        let mut e64: f64 = 1.0e-4;
        let mut params: Vec<*mut c_void> = if wide {
            vec![&mut pos as *mut _ as *mut c_void, &mut acc as *mut _ as *mut c_void,
                 &mut pe as *mut _ as *mut c_void, &mut ni as *mut _ as *mut c_void,
                 &mut g64 as *mut _ as *mut c_void, &mut e64 as *mut _ as *mut c_void]
        } else {
            vec![&mut pos as *mut _ as *mut c_void, &mut acc as *mut _ as *mut c_void,
                 &mut pe as *mut _ as *mut c_void, &mut ni as *mut _ as *mut c_void,
                 &mut g32 as *mut _ as *mut c_void, &mut e32 as *mut _ as *mut c_void]
        };
        let launch = |params: &mut Vec<*mut c_void>| -> Result<(), Fail> {
            cu(unsafe {
                cuLaunchKernel(func, grid, 1, 1, block, 1, 1, 0, std::ptr::null_mut(),
                               params.as_mut_ptr(), std::ptr::null_mut())
            }, "cuLaunchKernel")?;
            cu(unsafe { cuCtxSynchronize() }, "cuCtxSynchronize")
        };
        launch(&mut params)?;

        let start = Instant::now();
        for _ in 0..steps {
            launch(&mut params)?;
        }
        let ms = start.elapsed().as_secs_f64() * 1000.0 / steps as f64;

        // Read the ledger back and sum it in 64-bit on the host, as the engine would.
        let mut energy = vec![0f64; n];
        cu(unsafe {
            cuMemcpyDtoH_v2(energy.as_mut_ptr() as *mut c_void, pe, n * 8)
        }, "cuMemcpyDtoH")?;
        let total: f64 = energy.iter().sum();
        if !total.is_finite() {
            return Err(format!("the energy sum at n = {} is not finite", n));
        }
        Ok((ms, total))
    };

    let outcome = run();
    // The buffers are freed whichever way the run went: a spike that leaks is a spike
    // whose later measurements are wrong.
    free_all(pos, acc, pe);
    let (ms, energy) = outcome?;

    let pairs = (n as f64) * (n as f64 - 1.0);
    Ok(Timing { ms, pairs_per_s: pairs / (ms / 1000.0), energy })
}

/// The largest number of parcels whose state and one working copy fit in the card's
/// memory, found by halving the interval rather than by arithmetic on the free figure.
fn probe(bytes: usize) -> Result<(usize, usize, usize), Fail> {
    let (mut free, mut total) = (0usize, 0usize);
    cu(unsafe { cuMemGetInfo_v2(&mut free, &mut total) }, "cuMemGetInfo")?;
    let per_parcel = bytes * 2; // the state, and the copy a step writes into
    let fits = |n: usize| -> bool {
        if n == 0 {
            return true;
        }
        let mut p: CUdeviceptr = 0;
        let ok = unsafe { cuMemAlloc_v2(&mut p, n * per_parcel) } == 0;
        if ok {
            unsafe { cuMemFree_v2(p) };
        }
        ok
    };
    let mut lo = 0usize;
    let mut hi = free / per_parcel + 1;
    while lo + 1 < hi {
        let mid = lo + (hi - lo) / 2;
        if fits(mid) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    Ok((lo, free, total))
}

// ---------------------------------------------------------------- the report

fn gib(bytes: usize) -> f64 {
    bytes as f64 / (1024.0 * 1024.0 * 1024.0)
}

fn report() -> Result<(), Fail> {
    println!("CUDA spike for T-0005, D-0004. One measurement, not the engine.\n");

    let (_dev, d) = device()?;
    println!("## The card");
    println!("{} , compute capability {}.{}, {} multiprocessors", d.name, d.major, d.minor, d.sms);
    println!("memory: {:.2} GiB total, {:.2} GiB free with the display on this card\n",
             gib(d.total), gib(d.free));

    println!("## Compiling a plugin at run time");
    println!("{}", nvrtc_version()?);

    // The path that has to work: machine code for the card that is here.
    let sm = format!("sm_{}{}", d.major, d.minor);
    let (image, note) = compile(&sm)?;
    println!("{}: compiled in this process, {}", sm, note);
    let mut module: CUmodule = std::ptr::null_mut();
    cu(unsafe { cuModuleLoadData(&mut module, image.as_ptr() as *const c_void) },
       "cuModuleLoadData")?;
    println!("{}: the module loaded.", sm);

    // The other path, reported and not required: PTX, which the driver compiles when
    // the module is loaded. On this machine the toolkit is ahead of the driver, so this
    // is expected to fail, and an engine that shipped PTX alone would fail with it.
    let compute = format!("compute_{}{}", d.major, d.minor);
    match compile(&compute) {
        Ok((ptx, note)) => {
            println!("{}: compiled in this process, {}", compute, note);
            let mut other: CUmodule = std::ptr::null_mut();
            match cu(unsafe { cuModuleLoadData(&mut other, ptx.as_ptr() as *const c_void) },
                     "cuModuleLoadData") {
                Ok(()) => println!("{}: the driver accepted the PTX as well.", compute),
                Err(e) => println!("{}: the driver REFUSED the PTX: {}", compute, e),
            }
        }
        Err(e) => println!("{}: did not compile: {}", compute, e),
    }
    println!();
    let mut f32_fn: CUfunction = std::ptr::null_mut();
    let mut f64_fn: CUfunction = std::ptr::null_mut();
    let n32 = CString::new("gravity_f32").map_err(|e| e.to_string())?;
    let n64 = CString::new("gravity_f64").map_err(|e| e.to_string())?;
    cu(unsafe { cuModuleGetFunction(&mut f32_fn, module, n32.as_ptr()) }, "cuModuleGetFunction f32")?;
    cu(unsafe { cuModuleGetFunction(&mut f64_fn, module, n64.as_ptr()) }, "cuModuleGetFunction f64")?;
    println!("both kernels were found in the loaded module.");
    println!("ANSWER: a plugin can be a text file the engine compiles when it starts,");
    println!("provided it compiles to machine code for the card and not to PTX.\n");

    let bytes = bytes_per_parcel();
    println!("## Bytes for one parcel");
    for (what, n) in STATE {
        println!("{:>5}  {}", n, what);
    }
    println!("{:>5}  one parcel, version 1 of the state description", bytes);
    println!("{:>5}  with one working copy, which a step needs\n", bytes * 2);

    println!("## Time for one step of direct gravity");
    println!("Every parcel against every other, which is exact and is the wrong way to do");
    println!("it. The figures show why.\n");
    println!("{:>9}  {:>11}  {:>11}  {:>9}  {:>13}  {:>11}",
             "parcels", "f32 ms", "f64 ms", "f64/f32", "f32 pairs/s", "ledger diff");
    let mut last: Option<Timing> = None;
    for &n in &[4096usize, 16384, 65536, 131072] {
        let steps = if n <= 16384 { 20 } else { 5 };
        let a = time_step(f32_fn, n, false, steps)?;
        let b = time_step(f64_fn, n, true, steps)?;
        // How far the 32-bit state moves the ledger's sum away from the 64-bit one.
        // D-0003 rule 5 keeps the sum in 64-bit; this says what the state's precision costs.
        let diff = ((a.energy - b.energy) / b.energy).abs();
        println!("{:>9}  {:>11.2}  {:>11.2}  {:>9.1}  {:>13.3e}  {:>11.2e}",
                 n, a.ms, b.ms, b.ms / a.ms, a.pairs_per_s, diff);
        last = Some(a);
    }
    if let Some(t) = last {
        let million = 1_048_576f64;
        let seconds = (million * million) / t.pairs_per_s;
        println!("\nAt the measured rate, 1048576 parcels would need about {:.0} s for one step.", seconds);
        println!("That is the measurement behind the rule in docs/ENGINE.md: distant gravity");
        println!("cannot be computed parcel against parcel, and needs a grid or a tree.");
    }

    println!("\n## The largest number of parcels the card holds");
    let (fit, free, total) = probe(bytes)?;
    println!("state and one working copy, {} bytes a parcel", bytes * 2);
    println!("largest allocation that succeeded: {} parcels", fit);
    println!("{:.2} GiB free of {:.2} GiB at the time of the probe", gib(free), gib(total));
    println!("\nHost memory holds the whole state, so the figure above is what the card");
    println!("works on at once, not a limit on the simulation.");
    Ok(())
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let outcome = if args.first().map(|s| s.as_str()) == Some("probe") {
        device().and_then(|_| {
            let bytes = bytes_per_parcel();
            probe(bytes).map(|(fit, free, total)| {
                println!("{} parcels, {:.2} GiB free of {:.2} GiB, {} bytes a parcel",
                         fit, gib(free), gib(total), bytes * 2);
            })
        })
    } else {
        report()
    };
    if let Err(e) = outcome {
        // A failure here is a result: it is what D-0004's reversal condition asks about.
        eprintln!("\nthe spike did not finish: {}", e);
        eprintln!("\nRecord this in T-0005 as it stands. If the kernel could not be compiled");
        eprintln!("at run time, D-0004 needs a decision that names what failed.");
        std::process::exit(1);
    }
}
