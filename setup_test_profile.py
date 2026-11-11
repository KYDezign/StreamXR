# -*- coding: utf-8 -*-
r"""Тестовый профиль StreamXR: тестовые запуски не трогают настройки установленного приложения.

Установленное приложение и тестовые запуски (exe из target\release, tauri dev) делят одни и те же:
ключи в хранилище Windows, папку данных (журнал, доступ к папкам) и данные окна (чаты, проекты).
Скрипт добавляет в Rust-код переключение на отдельный профиль и создаёт run_test.ps1 / run_test.bat.
В обычном запуске (без переменных окружения) приложение работает как раньше.

Запуск из D:\XR\StreamXR:   python setup_test_profile.py
Потом пересоберите: python auto_builder.py (приложение перед этим закройте).
Дальше тесты запускайте через run_test.bat, а установщик ставьте как обычно."""
import re, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "frontend" / "src-tauri" / "src"
LIB = SRC / "lib.rs"
FILES = SRC / "files.rs"

HELPERS = '''// Тестовый профиль: запуск с переменными STREAMXR_PROFILE и STREAMXR_DATA_DIR использует
// отдельные ключи и папку данных, чтобы тесты не сбивали настройки установленного приложения.
fn profile_suffix() -> String {
    std::env::var("STREAMXR_PROFILE").unwrap_or_default()
}

fn keyring_service() -> String {
    format!("{}{}", KEYRING_SERVICE, profile_suffix())
}

fn data_dir_override() -> Option<std::path::PathBuf> {
    std::env::var("STREAMXR_DATA_DIR")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(std::path::PathBuf::from)
}

'''

SETUP = '''        .setup(|app| {
            // В тестовом профиле окно подписано, чтобы не путать с установленным приложением.
            if !profile_suffix().is_empty() {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.set_title("StreamXR (тест)");
                }
            }
            Ok(())
        })
'''

PS1 = r'''# Запуск StreamXR в тестовом профиле: отдельные ключи, журнал, доступ к папкам и данные окна.
# Установленное приложение при этом не затрагивается.
#   .\run_test.ps1            запустить собранный exe (frontend\src-tauri\target\release\streamxr.exe)
#   .\run_test.ps1 -Dev       запустить tauri dev
#   .\run_test.ps1 -Reset     сначала стереть тестовый профиль (ключи нужно будет ввести заново)
param([switch]$Dev, [switch]$Reset, [string]$Exe)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$profileDir = Join-Path $root '.test-profile'

if ($Reset) {
    if (Test-Path $profileDir) { Remove-Item -Recurse -Force $profileDir }
    cmdkey /delete:"gigachat.StreamXR-test" 2>$null | Out-Null
    cmdkey /delete:"routerapi.StreamXR-test" 2>$null | Out-Null
    Write-Host 'Тестовый профиль сброшен.'
}

$data = Join-Path $profileDir 'data'
$web = Join-Path $profileDir 'webview'
New-Item -ItemType Directory -Force -Path $data, $web | Out-Null

# Переменные действуют только в этом окне PowerShell и у запущенного из него приложения.
$env:STREAMXR_PROFILE = '-test'
$env:STREAMXR_DATA_DIR = $data
$env:WEBVIEW2_USER_DATA_FOLDER = $web

Write-Host "Тестовый профиль: $profileDir"
if ($Dev) {
    Set-Location (Join-Path $root 'frontend')
    npm run tauri -- dev
} else {
    if (-not $Exe) { $Exe = Join-Path $root 'frontend\src-tauri\target\release\streamxr.exe' }
    if (-not (Test-Path $Exe)) {
        Write-Host "Не найден $Exe. Сначала соберите приложение: python auto_builder.py"
        exit 1
    }
    Start-Process -FilePath $Exe
}
'''

BAT = '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_test.ps1" %*\r\n'


def read(p):
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def write(p, text, crlf):
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def patch_lib(stamp):
    text, crlf = read(LIB)
    if "fn keyring_service" in text:
        print("lib.rs: уже исправлен.")
        return
    if "KEYRING_SERVICE" not in text:
        sys.exit("lib.rs: не найден KEYRING_SERVICE, файл сильно изменён. Пришлите мне lib.rs.")
    # 1. вспомогательные функции перед fn entry()
    m = re.search(r"^fn entry\(\)", text, re.M)
    if not m:
        sys.exit("lib.rs: не найдена fn entry(). Пришлите мне lib.rs.")
    text = text[:m.start()] + HELPERS + text[m.start():]
    # 2. ключи: отдельное хранилище для тестового профиля
    text, n = re.subn(r"keyring::Entry::new\(\s*KEYRING_SERVICE\s*,", "keyring::Entry::new(&keyring_service(),", text)
    if n == 0:
        sys.exit("lib.rs: не найдены вызовы keyring::Entry::new. Пришлите мне lib.rs.")
    # 3. папка журнала
    jm = re.search(r"fn journal_path\([^)]*\)\s*->\s*Result<[^{]*\{", text)
    if not jm:
        sys.exit("lib.rs: не найдена fn journal_path. Пришлите мне lib.rs.")
    inject = ('\n    if let Some(d) = data_dir_override() {\n'
              '        std::fs::create_dir_all(&d).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;\n'
              '        return Ok(d.join("journal.jsonl"));\n    }')
    text = text[:jm.end()] + inject + text[jm.end():]
    # 4. подпись окна
    if ".setup(" in text:
        print("lib.rs: уже есть .setup(...), подпись окна не добавляю (не критично).")
    else:
        mm = re.search(r"\.manage\(TokenCache::default\(\)\)\n", text)
        if mm:
            text = text[:mm.end()] + SETUP + text[mm.end():]
        else:
            print("lib.rs: не найден .manage(TokenCache::default()), подпись окна не добавляю (не критично).")
    shutil.copy2(LIB, LIB.with_name(f"lib.rs.bak_{stamp}"))
    write(LIB, text, crlf)
    print(f"lib.rs: исправлен (ключей переключено: {n}).")
    others = [i + 1 for i, l in enumerate(text.splitlines()) if "app_data_dir()" in l]
    if len(others) > 1:
        print(f"lib.rs: другие обращения к app_data_dir() в строках {others}: они не переключены на тестовый профиль.")


def patch_files(stamp):
    if not FILES.exists():
        print("files.rs: не найден, пропускаю.")
        return
    text, crlf = read(FILES)
    if "data_dir_override" in text:
        print("files.rs: уже исправлен.")
        return
    m = re.search(r"fn data_dir\(app: &AppHandle\)\s*->\s*Result<PathBuf, String>\s*\{", text)
    if not m:
        print("files.rs: не найдена fn data_dir. Доступ к папкам останется общим. Пришлите мне files.rs.")
        return
    inject = ('\n    if let Some(d) = crate::data_dir_override() {\n'
              '        fs::create_dir_all(&d).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;\n'
              '        return Ok(d);\n    }')
    text = text[:m.end()] + inject + text[m.end():]
    shutil.copy2(FILES, FILES.with_name(f"files.rs.bak_{stamp}"))
    write(FILES, text, crlf)
    print("files.rs: исправлен.")


def main():
    if not LIB.exists():
        sys.exit(f"Не найден {LIB}. Запускайте скрипт из D:\\XR\\StreamXR.")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    patch_lib(stamp)
    patch_files(stamp)
    (ROOT / "run_test.ps1").write_bytes(("\ufeff" + PS1.replace("\n", "\r\n")).encode("utf-8"))
    (ROOT / "run_test.bat").write_bytes(BAT.encode("utf-8"))
    gi = ROOT / ".gitignore"
    have = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    if ".test-profile/" not in have:
        with open(gi, "a", encoding="utf-8") as f:
            f.write(("\n" if have and have[-1] else "") + ".test-profile/\n")
    print("Созданы run_test.ps1 и run_test.bat. Тестовый профиль хранится в .test-profile (в git не попадает).")
    print("Теперь закройте StreamXR и запустите: python auto_builder.py")


if __name__ == "__main__":
    main()
