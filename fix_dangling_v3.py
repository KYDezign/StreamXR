# -*- coding: utf-8 -*-
"""fix_dangling_v3.py — удаляет висящую строку useEffect в App.jsx по точному совпадению строки."""
import shutil, subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'dangling_fix_v3_report.txt'

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Удаление висящей строки useEffect (v3) ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'dangling_fix_v3_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    lines = t.split('\n')
    new_lines = []
    removed = False
    
    for line in lines:
        stripped = line.strip()
        if not removed and stripped == '}, [provider, ollamaModels.length]);':
            removed = True
            rep.append('App.jsx: висящая строка удалена')
            continue
        new_lines.append(line)
        
    if removed:
        APP.write_text('\n'.join(new_lines), encoding='utf-8')
    else:
        rep.append('App.jsx: висящая строка не найдена. Возможно, уже удалена.')
        if 'provider, ollamaModels.length' in t:
            rep.append('Но фрагмент "provider, ollamaModels.length" в файле есть. Откат.')
            shutil.copy2(bdir / APP.name, APP)
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1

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