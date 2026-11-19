# -*- coding: utf-8 -*-
"""fix_tdz_exact.py — точечная замена сломанного useEffect в App.jsx."""
import shutil, subprocess, sys, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'tdz_exact_fix_report.txt'

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Финальное исправление TDZ в App.jsx (точная замена) ===', '']
    
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    
    bdir = LOGS / 'tdz_exact_backup'
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    
    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    
    broken_block = """const [ollamaModels, setOllamaModels] = useState([]);
useEffect(() => {
if (!IN_TAURI || provider !== 'ollama') return;
invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/model_routing.json', max_lines: 100 } })
.then((raw) => {
const body = String(raw || '').split('\\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\\s*\\d+\\|\\s?/, '')).join('\\n');
const cfg = JSON.parse(body);
const rec = cfg.ollama && cfg.ollama.recommended;
if (rec && ollamaModels.includes(rec) && model !== rec) {
setSel((s) => ({ ...s, model: rec }));
}
})
.catch(() => {});"""

    fixed_ollama_decl = "const [ollamaModels, setOllamaModels] = useState([]);"

    fixed_useeffect = """
useEffect(() => {
  if (!IN_TAURI || provider !== 'ollama') return;
  invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/model_routing.json', max_lines: 100 } })
    .then((raw) => {
      const body = String(raw || '').split('\\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\\s*\\d+\\|\\s?/, '')).join('\\n');
      const cfg = JSON.parse(body);
      const rec = cfg.ollama && cfg.ollama.recommended;
      if (rec && ollamaModels.includes(rec) && model !== rec) {
        setSel((s) => ({ ...s, model: rec }));
      }
    })
    .catch(() => {});
}, [provider, ollamaModels.length, model]);
"""

    target_insert = "const model = modelList.some((m) => m.id === sel.model) ? sel.model : (modelList[0]?.id || '');"

    if broken_block in t:
        t = t.replace(broken_block, fixed_ollama_decl, 1)
        rep.append('App.jsx: сломанный useEffect удалён')
    else:
        # Fallback: try to find it with regex if exact string fails due to whitespace
        pattern = r'const \[ollamaModels, setOllamaModels\] = useState\(\[\]\);\s*useEffect\(\(\) => \{[\s\S]*?\.catch\(\(\) => \{\}\);'
        if re.search(pattern, t):
            t = re.sub(pattern, fixed_ollama_decl, t, count=1)
            rep.append('App.jsx: сломанный useEffect удалён (через regex)')
        else:
            rep.append('App.jsx: сломанный блок не найден (возможно, уже исправлен)')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1

    if target_insert in t:
        t = t.replace(target_insert, target_insert + fixed_useeffect, 1)
        rep.append('App.jsx: корректный useEffect вставлен после объявления model')
    else:
        rep.append('App.jsx: точка вставки (объявление model) не найдена')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1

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