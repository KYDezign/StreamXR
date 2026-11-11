# -*- coding: utf-8 -*-
r"""
apply_tool_parse_fix.py - чинит выполнение вызовов инструментов в чате StreamXR.

Проблема: GigaChat оформляет вызов XML-тегами (<tool_calls><invoke name="fs_write">...),
а приложение ждёт блок ```tool с JSON. Вызов не распознаётся, файл не создаётся,
а модель пишет «файл создан».

Что делает:
  * pipeline.js: разбор XML-формата (<invoke>/<parameter>, <tool_call>{json}</tool_call>),
    определение программы по имени инструмента, признаки нераспознанной разметки и ложного «создано»
  * agentChat.js: при нераспознанной разметке один раз просит повторить блоком tool;
    если модель заявляет «создано», а инструменты в этом запросе не вызывались, пишет предупреждение
  * streamLayer.js (если есть): локальная модель выбирает роль строже, общие вопросы без роли

Запуск (PowerShell, из D:\XR\StreamXR):
    python apply_tool_parse_fix.py --check     проверить условия
    python apply_tool_parse_fix.py             применить

Повторно запускаемый. Копии: logs\tool_parse_backup_<время>\. После правки гоняет проверки
и при новой ошибке откатывает. В конце пишет заметку в HANDOFF.md.
"""
import argparse
import datetime
import shutil
import subprocess
import sys
from pathlib import Path

MARK = "разбор XML-вызовов"

PIPELINE_BLOCK = r'''// ---------- запасные форматы вызовов ----------
// Часть моделей (GigaChat и др.) оформляет вызов XML-тегами вместо блока tool.
const XML_MARK = /<\s*(?:tool_calls|tool_call|invoke|function_call)\b/i;
export const TOOL_MARKUP = /<\s*\/?\s*(?:tool_calls?|invoke|function_call|parameter)\b/i;
export const hasToolMarkup = (t) => TOOL_MARKUP.test(String(t || ''));

const ACTION_CLAIM = /(?:^|[^а-яё])(?:создан[аоы]?|создал[аи]?|записан[аоы]?|записал[аи]?|сохранён|сохранен[аоы]?|сохранил[аи]?|удалён|удален[аоы]?|удалил[аи]?|изменён|изменен[аоы]?|изменил[аи]?|переименован[аоы]?)(?![а-яё])/i;
export const claimsAction = (t) => ACTION_CLAIM.test(String(t || ''));

const WRITE_TOOLS = new Set(['fs_write', 'fs_edit', 'fs_mkdir', 'fs_delete']);
/** Был ли в недавних событиях журнала успешный вызов, меняющий файлы. */
export function recentWriteOk(events) {
  return (events || []).slice(-40).some((e) => e && e.type === 'exec' && e.status === 'ok' && WRITE_TOOLS.has(e.tool));
}

export function formatNudge() {
  return 'Твой вызов инструмента не распознан, действие НЕ выполнено. Ответь ТОЛЬКО блоком tool, без XML-тегов, например:\n'
    + '```tool\n{"calls":[{"connector":"files","tool":"fs_write","arguments":{"path":"D:/папка/файл.txt","content":"текст"}}]}\n```';
}

function xmlValue(raw, isString) {
  if (isString) return raw;
  const s = raw.trim();
  if (s === 'true') return true;
  if (s === 'false') return false;
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  if (/^[[{]/.test(s)) {
    const v = tryJson(s);
    if (v !== null) return v;
  }
  return raw;
}

function splitToolName(name) {
  const n = String(name || '').trim();
  const dot = n.match(/^([A-Za-z0-9_-]+)[.:]([A-Za-z0-9_]+)$/);
  if (dot) return { connector: dot[1], tool: dot[2] };
  return { connector: n.startsWith('fs_') ? 'files' : (n === 'shell_run' ? 'shell' : ''), tool: n };
}

function parseXmlCalls(t) {
  const first = t.search(XML_MARK);
  if (first < 0) return null;
  const list = [];
  const invokeRe = /<invoke\s+name\s*=\s*["']([^"']+)["']\s*>([\s\S]*?)<\/invoke>/gi;
  let m;
  while ((m = invokeRe.exec(t)) !== null) {
    const args = {};
    const paramRe = /<parameter\s+name\s*=\s*["']([^"']+)["']([^>]*)>([\s\S]*?)<\/parameter>/gi;
    let p;
    while ((p = paramRe.exec(m[2])) !== null) {
      args[p[1]] = xmlValue(p[3], /string\s*=\s*["']true["']/i.test(p[2]));
    }
    list.push({ ...splitToolName(m[1]), arguments: args });
  }
  const callRe = /<tool_call>\s*([\s\S]*?)\s*<\/tool_call>/gi;
  while ((m = callRe.exec(t)) !== null) {
    const o = tryJson(m[1]);
    const name = o && (o.name || o.tool);
    if (typeof name === 'string' && name) {
      const a = o.arguments || o.parameters || {};
      list.push({ ...splitToolName(name), arguments: a && typeof a === 'object' && !Array.isArray(a) ? a : {} });
    }
  }
  const calls = normalizeCalls({ calls: list });
  return calls ? { calls, before: t.slice(0, first).trim() } : null;
}

/** Если у вызова нет программы, ищет её по имени инструмента среди подключённых. */
export function resolveConnector(call, toolsBy) {
  if (call.connector) return call;
  const hit = Object.keys(toolsBy || {}).find((id) => (toolsBy[id] || []).some((t) => t.name === call.tool));
  return hit ? { ...call, connector: hit } : call;
}

'''


class Fail(Exception):
    pass


def read(p):
    raw = p.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    crlf = "\r\n" in text
    return text.replace("\r\n", "\n"), crlf, bom


def write(p, text, crlf, bom=False):
    if crlf:
        text = text.replace("\n", "\r\n")
    p.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise Fail(f"{label}: якорь найден {n} раз(а), нужен ровно 1. Файл изменён после последней проверки.")
    return text.replace(old, new)


def run(cmd, cwd, timeout=300):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 99, f"(не удалось запустить: {e})"


def tail(s, n=12):
    return "\n".join(s.splitlines()[-n:])


def run_checks(root, js_files):
    res = []
    node = shutil.which("node")
    if node:
        for f in js_files:
            code, out = run([node, "--check", str(f)], root, 60)
            res.append((f"node --check {f.name}", code, out))
    for script in ("verify_python.py", "check_project.py"):
        if (root / script).exists():
            code, out = run([sys.executable, script], root)
            res.append((script, code, out))
    return res


def add_handoff_note(root, text_line):
    hp = root / "HANDOFF.md"
    if not hp.exists():
        return "HANDOFF.md не найден, заметка не записана"
    text, crlf, bom = read(hp)
    if MARK in text:
        return "заметка в HANDOFF.md уже есть"
    head = "## Заметки сессии"
    i = text.find(head)
    if i < 0:
        text = text.rstrip() + f"\n\n{head}\n{text_line}\n"
    else:
        cands = [x for x in (text.find("\n## ", i + len(head)), text.find("<!-- SNAPSHOT:BEGIN -->", i)) if x >= 0]
        j = min(cands) if cands else len(text)
        section = text[i:j].rstrip("\n")
        text = text[:i] + section + "\n" + text_line + "\n\n" + text[j:].lstrip("\n")
    write(hp, text, crlf, bom)
    return "заметка добавлена в HANDOFF.md"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    root = Path(args.root) if args.root else Path(__file__).resolve().parent
    src = root / "frontend" / "src"
    pipeline, agent, stream_js = src / "pipeline.js", src / "agentChat.js", src / "streamLayer.js"
    print(f"Проект: {root}")
    for p in (pipeline, agent):
        if not p.exists():
            print(f"Не найден файл: {p}")
            sys.exit(1)

    p_text, p_crlf, p_bom = read(pipeline)
    a_text, a_crlf, a_bom = read(agent)
    new_p, new_a = p_text, a_text
    new_s, s_crlf, s_bom = (None, False, False)
    todo = []

    # --- pipeline.js ---
    if "function parseXmlCalls(" not in new_p:
        anchor = "/** Ищет в ответе блок с вызовами. Возвращает { calls, before } или null, если это обычный ответ. */"
        new_p = replace_once(new_p, anchor, PIPELINE_BLOCK + anchor, "pipeline.js блок разбора")
        old_tail = "    if (calls) return { calls, before: '' };\n  }\n  return null;\n}"
        new_tail = "    if (calls) return { calls, before: '' };\n  }\n  return parseXmlCalls(t);\n}"
        new_p = replace_once(new_p, old_tail, new_tail, "pipeline.js parseToolCalls")
        todo.append("pipeline.js: разбор XML-вызовов, resolveConnector, признаки разметки и ложного «создано»")

    # --- agentChat.js ---
    if "formatRetried" not in new_a:
        new_a = replace_once(
            new_a,
            "  FILE_INTENT, REFUSAL, TOOL_REMINDER, refusalNudge, trimMessages,\n} from './pipeline';",
            "  FILE_INTENT, REFUSAL, TOOL_REMINDER, refusalNudge, trimMessages,\n"
            "  resolveConnector, hasToolMarkup, claimsAction, recentWriteOk, formatNudge,\n} from './pipeline';",
            "agentChat.js import")
        new_a = replace_once(
            new_a, "    let emptyRetried = false;\n",
            "    let emptyRetried = false;\n    let formatRetried = false;\n    let executed = 0;\n",
            "agentChat.js счётчики")
        new_a = replace_once(
            new_a, "      if (!parsed) {\n        const stuck = parseToolCalls(reply.text);\n",
            "      if (!parsed && hasToolMarkup(reply.text) && !formatRetried && iter < MAX_ITER) {\n"
            "        // вызов оформлен в непонятном формате: один раз просим повторить блоком tool\n"
            "        formatRetried = true;\n"
            "        msgs.push({ role: 'assistant', content: reply.text });\n"
            "        msgs.push({ role: 'user', content: formatNudge() });\n"
            "        continue;\n"
            "      }\n"
            "      if (!parsed) {\n        const stuck = parseToolCalls(reply.text);\n",
            "agentChat.js повтор формата")
        new_a = replace_once(
            new_a,
            "        const finalText = stuck ? (stuck.before || 'Модель не смогла завершить ответ: исчерпан лимит вызовов.') : reply.text;\n",
            "        const finalText = stuck ? (stuck.before || 'Модель не смогла завершить ответ: исчерпан лимит вызовов.') : reply.text;\n"
            "        if (executed === 0 && claimsAction(finalText) && !recentWriteOk(events)) {\n"
            "          append({ role: 'system', content: 'В этом запросе инструменты не вызывались: подтверждения, что файл создан или изменён, нет. Проверьте результат сами или повторите запрос.' });\n"
            "        }\n",
            "agentChat.js предупреждение")
        new_a = replace_once(
            new_a, "      await log(turnId, 'plan', { steps: parsed.calls.map(",
            "      parsed.calls = parsed.calls.map((c) => resolveConnector(c, toolsBy));\n"
            "      await log(turnId, 'plan', { steps: parsed.calls.map(",
            "agentChat.js resolveConnector")
        new_a = replace_once(
            new_a, "        results.push(r);\n", "        results.push(r);\n        executed += 1;\n",
            "agentChat.js executed")
        todo.append("agentChat.js: повтор при нераспознанной разметке, предупреждение о ложном «создано»")

    # --- streamLayer.js (необязательно) ---
    if stream_js.exists():
        s_text, s_crlf, s_bom = read(stream_js)
        old = "Выбери одну роль из списка или none, если ни одна не подходит."
        new = ("Выбери одну роль из списка только если запрос явно относится к её теме. "
               "Общие вопросы, проверка связи, просьбы создать или прочитать файл, обычный разговор: none.")
        if old in s_text:
            new_s = replace_once(s_text, old, new, "streamLayer.js подсказка маршрутизатора")
            todo.append("streamLayer.js: выбор роли строже")

    if not todo:
        print("Всё уже применено, делать нечего.")
        return
    print("Будет сделано:\n  " + "\n  ".join(todo))
    if args.check:
        print("Режим --check: файлы не менялись.")
        return

    js_files = [pipeline, agent] + ([stream_js] if stream_js.exists() else [])
    base_ok = {n: c == 0 for n, c, _ in run_checks(root, js_files)}

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = root / "logs" / f"tool_parse_backup_{ts}"
    bdir.mkdir(parents=True, exist_ok=True)
    saved = [pipeline, agent] + ([stream_js] if stream_js.exists() else [])
    for p in saved:
        shutil.copy2(p, bdir / p.name)

    def rollback():
        for p in saved:
            shutil.copy2(bdir / p.name, p)

    try:
        write(pipeline, new_p, p_crlf, p_bom)
        write(agent, new_a, a_crlf, a_bom)
        if new_s is not None:
            write(stream_js, new_s, s_crlf, s_bom)
    except OSError as e:
        rollback()
        print(f"Ошибка записи: {e}. Всё возвращено из копии {bdir}.")
        sys.exit(1)

    after = run_checks(root, js_files)
    broken = [(n, c, o) for n, c, o in after if c != 0 and base_ok.get(n, True)]
    if broken:
        rollback()
        print("\nПроверки не прошли, изменения отменены (файлы возвращены из копии):")
        for n, c, o in broken:
            print(f"\n--- {n} (код {c}) ---\n{tail(o, 25)}")
        sys.exit(1)

    note = add_handoff_note(
        root,
        f"- {MARK}: `pipeline.js` понимает вызовы в XML (`<invoke name=...><parameter ...>`, `<tool_call>{{json}}</tool_call>`) "
        "и определяет программу по имени инструмента. `agentChat.js`: при нераспознанной разметке один раз просит блок tool; "
        "если модель пишет «создано», а инструменты не вызывались, выводится предупреждение. Причина: GigaChat не следовал формату блока tool, "
        "файл не создавался. Не проверено в окне. Копии: `" + str(bdir.relative_to(root)) + "`.")

    print("\n=== Итог ===")
    print("Изменено:\n  " + "\n  ".join(todo))
    print("Проверено:")
    for n, c, _ in after:
        mark = "ок" if c == 0 else ("замечания были и до правки" if not base_ok.get(n, True) else "ошибка")
        print(f"  {n}: {mark}")
    print("Не проверено: сборка Vite и поведение в окне (запись файла через подтверждение).")
    print(note)
    print(f"Копии исходников: {bdir}")
    print("Дальше: python auto_builder.py, затем в чате: «создай файл D:/XR/StreamXR/test_file.txt с текстом привет».")
    print("Должна появиться карточка «Модель хочет изменить» с кнопкой «Разрешить».")


if __name__ == "__main__":
    try:
        main()
    except Fail as e:
        print(f"Остановлено: {e}")
        sys.exit(1)
