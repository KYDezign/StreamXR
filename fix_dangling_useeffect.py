# -*- coding: utf-8 -*-
"""fix_dangling_useeffect.py — удаляет висящую строку useEffect в App.jsx."""
import shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'dangling_fix_report.txt'


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Удаление висящей строки useEffect ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'dangling_fix_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    
    # Ищем паттерн: useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);\n}, [provider, ollamaModels.length]);
    # Это висящий хвост от предыдущего эффекта
    bad_pattern = "useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);\n}, [provider, ollamaModels.length]);"
    good_pattern = "useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);"
    
    if bad_pattern in t:
        t = t.replace(bad_pattern, good_pattern, 1)
        APP.write_text(t, encoding='utf-8')
        rep.append('App.jsx: висящая строка }, [provider, ollamaModels.length]); удалена')
    else:
        rep.append('App.jsx: паттерн не найден (уже исправлено или другой формат)')
    
    # Собираем
    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('')
    rep.append('Сборка: python auto_builder.py')
    
    import os
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-25:]))
    
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))
    
    rep += ['', 'После установки окно должно открыться без красной строки.']
    
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)