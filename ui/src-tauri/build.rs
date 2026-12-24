fn main() {
    // The icon is built into the program, so a new one needs a new build.
    println!("cargo:rerun-if-changed=icons/icon.png");
    tauri_build::build()
}
