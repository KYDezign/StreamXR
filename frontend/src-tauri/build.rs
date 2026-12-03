use std::process::Command;

fn main() {
    let script = "../../scripts/stream_release.py";
    println!("cargo:rerun-if-changed={script}");
    println!("cargo:rerun-if-changed=../../scripts/stream_ds.py");
    println!("cargo:rerun-if-env-changed=PYTHON");
    let python = std::env::var_os("PYTHON").unwrap_or_else(|| {
        if cfg!(windows) { "python".into() } else { "python3".into() }
    });
    let mut command = Command::new(python);
    command.args([script, "native"]);
    if std::env::var_os("CARGO_FEATURE_CUSTOM_PROTOCOL").is_some()
        || std::env::var("PROFILE").as_deref() == Ok("release") {
        command.arg("--release");
    }
    let status = command.status().expect("Для проверки ресурсов StreamXR требуется Python 3.11+");
    assert!(status.success(), "Проверка ресурсов и сборки Stream DS не пройдена");
    tauri_build::build()
}
