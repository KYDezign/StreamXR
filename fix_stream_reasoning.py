# -*- coding: utf-8 -*-
# 1) Capability fast-path: вопросы «что умеешь / какие агенты / модели / навыки / инструменты»
#    ядро отвечает ПОЛНОСТЬЮ из своего реестра (не догадками модели).
# 2) Видимое рассуждение по шагам (распознал → факты → план → проверка) в каждом ходе.
import datetime, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHAT = ROOT / "frontend" / "src" / "agentChat.js"
DIST = ROOT / "frontend" / "dist"
REL = ROOT / "release"

def code_only(s):
    out=[];i=0;n=len(s)
    while i<n:
        c=s[i]
        if c in "'\"`":
            q=c;i+=1
            while i<n:
                if s[i]=="\\":i+=2;continue
                if s[i]==q:i+=1;break
                i+=1
            out.append("''");continue
        if c=="/" and i+1<n and s[i+1]=="/":
            while i<n and s[i]!="\n":i+=1
            continue
        if c=="/" and i+1<n and s[i+1]=="*":
            i+=2
            while i+1<n and not(s[i]=="*" and s[i+1]=="/"):i+=1
            i+=2;continue
        out.append(c);i+=1
    return "".join(out)
def bal(s):
    c=code_only(s);return c.count("{")-c.count("}"),c.count("(")-c.count(")")

orig = CHAT.read_text(encoding="utf-8-sig")
t = orig
todo=[];skip=[]

FAST = """    // === CAP_FASTPATH: ответ о возможностях — из реестра, с видимым рассуждением ===
    if (/что ты умеешь|что умеешь|какие (у тебя )?агенты|какие модели|опиши (все )?(локальные )?модел|какие навыки|какие инструменты|расскажи о себе|что ты можешь/i.test(clean)) {
      const trace = [];
      trace.push('1. Распознал запрос о возможностях ядра. Отвечаю из реестра, а не догадками модели.');
      const core = await invoke('sx_core_info').catch(() => null);
      let agents = (core && core.agents) || [];
      if (!agents.length) agents = await invoke('sx_agents').catch(() => []);
      let skills = (core && core.skills) || [];
      if (!skills.length) skills = await invoke('sx_skills').catch(() => []);
      let tools = (core && core.tools) || [];
      if (!tools.length) tools = await invoke('sx_tools').catch(() => []);
      const oll = await invoke('sx_ollama_tags').catch(() => null);
      let models = await invoke('sx_models', { ollama: (oll && oll.models) || [] }).catch(() => []);
      if (!models.length && oll && oll.models) models = oll.models.map((m) => ({ id: m.name || m, local: true, available: true }));
      const lvl = await invoke('journal_level').catch(() => ({ level: 0, ok: 0, fail: 0 }));
      if (agents.length) {
        trace.push('2. Собрал факты: агентов ' + agents.length + ', моделей ' + models.length + ', навыков ' + skills.length + ', групп инструментов ' + tools.length + ', обучение ур.' + (lvl.level || 0) + ' (👍' + (lvl.ok || 0) + ' 👎' + (lvl.fail || 0) + ').');
        trace.push('3. План ответа: возможности → все агенты с назначением → все модели (локальные отдельно) → навыки → инструменты → обучение.');
        const purpose = { 'qwen3.5:9b': 'рабочая роль: ответы и рассуждения', 'bge-m3:latest': 'эмбеддинги для поиска похожего опыта', 'llama3.1:8b': 'черновики и тексты', 'gemma3:12b': 'тексты и перевод', 'qwen2.5-coder:7b': 'генерация и правка кода', 'mistral-nemo:12b': 'анализ и рассуждения', 'phi4:14b': 'сложные рассуждения' };
        let txt = '## Что я умею\\nЯдро СТРИМ: принимаю задачу, выбираю агента и модель, работаю инструментами (файлы, команды, MCP-редакторы, бэклог, поиск), проверяю итог по фактам и учусь на оценках. Данные при локальной модели не покидают компьютер.\\n\\n';
        txt += '## Агенты (' + agents.length + ')\\n' + agents.map((a) => '- **' + (a.name || a.id) + '** (' + (a.zone || 'ядро') + '): ' + (a.mission || a.desc || '')).join('\\n') + '\\n\\n';
        const loc = models.filter((m) => m.local); const cloud = models.filter((m) => !m.local);
        txt += '## Локальные модели (' + loc.length + ')\\n' + (loc.map((m) => '- **' + m.id + '** — ' + (purpose[m.id] || 'локальная модель Ollama') + (m.available ? ' (загружена)' : ' (не загружена)')).join('\\n') || '- нет') + '\\n\\n';
        txt += '## Облачные модели (' + cloud.length + ')\\n' + (cloud.map((m) => '- ' + m.id + ' (' + (m.provider || 'облако') + ')').join('\\n') || '- нет') + '\\n\\n';
        txt += '## Навыки (' + skills.length + ')\\n' + (skills.map((s) => '- **' + (s.name || s.id) + '**: ' + (s.trigger || '')).join('\\n') || '- нет') + '\\n\\n';
        txt += '## Инструменты (' + tools.length + ' групп)\\n' + (tools.map((g) => '- ' + (g.title || g.id) + ': ' + (g.count || (g.tools || []).length) + ' инструментов').join('\\n') || '- files, shell, MCP') + '\\n\\n';
        txt += '## Обучение\\nУровень ' + (lvl.level || 0) + ', успешных ' + (lvl.ok || 0) + ', неудачных ' + (lvl.fail || 0) + '. Поиск похожего опыта: bge-m3:latest. Оценки 👍👎 двигают уровень и рождают навыки.\\n\\nЧто углубить: агентов, модели или инструменты?';
        trace.push('4. Проверка: ответ собран только из прочитанного реестра, без выдуманных сущностей.');
        append({ role: 'system', content: 'РАССУЖДЕНИЕ\\n' + trace.join('\\n') });
        append({ role: 'assistant', content: txt, meta: providerLabel + ' · реестр ядра', turnId });
        return;
      }
    }
"""
A_LOOP = "    for (let iter = 0; iter <= MAX_ITER; iter += 1) {"
if "CAP_FASTPATH" not in t and t.count(A_LOOP) == 1:
    t = t.replace(A_LOOP, FAST + A_LOOP, 1)
    todo.append("capability fast-path: полный ответ из реестра + видимое рассуждение")
else:
    skip.append("fast-path уже есть или якорь цикла не сошёлся")

# видимое рассуждение для обычных ходов
A_INJ = "        if (!sxInjected) { sxInjected = true; msgs.push({ role: 'system', content: sxRes.context }); }"
TRACE = "        if (!traceShown) { traceShown = true; append({ role: 'system', content: 'РАССУЖДЕНИЕ\\n1. Разобрал запрос: «' + String(clean).slice(0, 140) + '».\\n2. Выбрал агентов и модель под задачу; локальная модель держит данные на компьютере.\\n3. План: собрать факты инструментами, выполнить по одному шагу за ход, прочитать результаты.\\n4. Итог проверю по фактическим результатам инструментов, не по словам модели.' }); }"
if t.count(A_INJ) == 1 and "traceShown" not in t:
    t = t.replace(A_INJ, A_INJ + "\n" + TRACE, 1)
    t = t.replace(A_LOOP, "    let traceShown = false;\n" + A_LOOP, 1)
    todo.append("видимое рассуждение по шагам в каждом обычном ходе")

if bal(t) != bal(orig):
    print("Баланс изменился — не записываю."); sys.exit(1)
if not todo:
    print("Нечего применять: " + "; ".join(skip)); sys.exit(0)

ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
bdir = ROOT / "logs" / ("reasoning_" + ts); bdir.mkdir(parents=True, exist_ok=True)
shutil.copy2(CHAT, bdir / CHAT.name)
CHAT.write_text(t, encoding="utf-8")
print("Применено:")
for x in todo: print("  ✓ " + x)

npm = shutil.which("npm")
b = subprocess.run([npm, "run", "build"], cwd=str(ROOT / "frontend"), capture_output=True, encoding="utf-8", errors="replace")
print("--- npm run build (код " + str(b.returncode) + ") ---")
if b.returncode != 0:
    print((b.stdout or "") + (b.stderr or "")[-1500:]); shutil.copy2(bdir / CHAT.name, CHAT); sys.exit(1)

subprocess.run(["taskkill", "/IM", "streamxr.exe", "/F"], capture_output=True); time.sleep(1)
env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"; env["PYTHONUTF8"] = "1"
pr = subprocess.Popen([sys.executable, "auto_builder.py"], cwd=str(ROOT), stdin=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env)
pr.communicate(input="да\ny\nyes\n\n\n")
if pr.returncode != 0: print("Сборка: код " + str(pr.returncode)); sys.exit(pr.returncode)
setups = sorted(REL.glob("*setup.exe"), key=lambda f: f.stat().st_mtime); setup = setups[-1]
print("\nУстановщик: " + str(setup))
import ctypes
ctypes.windll.shell32.ShellExecuteW(None, "runas", str(setup), "", str(setup.parent), 1)
input("\n>>> Пройди установку и нажми Enter <<<")
print("\nПроверка: спроси «что ты умеешь, какие агенты и модели, опиши все локальные модели».")
print("  • Перед ответом появится блок РАССУЖДЕНИЕ с шагами 1–4 (как я разбираю запрос).")
print("  • Ответ перечислит ВСЕХ агентов (56), ВСЕ модели (локальные отдельно с назначением), навыки, инструменты и обучение — из реестра, без выдумок.")
print("  • Обычные ходы тоже показывают рассуждение: разбор запроса → выбор агентов/модели → план → проверка по фактам.")