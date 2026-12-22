fn main() {
    let Some(revision) = std::env::args().nth(1) else {
        eprintln!("Укажите SHA-256 реестра прав рабочего профиля");
        std::process::exit(2);
    };
    if let Err(error) = streamxr_lib::apply_profile_editor_access(&revision) {
        eprintln!("{error}");
        std::process::exit(1);
    }
    println!("Рабочий профиль: app-agent может читать и изменять сцены Blender и Unreal.");
}
