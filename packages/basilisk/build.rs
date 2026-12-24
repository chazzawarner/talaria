//! Compiles the vendored Basilisk sources and our shims, and links MuJoCo.

use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};

const MUJOCO_VERSION: &str = "3.17.0"; // the one Basilisk pins

/// The `mujoco` Python package, which carries both headers and library.
fn mujoco() -> PathBuf {
    println!("cargo::rerun-if-env-changed=MUJOCO_DIR");
    println!("cargo::rerun-if-env-changed=PYO3_PYTHON");
    if let Some(dir) = env::var_os("MUJOCO_DIR") {
        return dir.into();
    }
    let python = env::var("PYO3_PYTHON").unwrap_or_else(|_| "../../.venv/bin/python".into());
    let find =
        "import importlib.util as u; print(u.find_spec('mujoco').submodule_search_locations[0])";
    let out = Command::new(&python).args(["-c", find]).output();
    match out {
        Ok(out) if out.status.success() => String::from_utf8(out.stdout).unwrap().trim().into(),
        _ => panic!("no mujoco package in {python}: run `uv sync`, or set MUJOCO_DIR"),
    }
}

fn link_mujoco(package: &Path) {
    let mac = env::var("CARGO_CFG_TARGET_OS").unwrap() == "macos";
    let file = if mac {
        format!("libmujoco.{MUJOCO_VERSION}.dylib")
    } else {
        format!("libmujoco.so.{MUJOCO_VERSION}")
    };
    let library = package.join(&file);
    assert!(
        library.exists(),
        "{} is not MuJoCo {MUJOCO_VERSION}",
        package.display()
    );
    // These two reach crates that depend on this one; a search path for running does not.
    println!("cargo::rustc-link-search=native={}", package.display());
    if mac {
        println!("cargo::rustc-link-lib=dylib=mujoco.{MUJOCO_VERSION}");
    } else {
        println!("cargo::rustc-link-lib=dylib:+verbatim={file}");
    }
    // For our own tests. Python loads the library before this one, so needs no search path.
    let search = if mac {
        // The library calls itself by a path inside a framework, so give it one.
        let out = PathBuf::from(env::var("OUT_DIR").unwrap());
        let home = out.join("mujoco.framework/Versions/A");
        fs::create_dir_all(&home).unwrap();
        fs::copy(&library, home.join(&file)).unwrap();
        out
    } else {
        package.to_path_buf()
    };
    println!(
        "cargo::rustc-link-arg-tests=-Wl,-rpath,{}",
        search.display()
    );
}

fn main() {
    for path in ["cpp", "vendor"] {
        println!("cargo::rerun-if-changed={path}");
    }
    let mujoco = mujoco();
    let source = Path::new("vendor/basilisk/src");
    let list = fs::read_to_string("vendor/sources.txt").expect("vendor/sources.txt");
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
        .files(["cpp/craft.cpp", "cpp/scene.cpp"])
        .include(source)
        .include("vendor/eigen")
        .include(mujoco.join("include"))
        .warnings(false)
        .compile("basilisk_cpp");
    // C archive again, after the C++ one that needs it: GNU ld resolves left to right.
    println!("cargo::rustc-link-lib=static=basilisk_c");
    link_mujoco(&mujoco);
}
