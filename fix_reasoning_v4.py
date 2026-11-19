# -*- coding: utf-8 -*-
"""fix_reasoning_v4.py — убирает сломанный STREAM_DESC (кавычки внутри template literal)
и вставляет описание работы СТРИМ массивом строк без кавычек. Проверка синтаксиса node --check."""
import datetime, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
CHAT = SRC / 'agentChat.js'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'reasoning_v4_report.txt'

FIXED = r'''
const STREAM_DESC = [
'## КАК РАБОТАЕТ СТРИМ (внутренний процесс, отвечай по этим фактам)',
'',
'1. Разбор запроса: определяю тип задачи (chat, code, reason, vision, design) по ключевым словам.',
'2. Выбор агентов и модели: оркестратор подбирает роли под задачу, модель берётся из model_routing.json по типу задачи; локальные модели Ollama не уходят в облако.',
'3. Сбор фактов: читаю реальные данные инструментами backlog, fs_list, fs_read, sx_agents, sx_ollama_tags, mcp_status, figma_bridge.',
'4. План и выполнение: строю план из шагов и выполняю по одному шагу за ход; вызовы оформляю блоком tool с JSON вида calls.',
'5. Проверка результата: читаю ответ инструмента и сверяю по фактам, а не по словам модели.',
'6. Итог: даю один финальный ответ с фактами из инструментов; промежуточные отчёты не вывожу.',
'7. Обучение: каждый обмен пишется в journal.jsonl; оценки пользователя поднимают уровень СТРИМ и подмешивают похожий прошлый опыт.',
'8. Правила рассуждения: не выдумываю id, пути и аргументы; не повторяю провалившийся вызов с теми же аргументами; ничего не удаляю, лишнее уходит в карантин.',
].join('\n');
const SELF_PROCESS_RE = /опиши процесс|как ты работаешь|как ты думаешь|как ты анализируешь|твой процесс|твоя логика|как работает стрим|процесс работы|алгоритм работы|рассуждени/i;
if (SELF_PROCESS_RE.test(clean)) {
  msgs.push({ role: 'system', content: 'ПРАВИЛА РАССУЖДЕНИЯ (ответь по этим фактам, не выдумывай):\n' + STREAM_DESC });
}
'''


def run(cmd, timeout=2400, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def syntax_ok(path):
    node = shutil.which('node')
    if not node:
        return False, 'node не найден'
    with tempfile.TemporaryDirectory() as tmp:
        cp = Path(tmp) / 'a.mjs'
        shutil.copyfile(path, cp)
        code, out = run([node, '--check', str(cp)], timeout=180)
    return code == 0, out[-700:]


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Фикс кавычек в STREAM_DESC (v4) ===', '']
    if not CHAT.exists():
        print('Не найден agentChat.js')
        return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('reasoning_v4_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CHAT, bdir / CHAT.name)

    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')

    # 1. Вырезаем сломанный блок: от const STREAM_DESC = до закрытия хука
    start = chat.find('const STREAM_DESC = ')
    hook = chat.find("msgs.push({ role: 'system', content: 'ПРАВИЛА РАССУЖДЕНИЯ")
    if start >= 0 and hook > start:
        nl = chat.find('\n  }\n', hook)
        end = nl + len('\n  }\n') if nl >= 0 else hook
        chat = chat[:start] + chat[end:]
        rep.append('agentChat.js: сломанный блок STREAM_DESC вырезан')
    elif start >= 0:
        rep.append('agentChat.js: найден STREAM_DESC без хука, вырезаю до конца строки')
        eol = chat.find('\n', start)
        chat = chat[:start] + chat[eol + 1:]
    else:
        rep.append('agentChat.js: блок STREAM_DESC не найден (возможно, уже убран)')

    # 2. Вставляем исправленный блок после injectFacts (там msgs уже существует)
    anchor = 'await injectFacts();'
    if 'const STREAM_DESC = [' in chat:
        rep.append('agentChat.js: исправленный блок уже стоит')
    elif chat.count(anchor) == 1:
        chat = chat.replace(anchor, anchor + '\n' + FIXED, 1)
        rep.append('agentChat.js: описание работы вставлено массивом строк (без кавычек) после injectFacts')
    else:
        rep.append('ВНИМАНИЕ: якорь await injectFacts(); найден %d раз, вставка пропущена' % chat.count(anchor))
    CHAT.write_text(chat, encoding='utf-8')

    ok, out = syntax_ok(CHAT)
    if not ok:
        shutil.copy2(bdir / CHAT.name, CHAT)
        rep.append('СИНТАКСИС сломан, откат из копии: ' + out)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    rep.append('node --check (.mjs): синтаксис ок')

    vp = ROOT / 'verify_python.py'
    if vp.exists():
        code, out = run([sys.executable, 'verify_python.py'], timeout=900)
        verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
        rep.append('Контроль: ' + verdict)
        if 'нельзя' in verdict:
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        c, o = run(['git', 'commit', '-m', 'fix: STREAM_DESC массивом строк, без кавычек в template literal'], timeout=300)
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

    dist = FE / 'dist'
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                blob += f.read_text(encoding='utf-8', errors='replace')
        rep.append('Маркер ПРАВИЛА РАССУЖДЕНИЯ в сборке: ' + ('ЕСТЬ' if 'ПРАВИЛА РАССУЖДЕНИЯ' in blob else 'НЕТ'))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Установщик: ' + (setups[-1].name if setups else 'нет'))
    run([sys.executable, 'stream_status.py'], timeout=600)

    rep += ['', '--- После установки ---',
            '  1) «опиши процесс твоей работы» — ответ по 8 шагам из системного промпта, без веб-поиска.',
            '  2) Облако не подменяет ответы о внутренней работе (защита стоит с v2).',
            '  3) Сборка больше не падает на кавычках: описание хранится массивом строк.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)