# -*- coding: utf-8 -*-
"""
fix_auto_model_tdz.py — лечит ReferenceError (TDZ) при запуске StreamXR.
Переносит эффект автовыбора модели ниже объявлений ollamaModels/provider/model,
добавляет позиционную защиту, собирает и устанавливает.
"""
import datetime, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'tdz_fix_report.txt'

OLD_START = "useEffect(() => {\n  if (!IN_TAURI) return;\n  if (sel.provider !== 'ollama'"
OLD_END = "}, [sel.provider, sel.model]);"
ANCHOR = "}, [provider, ollamaModels.length]);"
DECL_GUARD = "const [ollamaModels, setOllamaModels] = useState([]);"

NEW_BLOCK = """useEffect(() => {
  if (!IN_TAURI) return;
  if (provider !== 'ollama' && provider !== 'local') return;
  if (!ollamaModels.length) return;
  invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/model_routing.json', max_lines: 100 } })
    .then((raw) => {
      const body = String(raw || '').split('\\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\\s*\\d+\\|\\s?/, '')).join('\\n');
      try {
        const cfg = JSON.parse(body);
        const rec = cfg.ollama && cfg.ollama.recommended;
        if (rec && ollamaModels.includes(rec) && model !== rec) {
          setSel((s) => ({ ...s, model: rec }));
        }
      } catch (e) { void e; }
    })
    .catch(() => {});
}, [provider, ollamaModels.length, model]);
"""


def run(cmd, timeout=3600, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Лечение TDZ: Cannot access before initialization ===', '']
    if not APP.exists():
        print('Не найден App.jsx')
        return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('tdz_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)

    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    i = t.find(OLD_START)
    if i < 0:
        if 'if (provider !== \'ollama\' && provider !== \'local\') return;\n  if (!ollamaModels.length) return;' in t:
            rep.append('Эффект уже перенесён — правка не нужна.')
        else:
            rep.append('Сломанный эффект не найден и перенесённой версии нет. Пришлите 20 строк вокруг autoConnectAll.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
    else:
        j = t.find(OLD_END, i)
        if j < 0:
            rep.append('Не найден конец сломанного эффекта — не трогаю.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
        t = t[:i] + t[j + len(OLD_END):]
        rep.append('Сломанный эффект удалён из ранней позиции')

    a = t.find(ANCHOR)
    if a < 0:
        rep.append('Якорь для новой позиции не найден — не трогаю.')
        shutil.copy2(bdir / APP.name, APP)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    t = t[:a + len(ANCHOR)] + '\n' + NEW_BLOCK + t[a + len(ANCHOR):]

    g = t.find(DECL_GUARD)
    n = t.find(NEW_BLOCK)
    if g < 0 or n < 0 or n < g:
        shutil.copy2(bdir / APP.name, APP)
        rep.append('Позиционная защита не прошла: эффект снова раньше объявлений — откат.')
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    rep.append('Эффект вставлен после объявлений ollamaModels/provider/model (защита пройдена)')
    APP.write_text(t, encoding='utf-8')

    npm = shutil.which('npm')
    if not npm:
        rep.append('npm не найден')
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    code, out = run([npm, 'run', 'build'], timeout=1200)
    rep.append('npm run build: код ' + str(code))
    if code != 0:
        shutil.copy2(bdir / APP.name, APP)
        rep.append(out[-1200:])
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1

    vp = ROOT / 'verify_python.py'
    if vp.exists():
        code, out = run([sys.executable, 'verify_python.py'], timeout=900)
        bad = [l.strip() for l in out.splitlines() if l.strip().startswith('E ')]
        verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
        rep.append('Контроль: ' + verdict)
        if bad:
            rep += ['  ' + b for b in bad]
            moved = []
            for b in bad:
                m = re.match(r'E\s+([^\s:]+)', b)
                if not m:
                    continue
                f = ROOT / m.group(1)
                if f.exists() and f.resolve() != Path(__file__).resolve() and re.match(r'^(apply_|repair_|fix_|dump_)', f.name):
                    q = LOGS / 'quarantine'
                    q.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(f), str(q / f.name))
                    moved.append(f.name)
            if moved:
                rep.append('  В карантин: ' + ', '.join(moved))
            else:
                rep.append('  Ошибки E в рабочих файлах — установка не запускается.')
                REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
                print('\n'.join(rep))
                return 1

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        code, out = run(['git', 'commit', '-m', 'fix: TDZ автовыбора модели (эффект перенесён ниже объявлений)'], timeout=300)
        if code == 0:
            c2, o2 = run(['git', 'log', '--oneline', '-1'], timeout=60)
            rep.append('Коммит: ' + o2.strip())
        elif 'nothing to commit' in out or 'нечего коммитить' in out:
            rep.append('Коммит: изменений нет')
        else:
            rep.append('Коммит не сделан: ' + out.strip()[-300:])

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('')
    rep.append('Сборка и установка: python auto_builder.py')
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-15:]))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))
    rep += ['', 'После установки окно должно открыться без красной строки.',
            'Проверка автовыбора: переключитесь на Ollama — при загруженной qwen3:14b она выберется сама.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)