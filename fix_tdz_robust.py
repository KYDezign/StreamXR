# -*- coding: utf-8 -*-
"""fix_tdz_robust.py — переносит useEffect с provider/model ниже их объявлений, устраняя TDZ."""
import re, shutil, subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'tdz_robust_fix_report.txt'

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Финальное исправление TDZ в App.jsx (robust) ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'tdz_robust_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    
    # 1. Находим и вырезаем проблемный useEffect
    # Ищем const [ollamaModels... за которым следует useEffect, использующий provider и model
    pattern = r'(const \[ollamaModels, setOllamaModels\] = useState\(\[\]\);)\s*(useEffect\(\(\) => \{[\s\S]*?provider !== \'ollama\'[\s\S]*?}, \[provider, ollamaModels\.length\]\);)'
    
    match = re.search(pattern, t)
    if not match:
        rep.append('App.jsx: паттерн useEffect не найден. Возможно, уже исправлено.')
        if 'provider !== \'ollama\'' in t and 'model_routing.json' in t:
            rep.append('Но фрагменты есть. Пришлите строки 1680-1750 из App.jsx.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
        
    decl_ollama = match.group(1)
    ef_block = match.group(2)
    
    # Удаляем его из исходного текста (оставляем только объявление ollamaModels)
    t_new = t.replace(match.group(0), decl_ollama + '\n', 1)
    
    # 2. Находим место для вставки: после объявления const model = ...
    # Используем гибкий regex для поиска объявления model, игнорируя пробелы
    model_pattern = r"(const model = modelList\.some\(\(m\) => m\.id === sel\.model\)\s*\?\s*sel\.model\s*:\s*\(modelList\[0\]\?\.id \|\| ''\);)"
    
    model_match = re.search(model_pattern, t_new)
    if not model_match:
        rep.append('App.jsx: объявление model не найдено.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
        
    insert_idx = model_match.end()
    t_final = t_new[:insert_idx] + '\n\n' + ef_block + t_new[insert_idx:]
    
    APP.write_text(t_final, encoding='utf-8')
    rep.append('App.jsx: useEffect перенесён ниже объявлений provider и model (TDZ устранён)')
    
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