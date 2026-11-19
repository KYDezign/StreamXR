# -*- coding: utf-8 -*-
"""strip_bom_and_build.py — снимает BOM со всех .py, проверяет контролёр, собирает."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP = {'node_modules', 'target', '.git', '__pycache__', 'venv', '.venv', 'dist', 'build'}
BOM = b'\xef\xbb\xbf'


def strip_bom():
    fixed = []
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for fn in files:
            if not fn.endswith('.py'):
                continue
            p = Path(root) / fn
            try:
                raw = p.read_bytes()
            except Exception:
                continue
            if raw.startswith(BOM):
                p.write_bytes(raw[3:])
                fixed.append(str(p.relative_to(ROOT)))
    return fixed


def run(cmd, timeout=1800, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    rep = ['=== Снятие BOM и сборка ===', '']
    fixed = strip_bom()
    rep.append('BOM снят с файлов: ' + str(len(fixed)))
    for f in fixed[:20]:
        rep.append('  ' + f)
    if len(fixed) > 20:
        rep.append('  ... ещё ' + str(len(fixed) - 20))

    code, out = run([sys.executable, 'verify_python.py'], timeout=900)
    bad = [l.strip() for l in out.splitlines() if l.strip().startswith('E ')]
    verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
    rep += ['', 'Контроль: ' + verdict]
    if bad:
        rep += ['  ' + b for b in bad]
        rep.append('  Остались ошибки E — сборка не запускается. Пришлите их.')
        print('\n'.join(rep))
        return 1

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
    rep.append('\n'.join((out or '').splitlines()[-20:]))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))
    rep += ['', 'После установки: окно откроется без красной строки,',
            'справа появятся кнопки «Просмотр» и «Модели».',
            'В «Модели» — статус и загрузка qwen3:14b и qwen2.5-coder:14b.']
    print('\n'.join(rep))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)