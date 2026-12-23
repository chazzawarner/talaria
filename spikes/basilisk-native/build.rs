//! Compiles unmodified Basilisk sources plus shim.cpp.
//! With the `contact` feature, also its MuJoCo layer: MUJOCO_DIR holds include/mujoco and lib.
//! BASILISK_DIR: a checkout of AVSLab/basilisk (tried: afdd5e7). EIGEN_DIR: Eigen 5.0.1 headers.

use std::{env, fs, path::PathBuf};

const CPP: &[&str] = &[
    "simulation/dynamics/spacecraft/spacecraft.cpp",
    "simulation/dynamics/FuelTank/fuelTank.cpp",
    "simulation/dynamics/extForceTorque/extForceTorque.cpp",
    "architecture/_GeneralModuleFiles/sys_model.cpp",
    "architecture/utilities/bskLogging.cpp",
    "architecture/utilities/avsEigenSupport.cpp",
];
const CPP_DIRS: &[&str] = &[
    "simulation/dynamics/_GeneralModuleFiles",
    "architecture/utilities/moduleIdGenerator",
    "simulation/dynamics/Thrusters/thrusterDynamicEffector",
    "simulation/dynamics/Thrusters/thrusterStateEffector",
];
const MUJOCO_CPP: &[&str] = &[
    "MJActuator.cpp",
    "MJBody.cpp",
    "MJEquality.cpp",
    "MJFwdKinematics.cpp",
    "MJJoint.cpp",
    "MJQuaternionStatePolicy.cpp",
    "MJScene.cpp",
    "MJSite.cpp",
    "MJSpec.cpp",
    "MJUtils.cpp",
];
const C: &[&str] = &[
    "architecture/utilities/rigidBodyKinematics.c",
    "architecture/utilities/linearAlgebra.c",
];

fn main() {
    println!("cargo::rerun-if-changed=shim.cpp");
    println!("cargo::rerun-if-env-changed=BASILISK_DIR");
    println!("cargo::rerun-if-env-changed=EIGEN_DIR");
    let dir = |name| PathBuf::from(env::var(name).unwrap_or_else(|_| panic!("set {name}")));
    let (source, eigen) = (dir("BASILISK_DIR").join("src"), dir("EIGEN_DIR"));

    let mut files: Vec<PathBuf> = CPP.iter().map(|f| source.join(f)).collect();
    for sub in CPP_DIRS {
        let entries = fs::read_dir(source.join(sub)).expect("Basilisk layout has changed");
        files.extend(
            entries
                .map(|e| e.unwrap().path())
                .filter(|p| p.extension() == Some("cpp".as_ref())),
        );
    }
    let mujoco = env::var_os("CARGO_FEATURE_CONTACT").map(|_| dir("MUJOCO_DIR"));
    if mujoco.is_some() {
        let layer = source.join("simulation/mujocoDynamics/_GeneralModuleFiles");
        for name in MUJOCO_CPP {
            files.push(layer.join(name));
        }
        files.push(source.join("architecture/_GeneralModuleFiles/sys_model_task.cpp"));
        files.push("contact_shim.cpp".into());
        println!("cargo::rerun-if-changed=contact_shim.cpp");
        println!("cargo::rerun-if-env-changed=MUJOCO_DIR");
    }
    files.sort();
    cc::Build::new()
        .files(C.iter().map(|f| source.join(f)))
        .include(&source)
        .warnings(false)
        .compile("basilisk_c");
    let mut cpp = cc::Build::new();
    cpp.cpp(true)
        .std("c++20")
        .files(files)
        .file("shim.cpp")
        .include(&source)
        .include(&eigen)
        .warnings(false);
    if let Some(mujoco) = &mujoco {
        cpp.include(mujoco.join("include"));
    }
    cpp.compile("basilisk_cpp");
    // C archive again, after the C++ one that needs it: GNU ld resolves left to right.
    println!("cargo::rustc-link-lib=static=basilisk_c");
    if let Some(mujoco) = mujoco {
        let lib = mujoco.join("lib");
        println!("cargo::rustc-link-search=native={}", lib.display());
        println!("cargo::rustc-link-lib=dylib=mujoco");
        println!("cargo::rustc-link-arg=-Wl,-rpath,{}", lib.display());
    }
}
