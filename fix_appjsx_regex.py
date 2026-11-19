# -*- coding: utf-8 -*-
"""fix_appjsx_regex.py — чинит синтаксис App.jsx с помощью regex, игнорируя пробелы."""
import re, shutil, subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'appjsx_regex_fix_report.txt'

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Исправление синтаксиса App.jsx (regex) ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'appjsx_regex_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    changed = False
    
    # 1. Убираем висящую строку после autoConnectAll (regex, нечувствителен к пробелам)
    pattern1 = r'useEffect\(\(\) => \{ if \(IN_TAURI\) autoConnectAll\(\); \}, \[\]\);\s*\}, \[provider, ollamaModels\.length\]\);'
    if re.search(pattern1, t):
        t = re.sub(pattern1, 'useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);', t)
        rep.append('App.jsx: удалена висящая строка после autoConnectAll')
        changed = True
    else:
        rep.append('App.jsx: висящая строка уже удалена или отсутствует')
        
    # 2. Добавляем пропущенное закрытие useEffect для ollamaModels
    # Ищем .catch(() => {}); за которым сразу (с любыми пробелами/переносами) идет const [ollamaErr
    pattern2 = r'(\.catch\(\(\) => \{\}\);)\s*(const \[ollamaErr, setOllamaErr\] = useState\(\'\'\);)'
    if re.search(pattern2, t):
        t = re.sub(pattern2, r'\1\n}, [provider, ollamaModels.length, model]);\n\n\2', t)
        rep.append('App.jsx: добавлено пропущенное закрытие useEffect для ollamaModels')
        changed = True
    else:
        rep.append('App.jsx: закрытие useEffect для ollamaModels уже на месте')
        
    if changed:
        APP.write_text(t, encoding='utf-8')
    else:
        rep.append('App.jsx: изменений не требуется')

    # Сборка
    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('')
    rep.append('Сборка: python auto_builder.py')
    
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