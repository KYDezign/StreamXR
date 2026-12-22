use std::fs;
use std::io;
use std::path::Path;

fn is_directory(path: &Path) -> io::Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(metadata) => {
            #[cfg(windows)]
            {
                use std::os::windows::fs::MetadataExt;
                if metadata.file_attributes() & 0x400 != 0 {
                    return Err(io::Error::other("a data directory is a reparse point"));
                }
            }
            if !metadata.is_dir() || metadata.file_type().is_symlink() {
                return Err(io::Error::other("a data path is not a plain directory"));
            }
            Ok(true)
        }
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(error) => Err(error),
    }
}

fn relocate_directory(source: &Path, destination: &Path) -> io::Result<()> {
    let source_exists = is_directory(source)?;
    if is_directory(destination)? {
        if source_exists && fs::read_dir(source)?.next().is_some() {
            return Err(io::Error::new(io::ErrorKind::AlreadyExists, "both data directories exist"));
        }
        return Ok(());
    }
    if source_exists {
        for attempt in 0..=8 {
            match fs::rename(source, destination) {
                Ok(()) => return Ok(()),
                Err(error) if attempt < 8 && matches!(error.kind(), io::ErrorKind::PermissionDenied) => {
                    std::thread::sleep(std::time::Duration::from_millis(250));
                }
                Err(error) => return Err(error),
            }
        }
    }
    fs::create_dir(destination)
}

#[cfg(windows)]
pub fn configure(context: &mut tauri::Context<tauri::Wry>) {
    use std::path::PathBuf;
    use tauri::utils::config::{AppDirectoriesOverride, AppDirectoryOverrides};

    if !crate::current_user_install() {
        return;
    }
    let (Some(local), Some(roaming)) = (std::env::var_os("LOCALAPPDATA"), std::env::var_os("APPDATA")) else {
        return;
    };
    let local = PathBuf::from(local);
    let identifier = &context.config().identifier;
    let home = local.join("Programs").join("StreamXR").join("data");
    let initialize_home = || {
        if !is_directory(&home)? { fs::create_dir(&home)?; }
        Ok::<_, io::Error>(())
    };
    if let Err(error) = initialize_home() {
        eprintln!("StreamXR: cannot open installed data directory: {error}");
        return;
    }

    if let Err(error) = fs::create_dir_all(home.join("updates")) {
        eprintln!("StreamXR: cannot initialize updates directory: {error}");
    }
    let profile = home.join("profile");
    let mut directories = AppDirectoryOverrides::default();
    match relocate_directory(&PathBuf::from(roaming).join(identifier), &profile) {
        Ok(()) => { directories.config = Some(profile.clone()); directories.data = Some(profile); }
        Err(error) if error.kind() == io::ErrorKind::AlreadyExists => {
            // Keep the active migrated profile; an older executable may have created a second one.
            directories.config = Some(profile.clone());
            directories.data = Some(profile);
            eprintln!("StreamXR: an additional legacy profile requires inspection.");
        }
        Err(error) => eprintln!("StreamXR: keeping the original profile: {error}"),
    }
    let webview = home.join("webview");
    let migrate_webview = || {
        if !is_directory(&webview)? { fs::create_dir(&webview)?; }
        relocate_directory(&local.join(identifier).join("EBWebView"), &webview.join("EBWebView"))
    };
    match migrate_webview() {
        Ok(()) => directories.local_data = Some(webview),
        Err(error) if error.kind() == io::ErrorKind::AlreadyExists => {
            directories.local_data = Some(webview);
            eprintln!("StreamXR: an additional legacy WebView profile requires inspection.");
        }
        Err(error) => eprintln!("StreamXR: keeping the original WebView profile: {error}"),
    }
    directories.cache = Some(home.join("cache"));
    directories.log = Some(home.join("logs"));
    context.config_mut().app.app_directories_override = Some(AppDirectoriesOverride::Directories(directories));
}
