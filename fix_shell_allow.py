# -*- coding: utf-8 -*-
"""
fix_shell_allow.py — чинит длину SHELL_ALLOW после добавления programs.py, коммитит и собирает.
"""
import datetime, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIB = ROOT / 'frontend' / 'src-tauri' / 'src' / 'lib.rs'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'shell_allow_fix.txt'


def run(cmd, timeout=3600, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Починка SHELL_ALLOW ===', '']
    if not LIB.exists():
        print('Не найден lib.rs')
        return 1
    t = LIB.read_text(encoding='utf-8-sig', errors='replace')
    m = re.search(r'const\s+SHELL_ALLOW\s*:\s*\[&str;\s*(\d+)\s*\]\s*=\s*\[', t)
    if not m:
        rep.append('Объявление SHELL_ALLOW с фиксированной длиной не найдено — править нечего.')
    else:
        start = m.end() - 1
        end = t.find('];', start)
        if end < 0:
            rep.append('Не найден конец массива SHELL_ALLOW — не трогаю.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
        block = t[start:end + 2]
        items = re.findall(r'"[^"]*"', block)
        n = len(items)
        declared = int(m.group(1))
        rep.append('Объявлено: ' + str(declared) + ', фактических элементов: ' + str(n))
        rep.append('Элементы: ' + ', '.join(x.strip(chr(34)) for x in items))
        if declared != n:
            shutil.copy2(LIB, LOGS / 'lib.rs.before_shell_allow')
            t = t[:m.start(1)] + str(n) + t[m.end(1):]
            LIB.write_text(t, encoding='utf-8')
            rep.append('Длина исправлена: ' + str(declared) + ' -> ' + str(n))
        else:
            rep.append('Длина уже верна.')

    # контроль Python
    vp = ROOT / 'verify_python.py'
    if vp.exists():
        code, out = run([sys.executable, 'verify_python.py'], timeout=900)
        bad = [l.strip() for l in out.splitlines() if l.strip().startswith('E ')]
        verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
        rep += ['', 'Контроль: ' + verdict]
        if bad:
            rep += ['  ' + b for b in bad]
            rep.append('Ошибки E есть — сборка не запускается.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1

    # коммит
    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        code, out = run(['git', 'commit', '-m', 'fix: длина SHELL_ALLOW по числу элементов (programs.py)'], timeout=300)
        if code == 0:
            c2, o2 = run(['git', 'log', '--oneline', '-1'], timeout=60)
            rep.append('Коммит: ' + o2.strip())
        elif 'nothing to commit' in out or 'нечего коммитить' in out:
            rep.append('Коммит: изменений нет')
        else:
            rep.append('Коммит не сделан: ' + out.strip()[-300:])

    # сборка
    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep += ['', 'Сборка: python auto_builder.py']
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    p = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                         text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = p.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(p.returncode))
    rep.append('\n'.join((out or '').splitlines()[-30:]))

    def ver(pth):
        try:
            if pth.suffix == '.json':
                return json.loads(pth.read_text(encoding='utf-8-sig')).get('version', '')
            for line in pth.read_text(encoding='utf-8-sig').splitlines():
                if line.strip().startswith('version'):
                    return line.split('=', 1)[1].strip().strip(chr(34))
        except Exception:
            pass
        return ''

    s = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep += ['', 'Версия tauri.conf.json: ' + ver(ROOT / 'frontend' / 'src-tauri' / 'tauri.conf.json'),
            'Последний установщик: ' + (s[-1].name if s else 'нет')]
    run([sys.executable, 'stream_status.py'], timeout=600)
    if p.returncode == 0:
        rep += ['', 'Сборка прошла. Установите через раздел Обновление в окне или запуском setup.exe,',
                'затем сверьте номер версии в окне с tauri.conf.json.']
    else:
        rep += ['', 'Сборка не прошла. Пришлите хвост лога выше — добью по фактической ошибке.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return p.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)