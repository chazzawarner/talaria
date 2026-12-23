//! Compiles the vendored Basilisk sources and our shim.

use std::path::{Path, PathBuf};

fn main() {
    for path in ["cpp", "vendor"] {
        println!("cargo::rerun-if-changed={path}");
    }
    let source = Path::new("vendor/basilisk/src");
    let list = std::fs::read_to_string("vendor/sources.txt").expect("vendor/sources.txt");
    let files: Vec<PathBuf> = list
        .lines()
        .map(|line| line.split('#').next().unwrap().trim())
        .filter(|line| !line.is_empty())
        .map(|line| source.join(line))
        .collect();
    let (c, cpp): (Vec<_>, Vec<_>) = files
        .into_iter()
        .partition(|f| f.extension().is_some_and(|e| e == "c"));
    cc::Build::new()
        .files(c)
        .include(source)
        .warnings(false)
        .compile("basilisk_c");
    cc::Build::new()
        .cpp(true)
        .std("c++20")
        // Debug builds of Eigen are too slow to be useful.
        .opt_level(2)
        .files(cpp)
        .file("cpp/shim.cpp")
        .include(source)
        .include("vendor/eigen")
        .warnings(false)
        .compile("basilisk_cpp");
    // C archive again, after the C++ one that needs it: GNU ld resolves left to right.
    println!("cargo::rustc-link-lib=static=basilisk_c");
}
