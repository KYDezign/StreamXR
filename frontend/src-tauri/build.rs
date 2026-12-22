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
    {
        let mut rows: Vec<(String, usize)> = Vec::new();
        if let Ok(entries) = std::fs::read_dir("src") {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.extension().and_then(|e| e.to_str()) != Some("rs") { continue; }
                let name = match path.file_stem() { Some(n) => n.to_string_lossy().to_string(), None => continue };
                let lines = std::fs::read_to_string(&path).map(|t| t.lines().count()).unwrap_or(0);
                rows.push((name, lines));
            }
        }
        rows.sort();
        let mut out = String::from("pub const MODULES: &[(&str, usize)] = &[\n");
        for (name, lines) in &rows { out.push_str(&format!("    (\"{}\", {}),\n", name, lines)); }
        out.push_str("];\n");
        let dest = std::path::Path::new(&std::env::var("OUT_DIR").expect("OUT_DIR")).join("inventory.rs");
        std::fs::write(dest, out).expect("inventory write");
        println!("cargo:rerun-if-changed=src");
    }
    tauri_build::build()
}
