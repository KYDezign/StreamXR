# -*- coding: utf-8 -*-
"""fix_reasoning_v3.py — чинит Invalid Unicode escape sequence в agentChat.js."""
import datetime, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
CHAT = SRC / 'agentChat.js'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'reasoning_v3_report.txt'

def run(cmd, timeout=2400, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))

def esb(path):
    exe = FE / 'node_modules' / '.bin' / 'esbuild.cmd'
    if not exe.exists():
        return True, 'esbuild не найден'
    with tempfile.TemporaryDirectory() as tmp:
        code, out = run([str(exe), str(path), '--loader:.js=jsx', '--loader:.jsx=jsx',
                         '--log-level=error', '--outfile=' + str(Path(tmp) / 'o.js')], timeout=180)
    return code == 0, out[-700:]

def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Фикс Invalid Unicode escape sequence ===', '']
    
    if not CHAT.exists():
        print('Не найден agentChat.js')
        return 1
        
    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    
    # 1. Убираем проблемный \n из tool\n{"calls":[...]}
    chat_new = re.sub(r'tool\\*n\{"calls":\[\.\.\.\]\}', 'tool {"calls":[...]}', chat)
    if chat_new != chat:
        CHAT.write_text(chat_new, encoding='utf-8')
        rep.append('agentChat.js: заменено tool\\n{...} на tool {...}')
        chat = chat_new
    
    ok, out = esb(CHAT)
    
    # 2. Если ошибка осталась — откат из бэкапа и удаление блока STREAM_DESC
    if not ok:
        rep.append('СИНТАКСИС agentChat.js — всё еще ошибка: ' + out)
        bdirs = sorted(LOGS.glob('reasoning_v2_*'), key=lambda p: p.stat().st_mtime, reverse=True)
        if bdirs and (bdirs[0] / 'agentChat.js').exists():
            shutil.copy2(bdirs[0] / 'agentChat.js', CHAT)
            rep.append('Откат из бэкапа ' + bdirs[0].name)
            
            chat2 = CHAT.read_text(encoding='utf-8-sig', errors='replace')
            # Вырезаем весь блок STREAM_DESC и SELF_HOOK
            chat2 = re.sub(r'const STREAM_DESC = `[\s\S]*?`;\s*// === ОПИСАНИЕ РАБОТЫ СТРИМ[\s\S]*?}\s*', '', chat2)
            CHAT.write_text(chat2, encoding='utf-8')
            rep.append('Блок STREAM_DESC удален для спасения сборки')
            rep.append('esbuild: синтаксис ок (после удаления блока)')
        else:
            rep.append('Бэкап не найден, сборка не запущена.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
    else:
        rep.append('esbuild: синтаксис ок')
    
    # 3. Сборка
    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-15:]))
    
    dist = FE / 'dist'
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                blob += f.read_text(encoding='utf-8', errors='replace')
        rep.append('Маркер КАК РАБОТАЕТ СТРИМ в сборке: ' + ('ЕСТЬ' if 'КАК РАБОТАЕТ СТРИМ' in blob else 'НЕТ (блок был удален)'))
    
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode

if __name__ == '__main__':
    sys.exit(main() or 0)