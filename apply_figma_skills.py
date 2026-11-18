# -*- coding: utf-8 -*-
"""apply_figma_skills.py — перенос знаний о Figma из ImpulsDigitalXR в StreamXR."""
import datetime, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMP = Path(r'D:\XR\ImpulsDigitalXR')
CHAT = ROOT / 'frontend' / 'src' / 'agentChat.js'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'figma_skills_report.txt'
REF = ROOT / 'knowledge' / 'figma_ref'
SKILL_DIR = ROOT / 'skills' / 'figma-spektr'
MARK = 'figma-spektr/SKILL.md'

SKILL = r'''---
name: figma-spektr
description: Работа в Figma через мост StreamXR: файл Stream XR, дизайн-система СПЕКТР, токены, формат вызовов figma_*. Применять при любой задаче в Figma.
---
# Figma через мост (коннектор figma_bridge)

Файл «Stream XR». Страницы: 00 Обложка, 01 Основы и токены, 02 СТРИМ · компоненты, 03 ИМПУЛЬС · ЦДС, 04 HUD · библиотека, 05 Логотипы, 99 Архив. Коллекция переменных Impuls (режимы Dark · СПЕКТР, Light · установки), текстовые стили HUD/*.

## Порядок
1. Сначала факты: figma_info, figma_tree (node_id и depth для вложенности), figma_styles list, figma_vars list. Id и имена брать только из ответов.
2. Один figma_create на целый узел: вложенность через children, а не десятки вызовов.
3. После создания figma_shot и проверка по факту. Путь к PNG берётся только из ответа инструмента, выдумывать нельзя.
4. Нужен формат свойств: вызвать figma_help. Нестандартное: figma_eval.
5. Ошибка инструмента: прочитать текст, исправить аргумент, не повторять тот же вызов.

## Тёмная тема СПЕКТР (источник правды: knowledge/figma_ref/impuls_tokens_figma.json, таблица в skills/figma-spektr/tokens.md)
Фон экрана 12151E, слой 1C1F2B, виджет 272A38, рамка/линия 4B5169, плашка 303549.
Текст: основной D7E2F2, вторичный 8C99B2, подписи 606580. Акцент/план 0089FF, ссылка/hover 0F62FE.
Статусы: внимание F7931E, плохо FF1D25, лучше плана 00A73D.
Шрифт Inter, цифры JetBrains Mono (табличные). Радиус 2. Размеры кнопок L40, M32, S24, поле ввода h32, тег h20.

## Правила П1–П5
П1 янтарь только «ждёт решения», красный только «плохо». П2 одно движение на экран. П4 цифры JetBrains Mono. П5 норма без цвета, зелёный только «лучше плана». Тема переключается режимом, геометрия одинакова.

## Образец (в чат отправлять блоком tool)
{"calls":[{"connector":"figma_bridge","tool":"figma_create","arguments":{"nodes":[{"type":"FRAME","name":"Обложка · тест","width":1440,"height":432,"fills":"#12151E","children":[{"type":"RECTANGLE","name":"Акцент","x":80,"y":150,"width":120,"height":4,"fills":"#0089FF"},{"type":"TEXT","name":"Заголовок","x":80,"y":170,"width":900,"characters":"Смотри что умею!)","fontSize":56,"fontStyle":"Semi Bold","color":"#D7E2F2"}]}]}}]}

Узел без x ставится правее существующих на странице. Для кнопки: FRAME с layout "row", padding [8,16,8,16], cornerRadius 2, fills "#0089FF", внутри TEXT 14 Semi Bold.

## Подробности (читать fs_read только по необходимости)
knowledge/figma_ref/figma_spec.md (компоненты Спектр.UI), figma_nodes.json (id узлов), СТРИМ_UI_Kit.md, СТРИМ_Брендбук.md, spectr-*.md (анатомия, типографика, правила использования), ui-architect.md, ui-kit_SKILL.md.
'''

AGENT_NOTE = '''

## Мост Figma (StreamXR Bridge) — действует вместо Dev Mode MCP
Раздел выше про MCP на 127.0.0.1:3845 устарел. Работа идёт через коннектор figma_bridge: figma_help, figma_info, figma_tree, figma_shot, figma_create, figma_update, figma_delete, figma_select, figma_page, figma_styles, figma_vars, figma_eval. Перед работой читать skills/figma-spektr/SKILL.md.
'''

HOOK = r'''
 if (/figma|фигм|макет|обложк|фрейм|компонент|токен|спектр|дизайн/i.test(clean) && toolsBy.figma_bridge) {
   try {
     const rawSkill = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/skills/figma-spektr/SKILL.md', max_lines: 200 } });
     const bodySkill = String(rawSkill || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
     if (bodySkill) msgs.push({ role: 'system', content: 'НАВЫК FIGMA (подмешан по запросу):\n' + bodySkill });
   } catch (e) { void e; }
 }
'''


def run(cmd, timeout=1200, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def finish(rep, code):
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return code


def tokens_md(src):
    d = json.loads(src.read_text(encoding='utf-8-sig'))
    rows = ['# Токены ИМПУЛЬС (выгрузка из Figma, коллекция Impuls)', '', 'Правила: ' + ' | '.join(d.get('rules', [])), '',
            'роль | dark | light', '--- | --- | ---']
    for k, v in d.get('colors', {}).items():
        dk = v.get('dark') or {}
        lt = v.get('light') or {}
        a = dk.get('alpha', 1)
        rows.append('%s | %s%s | %s' % (k, dk.get('hex', '-'), '' if a == 1 else ' a=' + str(a), lt.get('hex', '-')))
    skip = ('$schema', 'source', 'primary_mode', 'modes', 'color_space_note', 'rules', 'colors')
    for k, v in d.items():
        if k in skip:
            continue
        rows += ['', '## ' + k, json.dumps(v, ensure_ascii=False)[:6000]]
    return '\n'.join(rows) + '\n'


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Знания Figma из ImpulsDigitalXR ===', '']
    if not CHAT.exists():
        return finish(rep + ['Не найден: ' + str(CHAT)], 1)
    if not IMP.exists():
        return finish(rep + ['Не найден: ' + str(IMP)], 1)

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('figma_skills_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CHAT, bdir / CHAT.name)

    REF.mkdir(parents=True, exist_ok=True)
    pairs = [
        (IMP / 'AI_NPZ/Data/impuls_tokens_figma.json', 'impuls_tokens_figma.json'),
        (IMP / 'Kits/ImpulseUIKit/Source/figma_spec.md', 'figma_spec.md'),
        (IMP / 'Kits/ImpulseUIKit/Source/figma_nodes.json', 'figma_nodes.json'),
        (IMP / 'Kits/ImpulseUIKit/Docs/СПЕКТР_XR_этап3.md', 'СПЕКТР_XR_этап3.md'),
        (IMP / 'Docs/СТРИМ_UI_Kit.md', 'СТРИМ_UI_Kit.md'),
        (IMP / 'Docs/СТРИМ_Брендбук.md', 'СТРИМ_Брендбук.md'),
        (IMP / 'ImpulseAgents/agents/ui-architect.md', 'ui-architect.md'),
        (IMP / 'ImpulseAgents/kb/skills/ui-kit/SKILL.md', 'ui-kit_SKILL.md'),
    ]
    kb = IMP / 'ImpulseAgents' / 'kb'
    for pat_dir in ('ui', 'ux'):
        for f in sorted((kb / pat_dir).glob('*.md')):
            if f.name.startswith('spectr-') or f.name in ('design-system-layers.md', 'typography-fonts.md', 'grids-layout.md', 'color-theory-combinations.md'):
                pairs.append((f, f.name))
    n = 0
    for src, name in pairs:
        if src.exists():
            shutil.copy2(src, REF / name)
            n += 1
        else:
            rep.append('нет файла: ' + str(src))
    rep.append('Справочник скопирован: %d файлов -> %s' % (n, REF))

    SKILL_DIR.mkdir(parents=True, exist_ok=True)
    (SKILL_DIR / 'SKILL.md').write_text(SKILL, encoding='utf-8')
    rep.append('Навык: ' + str(SKILL_DIR / 'SKILL.md'))
    tk = REF / 'impuls_tokens_figma.json'
    if tk.exists():
        try:
            (SKILL_DIR / 'tokens.md').write_text(tokens_md(tk), encoding='utf-8')
            rep.append('Таблица токенов: tokens.md')
        except Exception as e:
            rep.append('tokens.md не собран: ' + str(e))

    for nm in ('figma', 'roy-figma', 'ux-ui'):
        p = ROOT / 'agents' / (nm + '.md')
        if p.exists():
            t = p.read_text(encoding='utf-8-sig', errors='replace')
            if 'Мост Figma (StreamXR Bridge)' not in t:
                p.write_text(t.rstrip() + AGENT_NOTE, encoding='utf-8')
                rep.append('Роль дополнена: ' + nm)
        else:
            rep.append('роль не найдена: agents/%s.md' % nm)

    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if MARK in chat:
        rep.append('agentChat.js: подмешивание уже есть')
    else:
        a = 'await injectFacts();'
        if chat.count(a) != 1:
            return finish(rep + ['agentChat.js: якорь "await injectFacts();" найден %d раз, правка не сделана. Пришлите 10 строк вокруг injectFacts.' % chat.count(a)], 1)
        chat = chat.replace(a, a + HOOK, 1)
        CHAT.write_text(chat, encoding='utf-8')
        rep.append('agentChat.js: навык подмешивается при запросах про Figma')

    node = shutil.which('node')
    if node:
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / 'a.mjs'
            shutil.copyfile(CHAT, cp)
            code, out = run([node, '--check', str(cp)], timeout=120)
        if code != 0:
            shutil.copy2(bdir / CHAT.name, CHAT)
            return finish(rep + ['Синтаксис сломан, откат. ' + out[-600:]], 1)
        rep.append('node --check: ок')

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        code, out = run(['git', 'commit', '-m', 'figma: навык СПЕКТР и справочник'], timeout=300)
        rep.append('Коммит: ' + ('сделан' if code == 0 else out.strip()[-200:]))

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    run([sys.executable, 'stream_status.py'], timeout=600)
    return finish(rep, pr.returncode)


if __name__ == '__main__':
    sys.exit(main() or 0)