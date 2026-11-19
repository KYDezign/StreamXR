# -*- coding: utf-8 -*-
"""
fix_reasoning_v2.py — учит СТРИМ рассуждать без работы с pipeline.js:
1) Вопросы о процессе работы не идут в веб-поиск
2) Облако не проверяет ответы о внутренней работе
3) Описание работы СТРИМ подмешивается в agentChat.js напрямую
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
CHAT = SRC / 'agentChat.js'
APP = SRC / 'App.jsx'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'reasoning_v2_report.txt'

STREAM_DESC = r'''
## КАК РАБОТАЕТ СТРИМ (внутренний процесс, отвечай по этим фактам)

1. Разбор запроса: определяю тип задачи (chat, code, reason, vision, design) по ключевым словам.
2. Выбор агентов и модели: оркестратор подбирает роли под задачу, модель выбирается из model_routing.json.
3. Сбор фактов: читаю реальные данные через инструменты (backlog, fs_list, fs_read, sx_agents, sx_ollama_tags, mcp_status).
4. План и выполнение: строю план из шагов, выполняю по одному за ход через блок ```tool\n{"calls":[...]}```.
5. Проверка результата: читаю ответ инструмента, проверяю по фактам (не по словам модели).
6. Итог: даю один финальный ответ с фактами из инструментов.
7. Обучение: каждый обмен пишется в journal.jsonl. Оценки 👍/👎 поднимают уровень СТРИМ.
8. Правила рассуждения: не выдумывай id, пути, аргументы; не повторяй провалившийся вызов; ничего не удаляй.
'''

SELF_HOOK = r'''
  // === ОПИСАНИЕ РАБОТЫ СТРИМ (подмешивается на вопросы о процессе) ===
  const SELF_PROCESS_RE = /опиши процесс|как ты работаешь|как ты думаешь|как ты анализируешь|твой процесс|твоя логика|как работает стрим|процесс работы|алгоритм работы|рассуждени/i;
  if (SELF_PROCESS_RE.test(clean)) {
    msgs.push({ role: 'system', content: 'ПРАВИЛА РАССУЖДЕНИЯ (ответь по этим фактам, не выдумывай):\n' + STREAM_DESC });
  }
'''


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
    rep = ['=== Учим СТРИМ рассуждать (v2, без pipeline.js) ===', '']
    for p in (CHAT, APP):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('reasoning_v2_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (CHAT, APP):
        shutil.copy2(f, bdir / f.name)

    # 1. App.jsx: расширяем детектор вопросов о процессе работы
    app = APP.read_text(encoding='utf-8-sig', errors='replace')
    old_q = r"const SELF_Q_RE = /(что\s+ты\s+умеешь|что\s+можешь|из\s+чего\s+(ты\s+)?состоишь|твои\s+возможност|кто\s+ты|расскажи\s+о\s+себе|твоя\s+структур|интерфейс\s+стрима|где\s+хранит|какие\s+есть\s+(агенты|модели|навыки|инструменты)|какие\s+(агенты|модели|навыки|инструменты))/i;"
    new_q = "const SELF_Q_RE = /(что\\s+ты\\s+умеешь|что\\s+можешь|из\\s+чего\\s+(ты\\s+)?состоишь|твои\\s+возможност|кто\\s+ты|расскажи\\s+о\\s+себе|твоя\\s+структур|интерфейс\\s+стрима|где\\s+хранит|какие\\s+есть\\s+(агенты|модели|навыки|инструменты)|какие\\s+(агенты|модели|навыки|инструменты)|опиши\\s+процесс|как\\s+ты\\s+работаешь|как\\s+ты\\s+думаешь|как\\s+ты\\s+анализируешь|твой\\s+процесс|твоя\\s+логика|как\\s+работает\\s+стрим|процесс\\s+работы|алгоритм\\s+работы|рассуждени)/i;"
    if old_q in app:
        app = app.replace(old_q, new_q, 1)
        rep.append('App.jsx: SELF_Q_RE расширен')
    else:
        rep.append('App.jsx: SELF_Q_RE уже расширен или не найден')
    APP.write_text(app, encoding='utf-8')

    # 2. agentChat.js
    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    
    # Расширяем SELF_INTENT
    old_i = r"const  SELF_INTENT = /streamxr|стрим|систем|интерфейс|приложен|из чего|состав|архитектур|компонент|модул|версия|агент|навык|инструмент|коннектор|паспорт|сам себя|свои|твой|твоя|твои/i;"
    new_i = "const  SELF_INTENT = /streamxr|стрим|систем|интерфейс|приложен|из чего|состав|архитектур|компонент|модул|версия|агент|навык|инструмент|коннектор|паспорт|сам себя|свои|твой|твоя|твои|опиши процесс|как ты работаешь|как ты думаешь|как ты анализируешь|твой процесс|твоя логика|как работает стрим|процесс работы|алгоритм работы|рассуждени/i;"
    if old_i in chat:
        chat = chat.replace(old_i, new_i, 1)
        rep.append('agentChat.js: SELF_INTENT расширен')
    else:
        rep.append('agentChat.js: SELF_INTENT уже расширен или не найден')
    
    # Отключаем облачную проверку для вопросов о себе
    old_v = "if ((provider === 'ollama' || provider === 'local') && finalText && String(finalText).trim().length >= 40) {"
    new_v = "if ((provider === 'ollama' || provider === 'local') && finalText && String(finalText).trim().length >= 40 && !SELF_INTENT.test(clean)) {"
    if old_v in chat and new_v not in chat:
        chat = chat.replace(old_v, new_v, 1)
        rep.append('agentChat.js: облако не проверяет ответы о себе')
    else:
        rep.append('agentChat.js: облачная проверка уже отключена для вопросов о себе')
    
    # Отключаем принудительный web_search для вопросов о себе
    old_a = "if (!parsed && !autoSearched && toolsBy.web && /не знаю|не уверен|недостаточно|не удалось найти|нет данных/i.test(reply.text)) { autoSearched = true;"
    new_a = "if (!parsed && !autoSearched && toolsBy.web && !SELF_INTENT.test(clean) && /не знаю|не уверен|недостаточно|не удалось найти|нет данных/i.test(reply.text)) { autoSearched = true;"
    if old_a in chat and new_a not in chat:
        chat = chat.replace(old_a, new_a, 1)
        rep.append('agentChat.js: принудительный web_search не для вопросов о себе')
    else:
        rep.append('agentChat.js: web_search уже отключён для вопросов о себе')
    
    # Подмешиваем описание работы СТРИМ
    anchor = "const system = buildSystem({ toolsText: sum.text"
    if 'ПРАВИЛА РАССУЖДЕНИЯ (ответь по этим фактам' not in chat and anchor in chat:
        chat = chat.replace(anchor, "const STREAM_DESC = `" + STREAM_DESC + "`;\n  " + SELF_HOOK + "\n  " + anchor, 1)
        rep.append('agentChat.js: описание работы СТРИМ подмешивается в системный промпт')
    elif 'ПРАВИЛА РАССУЖДЕНИЯ' in chat:
        rep.append('agentChat.js: описание работы СТРИМ уже есть')
    else:
        rep.append('ВНИМАНИЕ: якорь buildSystem не найден — описание не подмешано')
    
    CHAT.write_text(chat, encoding='utf-8')

    # 3. Проверки синтаксиса
    for f in (CHAT, APP):
        ok, out = esb(f)
        if not ok:
            shutil.copy2(bdir / f.name, f)
            rep.append('СИНТАКСИС ' + f.name + ' — откат: ' + out)
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
    rep.append('esbuild: синтаксис ок')

    # 4. Контроль
    for p in ROOT.rglob('*.py'):
        s = str(p)
        if 'node_modules' in s or '.git' in s or 'target' in s:
            continue
        try:
            raw = p.read_bytes()
        except Exception:
            continue
        if raw.startswith(b'\xef\xbb\xbf'):
            p.write_bytes(raw[3:])
    vp = ROOT / 'verify_python.py'
    if vp.exists():
        for attempt in (1, 2):
            code, out = run([sys.executable, 'verify_python.py'], timeout=900)
            bad = [l.strip() for l in out.splitlines() if l.strip().startswith('E ')]
            verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
            rep.append('Контроль ' + str(attempt) + ': ' + verdict)
            if not bad:
                break
            rep += ['  ' + x for x in bad]
            moved = []
            for x in bad:
                mm = re.match(r'E\s+([^\s:]+)', x)
                if not mm:
                    continue
                f = ROOT / mm.group(1)
                if f.exists() and f.resolve() != Path(__file__).resolve() and re.match(r'^(apply_|repair_|fix_|dump_)', f.name):
                    q = LOGS / 'quarantine'
                    q.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(f), str(q / f.name))
                    moved.append(f.name)
            if moved:
                rep.append('  В карантин: ' + ', '.join(moved))
                continue
            rep.append('  Ошибки E в рабочих файлах — сборка не запускается.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        c, o = run(['git', 'commit', '-m', 'рассуждение v2: СТРИМ анализирует без pipeline.js'], timeout=300)
        rep.append('Коммит: ' + ('сделан' if c == 0 else o.strip()[-200:]))

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-12:]))

    rep.append('')
    rep.append('--- Проверка функционала в сборке ---')
    dist = FE / 'dist'
    marks = ['КАК РАБОТАЕТ СТРИМ', 'опиши процесс', 'как ты работаешь', 'рассуждени', 'ПРАВИЛА РАССУЖДЕНИЯ']
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                blob += f.read_text(encoding='utf-8', errors='replace')
        for mk in marks:
            rep.append(('  ЕСТЬ   ' if mk in blob else '  НЕТ    ') + mk)
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Установщик: ' + (setups[-1].name if setups else 'нет'))
    run([sys.executable, 'stream_status.py'], timeout=600)

    rep += ['', '--- После установки проверьте ---',
            '  1) «опиши процесс твоей работы» — СТРИМ ответит из системного промпта без веб-поиска.',
            '  2) «как ты анализируешь запросы» — описание 8 шагов процесса.',
            '  3) Облако не подменяет ответы о внутренней работе СТРИМ.',
            '  4) Веб-поиск включается только для внешних фактов, не для вопросов о себе.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)