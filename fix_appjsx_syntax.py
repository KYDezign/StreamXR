# -*- coding: utf-8 -*-
"""fix_appjsx_syntax.py — чинит два дефекта синтаксиса в App.jsx."""
import shutil, subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'appjsx_syntax_fix_report.txt'

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Исправление синтаксиса App.jsx ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'appjsx_syntax_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    
    # 1. Убираем висящую строку после autoConnectAll
    old1 = "useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);\n}, [provider, ollamaModels.length]);"
    new1 = "useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);"
    if old1 in t:
        t = t.replace(old1, new1, 1)
        rep.append('App.jsx: удалена висящая строка после autoConnectAll')
    else:
        rep.append('App.jsx: висящая строка уже удалена или отсутствует')
        
    # 2. Добавляем пропущенное закрытие useEffect для ollamaModels
    old2 = ".catch(() => {});\nconst [ollamaErr, setOllamaErr] = useState('');"
    new2 = ".catch(() => {});\n}, [provider, ollamaModels.length, model]);\n\nconst [ollamaErr, setOllamaErr] = useState('');"
    if old2 in t:
        t = t.replace(old2, new2, 1)
        rep.append('App.jsx: добавлено пропущенное закрытие useEffect для ollamaModels')
    else:
        rep.append('App.jsx: закрытие useEffect для ollamaModels уже на месте')
        
    APP.write_text(t, encoding='utf-8')
    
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