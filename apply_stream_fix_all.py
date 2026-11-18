# -*- coding: utf-8 -*-
r"""
apply_stream_fix_all.py - единый скрипт: чинит крах хода и учит агента работать по очереди и по фактам.

Что делает (номера из перечня работ):
  B68  agentChat.js: убирает ReferenceError: finalText в ветке сдвоенного провала
  B69  agentChat.js: удаляет мёртвый блок CORE FAST-PATH (selfAnswer, AGENT_NAMES, routerModels не объявлены)
  B70  agentChat.js: убирает дубль директивы «проверяй/устанавливай»
  B71  agentChat.js: CAP_FASTPATH берёт группы инструментов из реально загруженных toolsBy
  B72  agentChat.js: сдвоенный провал = шаг пропущен и работа идёт дальше; стоп только при 4 пропусках и нуле изменений
  B73  agentChat.js: правило «работай до конца очереди, итог один раз» (внутри блока фактов)
  B75, B76  agentChat.js: перед циклом в системный промпт вшиваются реальные задачи бэклога и реальные папки
  B74  App.jsx: веб-поиск не запускается для запросов о задачах и о ядре (нет блока «Источники»)
  дополнительно  pipeline.js: имена аргументов вызова приводятся к схеме инструмента (task_id -> id)

Каждая правка независима и защищена проверками: перед вставкой проверяется, что нужные переменные
объявлены, после вставки проверяется синтаксис. Правка, которая ломает синтаксис или не находит якорь,
пропускается и не мешает остальным. Если после правок не проходит npm run build, всё откатывается.

Не делает: не устанавливает приложение, не закрывает процессы, ничего не удаляет.
Уборка (B81, B83) только по флагу --cleanup: файлы переносятся в logs\quarantine_<время>, а не удаляются.
Не входит: B40, B79, B80 (Rust и интерфейс), B84 (CSS), B78 (вызов stream_status.py из auto_builder.py).
Реестр обновляется один раз сейчас запуском stream_status.py.

Запуск (PowerShell, из D:\XR\StreamXR):
    python apply_stream_fix_all.py --check       показать результат каждой правки, ничего не менять
    python apply_stream_fix_all.py               применить
    python apply_stream_fix_all.py --cleanup --check   показать, что уйдёт в карантин
"""
import argparse
import datetime
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OK, SAME, SKIP = "применено", "уже было", "пропущено"
MARK = "единый скрипт правок хода"
SUSPECTS = ["finalText", "selfAnswer", "AGENT_NAMES", "routerModels"]

SKIP_TMPL = r"""skips += 1;
failRepeat = 0;
failKey = '';
if (skips >= 4 && changed === 0) {
  factsReport();
  append({ role: 'assistant', content: 'Остановлено: четыре шага пропущены и ни одного изменения. Выше по фактическим результатам инструментов видно, что выполнено и что упало. Устрани причину (запусти редактор, уточни путь) и повтори запрос.', meta: __META__, turnId });
  return;
}
append({ role: 'system', content: 'Шаг заблокирован: пропускаю его и перехожу к следующей задаче.' });
msgs.push({ role: 'user', content: 'Предыдущий шаг невозможен, повторять его нельзя. Возьми СЛЕДУЮЩУЮ задачу из ФАКТОВ ПРОЕКТА и продолжай работу. Промежуточный отчёт не выводи.' });
continue;"""

BACKLOG_LIVE = r"""  try {
    const live = await backlogCall('list_tasks', {});
    const obj = typeof live === 'string' ? JSON.parse(live) : live;
    const arr = Array.isArray(obj) ? obj : ((obj && (obj.tasks || obj.items)) || []);
    if (arr.length) {
      backlogShown = true;
      facts.push('ЗАДАЧИ БЭКЛОГА. Используй РОВНО эти id, других нет:\n' + arr.slice(0, 40).map((t) => '- ' + t.id + ' [' + (t.pri || '-') + '] ' + (t.status || 'todo') + ' :: ' + (t.title || '')).join('\n'));
    }
  } catch { /* живой бэклог недоступен, ниже берём из реестра */ }
"""

FACTS_JS = r"""// === ФАКТЫ ПРОЕКТА (v3): реальные задачи и папки вместо догадок ===
if (/(бэклог|backlog|задач|очеред|по\s+порядку|делай|выполни|исправ|почини|сделай|собери|реализуй)/i.test(clean)) {
  const facts = [];
  const factsRoot = String(__ROOT_EXPR__).replace(/\\/g, '/');
  let backlogShown = false;
__BACKLOG__  if (!backlogShown) {
    try {
      const reg = String(await invoke('fs_call', { tool: 'fs_read', arguments: { path: factsRoot + '/stream_registry.md', max_lines: 1000 } }) || '')
        .split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\d+\| /, ''));
      const upd = (reg.find((l) => l.startsWith('Обновлён:')) || '').trim();
      const at = reg.findIndex((l) => /^## Бэклог/.test(l));
      if (at >= 0) {
        const rest = reg.slice(at + 1);
        const end = rest.findIndex((l) => /^## /.test(l));
        const tasks = (end >= 0 ? rest.slice(0, end) : rest).filter((l) => /^- B\d+/.test(l));
        if (tasks.length) facts.push('ЗАДАЧИ БЭКЛОГА (' + (upd || 'реестр ядра') + '). Используй РОВНО эти id, других нет:\n' + tasks.join('\n'));
      }
    } catch { /* реестр не прочитан */ }
  }
  try {
    const ls = String(await invoke('fs_call', { tool: 'fs_list', arguments: { path: factsRoot, depth: 1 } }) || '');
    const dirs = ls.split('\n').slice(1).map((s) => s.trim())
      .filter((s) => /\/(\s+\(пропущена\))?$/.test(s)).map((s) => s.replace(/\s+\(пропущена\)$/, ''));
    if (dirs.length) facts.push('РЕАЛЬНЫЕ ПАПКИ в ' + factsRoot + ' (других путей нет; rust-tauri, react-ui, release и прочие имена агентов — это роли, а не папки):\n' + dirs.slice(0, 60).join('\n'));
  } catch { /* список папок не получен */ }
  facts.push('РЕЖИМ РАБОТЫ: выполняй задачи по очереди до конца в этом же ходе. Не останавливайся ради промежуточного отчёта и не спрашивай подтверждения между задачами. Читай файлы только по реальным путям из списка папок. Если шаг невозможен (нет папки, нет связи с редактором, ошибка инструмента), назови причину по факту, пометь задачу заблокированной и переходи к СЛЕДУЮЩЕЙ, не повторяя тот же вызов. Итог дай один раз, когда очередь исчерпана.');
  const factsText = 'ФАКТЫ ПРОЕКТА. Опирайся только на них, не выдумывай id задач и пути.\n\n' + facts.join('\n\n');
  if (msgs[0] && msgs[0].role === 'system') msgs[0] = { ...msgs[0], content: msgs[0].content + '\n\n' + factsText };
  else msgs.unshift({ role: 'system', content: factsText });
}
"""

APP_HELPER = r"""const CORE_REQUEST_RE = /(бэклог|backlog|задач|очеред|реестр|ядр|агент|навык|инструмент|коннектор|сборк|установ|скрипт|исправ|почини|делай|выполни)/i;
function isCoreRequest(s) { return CORE_REQUEST_RE.test(String(s || '')); }
"""

ALIAS_JS = r"""  const args = { ...call.arguments };
  // имена аргументов: приводим к схеме инструмента (task_id -> id, file_path -> path)
  const known = Object.keys(props);
  if (known.length) {
    const norm = (k) => String(k).toLowerCase().replace(/[^a-zа-я0-9]/g, '');
    for (const k of Object.keys(args)) {
      if (known.includes(k)) continue;
      const alias = known.find((p) => !(p in args) && norm(k) && norm(p) && (norm(p) === norm(k) || norm(p).endsWith(norm(k)) || norm(k).endsWith(norm(p))));
      if (alias) { args[alias] = args[k]; delete args[k]; }
    }
    const required = (tool && tool.inputSchema && Array.isArray(tool.inputSchema.required)) ? tool.inputSchema.required : [];
    const missing = required.filter((p) => args[p] === undefined);
    const strays = Object.keys(args).filter((k) => !known.includes(k));
    if (missing.length === 1 && strays.length === 1) { args[missing[0]] = args[strays[0]]; delete args[strays[0]]; }
  }"""

SMOKE_ALIAS_JS = r"""import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
const [src, dst] = process.argv.slice(2);
fs.writeFileSync(dst, fs.readFileSync(src, 'utf8').replace(/import\.meta\.glob\([^)]*\)/, '({})'));
const p = await import(pathToFileURL(dst).href);
const tools = {
  backlog: [{ name: 'get_task', inputSchema: { properties: { id: { type: 'string' } }, required: ['id'] } }],
  files: [{ name: 'fs_write', inputSchema: { properties: { path: { type: 'string' }, content: { type: 'string' } }, required: ['path', 'content'] } }],
};
const fails = [];
const res = (connector, tool, args) => p.resolveConnector({ connector, tool, arguments: args }, tools).arguments;
let a = res('backlog', 'get_task', { task_id: 'B11' });
if (!(a.id === 'B11' && a.task_id === undefined)) fails.push('task_id -> id');
a = res('backlog', 'get_task', { id: 'B11' });
if (a.id !== 'B11') fails.push('верный аргумент не должен меняться');
a = res('backlog', 'get_task', { taskNumber: 'B11' });
if (a.id !== 'B11') fails.push('единственный чужой аргумент -> единственный обязательный');
a = res('files', 'fs_write', { file_path: 'D:/a.txt', content: 'x' });
if (!(a.path === 'D:/a.txt' && a.content === 'x')) fails.push('file_path -> path');
a = res('files', 'fs_write', { foo: '1', bar: '2' });
if (!(a.foo === '1' && a.bar === '2')) fails.push('при двух неизвестных не угадывать');
const parsed = p.parseToolCalls('<invoke name="fs_write"><parameter name="path">D:/a.txt</parameter><parameter name="content">{"a": 1}</parameter></invoke>');
if (!parsed || p.resolveConnector(parsed.calls[0], tools).arguments.content !== '{"a": 1}') fails.push('разбор XML сломан');
if (fails.length) { console.log('Не прошло: ' + fails.join('; ')); process.exit(1); }
console.log('имена аргументов: все проверки прошли');
"""


class Fail(Exception):
    pass


# ---------- служебное ----------

def read(p):
    raw = p.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    crlf = "\r\n" in text
    return text.replace("\r\n", "\n"), crlf, bom


def write(p, text, crlf, bom):
    if crlf:
        text = text.replace("\n", "\r\n")
    p.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def run(cmd, cwd, timeout=300):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 99, f"(не удалось запустить: {e})"


def tail(s, n=12):
    return "\n".join(str(s).splitlines()[-n:])


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def declared(name, text):
    """Есть ли в тексте объявление имени: const/let/var/function, деструктуризация или import."""
    n = re.escape(name)
    pats = [r"\b(?:const|let|var|function)\s+" + n + r"\b",
            r"\b(?:const|let|var)\s*\{[^}]*\b" + n + r"\b[^}]*\}\s*=",
            r"\b(?:const|let|var)\s*\[[^\]]*\b" + n + r"\b[^\]]*\]\s*=",
            r"\bimport\s*\{[^}]*\b" + n + r"\b[^}]*\}\s*from"]
    return any(re.search(p, text) for p in pats)


def js_syntax_ok(node, text):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "check.mjs"
        f.write_text(text, encoding="utf-8")
        code, out = run([node, "--check", str(f)], tmp, 60)
    return code == 0, out


def smoke_pipeline(node, text):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "pipeline_src.mjs"
        src.write_text(text, encoding="utf-8")
        script = Path(tmp) / "smoke.mjs"
        script.write_text(SMOKE_ALIAS_JS, encoding="utf-8")
        return run([node, str(script), str(src), str(Path(tmp) / "pipeline_under_test.mjs")], tmp, 60)


def indent_lines(block, pad):
    return "".join((pad + ln if ln.strip() else ln) for ln in block.splitlines(True))


# ---------- правки agentChat.js ----------

def step_b68(text, ctx):
    pat = re.compile(r"text:\s*finalText,\s*changed,\s*error:\s*null")
    if pat.search(text):
        if not declared("failKey", text):
            return text, SKIP, "B68: переменная failKey не объявлена, замена невозможна"
        new = pat.sub("text: 'повтор одного провала: ' + failKey, changed, error: failKey", text, count=1)
        return new, OK, "B68: вызов sxVerdict больше не использует finalText"
    if "повтор одного провала" in text:
        return text, SAME, "B68: finalText уже заменён"
    return text, SKIP, "B68: вызов с finalText не найден (возможно, исправлен иначе)"


def step_skip(text, ctx):
    if "skips += 1;" in text:
        return text, SAME, "B72: политика пропуска уже применена"
    marker = "Остановлено: два одинаковых провала подряд"
    idx = text.find(marker)
    if idx < 0:
        return text, SKIP, "B72: ветка сдвоенного провала не найдена"
    start = text.rfind("factsReport();", 0, idx)
    end = text.find("return;", idx)
    if start < 0 or end < 0:
        return text, SKIP, "B72: в ветке нет factsReport(); / return;"
    end += len("return;")
    region = text[start:end]
    if len(region) > 2500 or region.count("{") != region.count("}"):
        return text, SKIP, "B72: границы ветки сдвоенного провала неясны"
    for name in ("failRepeat", "failKey", "changed", "msgs"):
        if not declared(name, text[:start]):
            return text, SKIP, f"B72: перед веткой не объявлено {name}"
    fr = re.search(r"^([ \t]*)let\s+failRepeat\s*=\s*0;[ \t]*$", text, re.M)
    if not fr or fr.end() > start:
        return text, SKIP, "B72: не найдена строка let failRepeat = 0; перед веткой"
    meta = "`${providerLabel} · ${lastModel}`" if declared("lastModel", text[:start]) and "providerLabel" in text[:start] else "'СТРИМ'"
    ls = text.rfind("\n", 0, start) + 1
    pad = text[ls:start] if not text[ls:start].strip() else ""
    parts = SKIP_TMPL.replace("__META__", meta).split("\n")
    block = parts[0] + "".join("\n" + (pad + p if p.strip() else p) for p in parts[1:])
    new = text[:start] + block + text[end:]
    new = new[:fr.end()] + "\n" + fr.group(1) + "let skips = 0;" + new[fr.end():]
    new = new.replace("Два одинаковых провала подряд: останавливаюсь, чтобы не тратить шаги. Разбор ниже.",
                      "Два одинаковых провала подряд: этот шаг пропускаю, иду дальше по очереди задач.")
    return new, OK, "B72: сдвоенный провал пропускает шаг; стоп при 4 пропусках и нуле изменений"


def step_dead_core(text, ctx):
    m1 = "// ----- CORE FAST-PATH: вопросы о себе -----"
    m2 = "// ----- CORE FAST-PATH: вопросы о себя -----"
    i1, i2 = text.find(m1), text.find(m2)
    if i1 < 0:
        return text, SAME, "B69: мёртвый CORE FAST-PATH не найден (уже удалён или назван иначе)"
    if i2 < i1:
        return text, SKIP, "B69: найден только один маркер CORE FAST-PATH, границы блока неясны"
    block = text[i1:i2]
    dead = [n for n in ("selfAnswer", "AGENT_NAMES", "routerModels")
            if re.search(r"(?<![\w$])" + n + r"(?![\w$])", block) and not declared(n, text)]
    if not dead:
        return text, SKIP, "B69: в блоке нет необъявленных идентификаторов, не удаляю"
    if block.count("{") != block.count("}"):
        return text, SKIP, "B69: в блоке скобки не сбалансированы, не удаляю"
    s1 = text.rfind("\n", 0, i1) + 1
    s2 = text.rfind("\n", 0, i2) + 1
    return text[:s1] + text[s2:], OK, "B69: удалён мёртвый блок (" + ", ".join(dead) + ")"


def step_dup(text, ctx):
    rx = re.compile(r"if\s*\(/устанавливай\|релиз\|проверяй/i\.test\(clean\)\s*&&\s*!/бэклог\|backlog/i\.test\(clean\)\)\s*\{\s*"
                    r"append\(\{\s*role:\s*'system',\s*content:\s*'Задача требует проверки и установки[^']*'\s*\}\);\s*\}")
    found = list(rx.finditer(text))
    if len(found) > 1:
        for m in reversed(found[1:]):
            text = text[:m.start()] + text[m.end():]
        return text, OK, f"B70: убрано копий директивы: {len(found) - 1}"
    if text.count("Задача требует проверки и установки") > 1:
        return text, SKIP, "B70: дубль виден, но форма блока другая, удалить нужно вручную"
    return text, SAME, "B70: директива встречается не более одного раза"


def step_cap(text, ctx):
    pat = re.compile(r"if\s*\(!tools\.length\)\s*tools\s*=\s*await\s*invoke\('sx_tools'\)\.catch\(\(\)\s*=>\s*\[\]\);")
    m = pat.search(text)
    if not m:
        if "'sx_tools'" in text:
            return text, SKIP, "B71: вызов sx_tools есть, но в другой форме"
        return text, SAME, "B71: вызова sx_tools нет"
    before = text[:m.start()]
    if not declared("toolsBy", before):
        return text, SKIP, "B71: перед местом замены не объявлено toolsBy"
    if not re.search(r"\blet\s+tools\b", before):
        return text, SKIP, "B71: переменная tools объявлена не через let"
    new = ("if (!tools.length) { tools = Object.entries(toolsBy || {}).map(([id, list]) => "
           "({ id, title: id, count: (list || []).length })); }")
    return text[:m.start()] + new + text[m.end():], OK, "B71: группы инструментов из реально загруженных toolsBy"


def step_facts(text, ctx):
    if "ФАКТЫ ПРОЕКТА (v3)" in text:
        return text, SAME, "B73/B75/B76: блок фактов уже вставлен"
    anchors = list(re.finditer(r"^([ \t]*)let\s+traceShown\s*=\s*false;[ \t]*$", text, re.M))
    why = "якорь let traceShown"
    if len(anchors) != 1:
        anchors = list(re.finditer(r"^([ \t]*)for\s*\(let\s+iter\s*=\s*0;", text, re.M))
        why = "якорь for (let iter ..."
    if len(anchors) != 1:
        return text, SKIP, "B73/B75/B76: не найден единственный якорь (traceShown или цикл for iter)"
    a = anchors[0]
    before = text[:a.start()]
    for name in ("msgs", "clean"):
        if not declared(name, before):
            return text, SKIP, f"B73/B75/B76: перед якорем не объявлено {name}"
    if not declared("invoke", text):
        return text, SKIP, "B73/B75/B76: в файле нет import { invoke }"
    root_expr = ("((roots && roots[0] && roots[0].path) || '" + ctx["root_posix"] + "')") if declared("roots", before) \
        else "'" + ctx["root_posix"] + "'"
    live = declared("backlogCall", text)
    block = FACTS_JS.replace("__ROOT_EXPR__", root_expr).replace("__BACKLOG__", BACKLOG_LIVE if live else "")
    new = text[:a.start()] + indent_lines(block, a.group(1)) + text[a.start():]
    src = "живой бэклог через backlogCall, затем реестр" if live else "бэклог из stream_registry.md"
    return new, OK, f"B73/B75/B76: перед циклом вшиваются факты ({src}, реальные папки, режим работы; {why})"


CHAT_STEPS = [step_b68, step_dead_core, step_dup, step_cap, step_skip, step_facts]


def apply_steps(text, steps, ctx, node):
    """Каждая правка проверяется на синтаксис отдельно: ломающая правка отменяется, остальные остаются."""
    report = []
    for step in steps:
        new, status, msg = step(text, ctx)
        if status == OK and node:
            ok, out = js_syntax_ok(node, new)
            if not ok:
                new, status = text, SKIP
                msg += " | отменено: правка ломает синтаксис (" + next((ln.strip() for ln in out.splitlines() if "Error" in ln), "ошибка разбора") + ")"
        report.append((status, msg))
        text = new
    return text, report


def undeclared_report(text):
    out = []
    for name in SUSPECTS:
        uses = [m.start() for m in re.finditer(r"(?<![\w$.])" + re.escape(name) + r"(?![\w$])", text)]
        if not uses:
            continue
        decl = [m.start() for m in re.finditer(
            r"\b(?:const|let|var|function)\s+" + re.escape(name) + r"\b|[{,]\s*" + re.escape(name) + r"\s*[,}]\s*=", text)]
        if not decl:
            out.append(f"{name}: используется (строка {line_of(text, uses[0])}), нигде не объявлен")
        elif uses[0] < min(decl):
            out.append(f"{name}: используется (строка {line_of(text, uses[0])}) раньше объявления (строка {line_of(text, min(decl))})")
    return out


# ---------- App.jsx и pipeline.js ----------

def patch_app(text):
    if re.search(r"!isCoreRequest\(", text):
        return text, SAME, "B74: защита от веб-поиска уже есть"
    s = re.search(r"async function send\s*\(\s*(\w+)", text)
    if not s:
        return text, SKIP, "B74: функция send(...) с простым параметром не найдена"
    g = re.search(r"if\s*\(\s*searchOn(?:\s*&&\s*!isSelfQuestion\(\w+\))?\s*\)", text[s.end():s.end() + 8000])
    if not g:
        return text, SKIP, "B74: в send() нет if (searchOn), блок «Источники» создаётся в другом месте"
    imports = list(re.finditer(r"^import[^\n]*;[ \t]*$", text, re.M))
    if not imports:
        return text, SKIP, "B74: в App.jsx не найдено строк import"
    pos = s.end() + g.start()
    cond = g.group(0)[:-1] + f" && !isCoreRequest({s.group(1)}))"
    new = text[:pos] + cond + text[s.end() + g.end():]
    at = imports[-1].end()
    new = new[:at] + "\n" + APP_HELPER.rstrip("\n") + new[at:]
    return new, OK, "B74: веб-поиск не запускается для запросов о задачах и о ядре (нет блока «Источники»)"


def patch_alias(text, node):
    if "имена аргументов: приводим к схеме инструмента" in text:
        return text, SAME, "аргументы: приведение к схеме уже есть"
    if "export function resolveConnector" not in text or "function coerceArgs(" not in text:
        return text, SKIP, "аргументы: в pipeline.js нет разбора вызовов v2 (сначала apply_tool_parse_fix.py)"
    old = "  const args = { ...call.arguments };"
    if text.count(old) != 1:
        return text, SKIP, "аргументы: строка const args = { ...call.arguments } найдена не один раз"
    new = text.replace(old, ALIAS_JS)
    if node:
        ok, out = js_syntax_ok(node, new)
        if not ok:
            return text, SKIP, "аргументы: правка ломает синтаксис pipeline.js, отменена"
        code, out = smoke_pipeline(node, new)
        if code != 0:
            return text, SKIP, "аргументы: проверка на примерах не прошла, отменена (" + tail(out, 3).replace("\n", " ") + ")"
    return new, OK, "аргументы: имена в вызове приводятся к схеме инструмента (task_id -> id)"


# ---------- уборка (по флагу) ----------

def cleanup_candidates(root, self_path):
    names = ["repair_and_fix.py", "fix_stream_final.py", "dump_appjsx_regions.py", "check_fixes.py"]
    found = [p for p in root.glob("apply_*.py") if p.resolve() != self_path]
    found += [root / n for n in names if (root / n).exists()]
    rel = root / "release"
    if rel.exists():
        found += [d for d in rel.iterdir() if d.is_dir() and re.fullmatch(r"B\d+", d.name)]
        found += [rel / "backlog_tasks.md"] if (rel / "backlog_tasks.md").exists() else []
    return found


def add_handoff_note(root, line):
    hp = root / "HANDOFF.md"
    if not hp.exists():
        return "HANDOFF.md не найден, заметка не записана"
    text, crlf, bom = read(hp)
    if MARK in text:
        return "заметка в HANDOFF.md уже есть"
    head = "## Заметки сессии"
    i = text.find(head)
    if i < 0:
        text = text.rstrip() + f"\n\n{head}\n{line}\n"
    else:
        cands = [x for x in (text.find("\n## ", i + len(head)), text.find("<!-- SNAPSHOT:BEGIN -->", i)) if x >= 0]
        j = min(cands) if cands else len(text)
        text = text[:i] + text[i:j].rstrip("\n") + "\n" + line + "\n\n" + text[j:].lstrip("\n")
    write(hp, text, crlf, bom)
    return "заметка добавлена в HANDOFF.md"


def write_diag(root, files):
    keys = re.compile(r"traceShown|failRepeat|factsReport|sxVerdict|CORE FAST-PATH|CAP_FASTPATH|sx_tools|backlogCall|searchOn|finalText|selfAnswer")
    out = []
    for f in files:
        if not f.exists():
            continue
        text, _, _ = read(f)
        out.append(f"=== {f.name} ===")
        out += [f"{i}: {ln.strip()[:200]}" for i, ln in enumerate(text.splitlines(), 1) if keys.search(ln)]
    path = root / "logs" / "stream_fix_diag.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def main():
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure:
        reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--check", action="store_true", help="показать результат каждой правки, ничего не менять")
    ap.add_argument("--cleanup", action="store_true", help="перенести временные скрипты и мусор из release в карантин")
    args = ap.parse_args()

    self_path = Path(__file__).resolve()
    root = Path(args.root) if args.root else self_path.parent
    src = root / "frontend" / "src"
    chat, app, pipeline = src / "agentChat.js", src / "App.jsx", src / "pipeline.js"
    print(f"Проект: {root}")
    for p in (chat, app, pipeline):
        if not p.exists():
            print(f"Не найден файл: {p}")
            sys.exit(1)
    node = shutil.which("node")
    if not node:
        print("node не найден: без проверки синтаксиса правки не применяются.")
        sys.exit(1)

    c_text, c_crlf, c_bom = read(chat)
    a_text, a_crlf, a_bom = read(app)
    p_text, p_crlf, p_bom = read(pipeline)
    ctx = {"root_posix": root.as_posix()}

    ok_before, out_before = js_syntax_ok(node, c_text)
    if not ok_before:
        print("agentChat.js не проходит проверку синтаксиса ещё до правок, ничего не меняю:\n" + tail(out_before, 6))
        sys.exit(1)

    new_c, rep = apply_steps(c_text, CHAT_STEPS, ctx, node)
    new_a, st_a, msg_a = patch_app(a_text)
    rep.append((st_a, msg_a))
    new_p, st_p, msg_p = patch_alias(p_text, node)
    rep.append((st_p, msg_p))

    print("\nРезультат по правкам:")
    for status, msg in rep:
        print(f"  [{status}] {msg}")
    warns = undeclared_report(new_c)
    if warns:
        print("\nВНИМАНИЕ: в agentChat.js остаётся риск ReferenceError:")
        for w in warns:
            print("  " + w)
    skipped = [m for s, m in rep if s == SKIP]
    if skipped or warns:
        print(f"\nНужные строки записаны в {write_diag(root, [chat, app])}. Если что-то пропущено, пришлите этот файл.")

    changed = [(chat, c_text, new_c), (app, a_text, new_a), (pipeline, p_text, new_p)]
    changed = [(f, o, n) for f, o, n in changed if o != n]

    if args.cleanup:
        cand = cleanup_candidates(root, self_path)
        print("\nУборка: в карантин " + ("будет перенесено" if args.check else "переносится") + f" {len(cand)}:")
        for p in cand:
            print("  " + str(p.relative_to(root)))

    if args.check:
        print("\nРежим --check: файлы не менялись.")
        return
    if not changed and not args.cleanup:
        print("\nМеняться нечему.")
        return

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = root / "logs" / f"stream_fix_backup_{ts}"
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (chat, app, pipeline):
        shutil.copy2(f, bdir / f.name)

    def rollback():
        for f in (chat, app, pipeline):
            shutil.copy2(bdir / f.name, f)

    for f, _, n in changed:
        crlf, bom = {chat: (c_crlf, c_bom), app: (a_crlf, a_bom), pipeline: (p_crlf, p_bom)}[f]
        write(f, n, crlf, bom)

    built = "сборка Vite не проверялась (нет frontend\\package.json)"
    npm = shutil.which("npm")
    if changed and (root / "frontend" / "package.json").exists():
        if not npm:
            rollback()
            print("npm не найден, а проверка сборки обязательна. Изменения отменены.")
            sys.exit(1)
        code, out = run([npm, "run", "build"], root / "frontend", 600)
        if code != 0:
            rollback()
            print("npm run build не прошёл, изменения отменены:\n" + tail(out, 25))
            sys.exit(1)
        built = "npm run build: ок"

    if args.cleanup:
        q = root / "logs" / f"quarantine_{ts}"
        q.mkdir(parents=True, exist_ok=True)
        for p in cleanup_candidates(root, self_path):
            shutil.move(str(p), str(q / p.name))
        print(f"Уборка: файлы перенесены в {q}")

    done = [m for s, m in rep if s == OK]
    if done:
        print("\n" + add_handoff_note(
            root,
            f"- {MARK}: B68 finalText, B69 мёртвый CORE FAST-PATH, B70 дубль директивы, B71 группы инструментов, B72 пропуск шага вместо обрыва, "
            "B73/B75/B76 факты (бэклог, папки, режим работы) в системном промпте, B74 нет веб-поиска для запросов о задачах, "
            "приведение имён аргументов к схеме. Не проверено в окне. Копии: `" + str(bdir.relative_to(root)) + "`."))

    print("\n=== Итог ===")
    print("Применено:\n  " + ("\n  ".join(done) if done else "ничего нового"))
    print(f"Проверено: синтаксис каждой правки, {built}.")
    print("Не проверено: поведение в окне. Копии исходников: " + str(bdir))

    if (root / "stream_status.py").exists():
        code, out = run([sys.executable, "stream_status.py"], root, 180)
        print("\nРеестр ядра (stream_status.py): " + ("обновлён" if code == 0 else "не обновился, код " + str(code) + "\n" + tail(out, 6)))
    if (root / "verify_python.py").exists():
        code, out = run([sys.executable, "verify_python.py"], root, 180)
        errors = [ln for ln in out.splitlines() if ln.startswith("E ")]
        print("\nКонтролёр verify_python.py (ошибки блокируют установку):")
        print("\n".join(errors) if errors else "  ошибок нет")

    print("\nДальше: git commit, затем python auto_builder.py. После установки в окне:")
    print("  «делай задачи из бэклога в работе все по очереди»")
    print("  Ожидается: нет ReferenceError; id задач и пути из блока фактов; заблокированный шаг пропускается; итог один раз.")


if __name__ == "__main__":
    try:
        main()
    except Fail as e:
        print(f"Остановлено: {e}")
        sys.exit(1)
