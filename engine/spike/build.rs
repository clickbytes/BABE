// Point the linker at the CUDA toolkit's import libraries: cuda.lib (the driver
// API) and nvrtc.lib (run-time compilation). CUDA_PATH is set by the toolkit's
// installer; it is read here rather than written down, so the spike follows a
// toolkit upgrade.
use std::path::PathBuf;

fn main() {
    println!("cargo:rerun-if-env-changed=CUDA_PATH");
    let root = match std::env::var("CUDA_PATH") {
        Ok(p) => PathBuf::from(p),
        Err(_) => {
            // Not an error at build time: main() reports the missing toolkit with
            // a message a reader can act on, which is more use than a link failure.
            println!("cargo:warning=CUDA_PATH is not set; the spike will not link");
            return;
        }
    };
    let libs = if cfg!(target_os = "windows") {
        root.join("lib").join("x64")
    } else {
        root.join("lib64")
    };
    println!("cargo:rustc-link-search=native={}", libs.display());
    // cuda.lib is a static stub, not an import library: `dumpbin /SYMBOLS` on the
    // toolkit's copy shows undecorated function bodies (`cuInit`) that load the
    // driver through function pointers, and no `__imp_` names. Linking it as a
    // dynamic library makes rustc look for `__imp_cuInit`, which is not there.
    println!("cargo:rustc-link-lib=static=cuda");
    // nvrtc.lib is an ordinary import library for nvrtc64_130_0.dll.
    println!("cargo:rustc-link-lib=dylib=nvrtc");
}
