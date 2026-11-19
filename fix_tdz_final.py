# -*- coding: utf-8 -*-
"""fix_tdz_final.py — переносит useEffect с provider/model ниже их объявлений, устраняя TDZ."""
import shutil, subprocess, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'tdz_final_fix_report.txt'

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Финальное исправление TDZ в App.jsx ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'tdz_final_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    
    # 1. Находим и вырезаем проблемный useEffect
    start_marker = "const [ollamaModels, setOllamaModels] = useState([]);"
    end_marker = "}, [provider, ollamaModels.length]);"
    
    start_idx = t.find(start_marker)
    if start_idx == -1:
        rep.append('App.jsx: маркер ollamaModels не найден.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
        
    use_effect_start = t.find("useEffect(() => {", start_idx)
    if use_effect_start == -1:
        rep.append('App.jsx: useEffect не найден после ollamaModels.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
        
    end_idx = t.find(end_marker, use_effect_start)
    if end_idx == -1:
        rep.append('App.jsx: маркер конца useEffect не найден.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
        
    # Извлекаем блок useEffect (включая end_marker)
    use_effect_end = end_idx + len(end_marker)
    ef_block = t[use_effect_start:use_effect_end]
    
    # Удаляем его из исходного текста
    t_new = t[:use_effect_start] + t[use_effect_end:]
    
    # 2. Находим место для вставки: после объявления const model = ...
    model_marker = "const model = modelList.some((m) => m.id === sel.model) ? sel.model : (modelList[0]?.id || '');"
    insert_idx = t_new.find(model_marker)
    
    if insert_idx == -1:
        rep.append('App.jsx: маркер объявления model не найден.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
        
    # Вставляем после конца строки с model_marker
    insert_idx += len(model_marker)
    t_final = t_new[:insert_idx] + "\n\n" + ef_block + t_new[insert_idx:]
    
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