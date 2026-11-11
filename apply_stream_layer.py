# -*- coding: utf-8 -*-
r"""
apply_stream_layer.py - подключает к StreamXR слой СТРИМ на локальной модели (Ollama).

Что появляется:
  * frontend/src-tauri/src/local.rs   команды local_status, local_embed, local_chat (Ollama на 127.0.0.1)
  * frontend/src/streamLayer.js       поиск по опыту через эмбеддинги (bge-m3) и подбор роли локальной моделью
  * правки в pipeline.js, agentChat.js, lib.rs (точечные, по уникальным якорям)

Как работает в окне:
  запрос -> фильтр секретов -> СТРИМ (локально: похожие случаи из журнала, роль агента)
  -> облачная модель -> инструменты (файлы, MCP) -> подтверждения -> журнал.
  Если Ollama не запущена или что-то пошло не так, чат работает как раньше.

Запуск (PowerShell, из D:\XR\StreamXR):
    python apply_stream_layer.py            применить
    python apply_stream_layer.py --check    только проверить условия, ничего не менять

Скрипт повторно запускаемый: уже сделанное пропускает. Перед правкой кладёт копии в
logs\stream_layer_backup_<время>\, после правки гоняет проверки и при новой ошибке откатывает всё.
В конце добавляет заметку в HANDOFF.md (раздел «Заметки сессии»).
После успешного применения файл можно удалить или перенести из репозитория.
"""
import argparse
import datetime
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

MARK = "слой СТРИМ"

LOCAL_RS = r'''// Локальный рантайм (Ollama): состояние, эмбеддинги, чат. Всё остаётся на этом компьютере.
use serde::Serialize;
use serde_json::{json, Value};
use std::time::Duration;

const OLLAMA_BASE: &str = "http://127.0.0.1:11434";

fn client(secs: u64) -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .timeout(Duration::from_secs(secs))
        .no_proxy()
        .build()
        .map_err(|e| e.to_string())
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct LocalStatus {
    available: bool,
    models: Vec<String>,
    error: String,
}

fn down(error: String) -> LocalStatus {
    LocalStatus {
        available: false,
        models: vec![],
        error,
    }
}

async fn status_inner() -> LocalStatus {
    let c = match client(3) {
        Ok(c) => c,
        Err(e) => return down(e),
    };
    let resp = match c.get(format!("{OLLAMA_BASE}/api/tags")).send().await {
        Ok(r) => r,
        Err(e) => return down(format!("Ollama не отвечает: {e}")),
    };
    if !resp.status().is_success() {
        return down(format!("Ollama: HTTP {}", resp.status()));
    }
    let v: Value = resp.json().await.unwrap_or(Value::Null);
    let mut models: Vec<String> = v["models"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(|m| m["name"].as_str().map(|s| s.to_string()))
                .collect()
        })
        .unwrap_or_default();
    models.sort();
    LocalStatus {
        available: true,
        models,
        error: String::new(),
    }
}

#[tauri::command]
pub async fn local_status() -> Result<LocalStatus, String> {
    Ok(status_inner().await)
}

#[tauri::command]
pub async fn local_embed(model: String, texts: Vec<String>) -> Result<Vec<Vec<f32>>, String> {
    if texts.is_empty() {
        return Ok(vec![]);
    }
    let c = client(60)?;
    let resp = c
        .post(format!("{OLLAMA_BASE}/api/embed"))
        .json(&json!({ "model": model, "input": texts }))
        .send()
        .await
        .map_err(|e| format!("Локальная модель недоступна: {e}"))?;
    let status = resp.status();
    let body = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        let short: String = body.chars().take(300).collect();
        return Err(format!("Ollama: HTTP {status} {short}"));
    }
    let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
    let rows = v["embeddings"].as_array().ok_or("В ответе нет embeddings.")?;
    let mut out: Vec<Vec<f32>> = Vec::with_capacity(rows.len());
    for row in rows {
        let vec: Vec<f32> = row
            .as_array()
            .map(|r| r.iter().filter_map(|x| x.as_f64().map(|f| f as f32)).collect())
            .unwrap_or_default();
        out.push(vec);
    }
    Ok(out)
}

#[tauri::command]
pub async fn local_chat(
    model: String,
    messages: Vec<Value>,
    json_mode: bool,
) -> Result<String, String> {
    let c = client(90)?;
    let mut body = json!({
        "model": model,
        "messages": messages,
        "stream": false,
        "think": false,
        "options": { "temperature": 0.1, "num_ctx": 4096, "num_predict": 300 }
    });
    if json_mode {
        body["format"] = json!("json");
    }
    for attempt in 0..2 {
        let resp = c
            .post(format!("{OLLAMA_BASE}/api/chat"))
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("Локальная модель недоступна: {e}"))?;
        let status = resp.status();
        let text = resp.text().await.map_err(|e| e.to_string())?;
        if status.is_success() {
            let v: Value = serde_json::from_str(&text).map_err(|e| format!("Неверный ответ: {e}"))?;
            return Ok(v["message"]["content"].as_str().unwrap_or("").to_string());
        }
        if attempt == 0 && text.contains("think") {
            // модель не поддерживает режим размышления: повторяем без параметра
            if let Some(o) = body.as_object_mut() {
                o.remove("think");
            }
            continue;
        }
        let short: String = text.chars().take(300).collect();
        return Err(format!("Ollama: HTTP {status} {short}"));
    }
    Err("Локальная модель не ответила.".into())
}
'''

STREAM_JS = r'''// Слой СТРИМ: локальная модель (Ollama) работает до обращения к облачной.
// Всё происходит на этом компьютере. Любая ошибка тихо возвращает обычный поиск по опыту.
import { invoke } from '@tauri-apps/api/core';
import { isGood, isBad, experienceBlock, roleTextFor, roleTextById } from './pipeline';

const CFG_KEY = 'streamxr.stream';
const DEFAULTS = { enabled: true, embedModel: 'bge-m3', routeModel: '' };
const PREFERRED_ROUTE = ['qwen3.5', 'stream-1'];

const ROLES = {
  unreal: 'сцены, акторы и инструменты Unreal Engine',
  'mcp-connectors': 'подключение Blender, Figma и других программ по MCP',
  'rust-tauri': 'Rust и Tauri',
  'react-ui': 'интерфейс на React, стили, панели',
  providers: 'провайдеры ИИ, GigaChat, RouterAPI, промпты',
  'stream-model': 'журнал опыта и обучение модели СТРИМ',
  release: 'сборка, версия, установщик',
  backlog: 'бэклог и продолжение работы',
};

export function streamConfig() {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(CFG_KEY) || '{}') };
  } catch {
    return { ...DEFAULTS };
  }
}

export function setStreamConfig(patch) {
  try {
    localStorage.setItem(CFG_KEY, JSON.stringify({ ...streamConfig(), ...patch }));
  } catch { /* настройки не критичны */ }
}

const withTimeout = (p, ms) => Promise.race([
  p,
  new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms)),
]);

let stateCache = { t: 0, v: null };
let warned = false;

export async function localState() {
  if (stateCache.v && Date.now() - stateCache.t < 30000) return stateCache.v;
  let v;
  try {
    v = await withTimeout(invoke('local_status'), 4000);
  } catch (e) {
    v = { available: false, models: [], error: String(e) };
  }
  stateCache = { t: Date.now(), v };
  return v;
}

function findModel(models, wanted) {
  if (!wanted) return '';
  return (models || []).find((m) => m === wanted || m.startsWith(`${wanted}:`) || m.startsWith(wanted)) || '';
}

function pickRouteModel(models, cfg) {
  const own = findModel(models, cfg.routeModel);
  if (own) return own;
  for (const name of PREFERRED_ROUTE) {
    const hit = findModel(models, name);
    if (hit) return hit;
  }
  return '';
}

function cosine(a, b) {
  if (!a || !b || a.length === 0 || a.length !== b.length) return 0;
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (let i = 0; i < a.length; i += 1) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  return na && nb ? dot / Math.sqrt(na * nb) : 0;
}

// Векторы живут в памяти до перезапуска; при старте считаются заново только для недавних случаев.
const vecs = new Map();
const keyOf = (model, c) => `${model}|${c.id}|${String(c.text).length}`;

async function semanticSimilar(text, cases, model, { good = 3, bad = 2, min = 0.5, maxCases = 200 } = {}) {
  const pool = (cases || [])
    .filter((c) => c.text && (isGood(c) || isBad(c)))
    .sort((a, b) => b.t - a.t)
    .slice(0, maxCases);
  if (pool.length === 0) return { good: [], bad: [], pool: 0 };
  const need = pool.filter((c) => !vecs.has(keyOf(model, c)));
  const texts = [text, ...need.map((c) => String(c.text).slice(0, 1000))];
  const out = await withTimeout(invoke('local_embed', { model, texts }), 45000);
  if (!Array.isArray(out) || out.length !== texts.length) throw new Error('неверный ответ эмбеддингов');
  need.forEach((c, i) => vecs.set(keyOf(model, c), out[i + 1]));
  const q = out[0];
  const scored = pool
    .map((c) => ({ c, s: cosine(q, vecs.get(keyOf(model, c))) }))
    .filter((x) => x.s >= min)
    .sort((a, b) => b.s - a.s);
  return {
    good: scored.filter(({ c }) => isGood(c) && !isBad(c)).slice(0, good).map((x) => x.c),
    bad: scored.filter(({ c }) => isBad(c)).slice(0, bad).map((x) => x.c),
    pool: pool.length,
  };
}

function mergeCases(first, second, limit) {
  const seen = new Set();
  const out = [];
  for (const c of [...first, ...second]) {
    if (seen.has(c.id)) continue;
    seen.add(c.id);
    out.push(c);
    if (out.length >= limit) break;
  }
  return out;
}

async function routeRole(text, model) {
  const list = Object.entries(ROLES).map(([id, d]) => `- ${id}: ${d}`).join('\n');
  const messages = [
    {
      role: 'system',
      content: `Ты маршрутизатор запросов. Выбери одну роль из списка или none, если ни одна не подходит. Ответь только JSON вида {"role":"<id>"}.\nРоли:\n${list}`,
    },
    { role: 'user', content: String(text).slice(0, 1500) },
  ];
  const raw = await withTimeout(invoke('local_chat', { model, messages, jsonMode: true }), 40000);
  const m = String(raw).match(/\{[\s\S]*\}/);
  if (!m) return null;
  let id = '';
  try { id = String(JSON.parse(m[0]).role || ''); } catch { return null; }
  return ROLES[id] ? id : null;
}

/**
 * Готовит запрос к облачной модели с помощью локальной.
 * Возвращает { experience, roleText, notes }. roleText undefined: роль подберёт обычная логика.
 */
export async function prepareWithStream({ text, cases, lexical }) {
  const result = { experience: experienceBlock(lexical), roleText: undefined, notes: [] };
  const cfg = streamConfig();
  if (!cfg.enabled) return result;

  const st = await localState();
  if (!st.available) {
    if (!warned) {
      warned = true;
      result.notes.push('локальный слой выключен: Ollama не отвечает, использован обычный поиск по опыту');
    }
    return result;
  }
  warned = false;

  const embedModel = findModel(st.models, cfg.embedModel);
  if (embedModel) {
    try {
      const sem = await semanticSimilar(text, cases, embedModel);
      const merged = {
        good: mergeCases(sem.good, lexical.good, 3),
        bad: mergeCases(sem.bad, lexical.bad, 2),
      };
      result.experience = experienceBlock(merged);
      if (sem.good.length + sem.bad.length > 0) {
        result.notes.push(`опыт найден локально (${embedModel}): удачных ${sem.good.length}, неудачных ${sem.bad.length}`);
      }
    } catch { /* остаётся обычный поиск */ }
  }

  if (!roleTextFor(text) && String(text).length >= 15) {
    const routeModel = pickRouteModel(st.models, cfg);
    if (routeModel) {
      try {
        const id = await routeRole(text, routeModel);
        if (id) {
          const body = roleTextById(id);
          if (body) {
            result.roleText = body;
            result.notes.push(`роль «${id}» выбрана локальной моделью ${routeModel}`);
          }
        }
      } catch { /* роль подберёт обычная логика */ }
    }
  }
  return result;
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
    except Exception as e:
        return 99, f"(не удалось запустить: {e})"


def tail(s, n=12):
    return "\n".join(s.splitlines()[-n:])


def run_checks(root, js_files):
    """Возвращает список (имя, код, вывод)."""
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


def add_handoff_note(root, lines):
    hp = root / "HANDOFF.md"
    if not hp.exists():
        return "HANDOFF.md не найден, заметка не записана"
    text, crlf, bom = read(hp)
    if MARK in text:
        return "заметка в HANDOFF.md уже есть"
    head = "## Заметки сессии"
    i = text.find(head)
    if i < 0:
        text = text.rstrip() + f"\n\n{head}\n" + "\n".join(lines) + "\n"
    else:
        j_candidates = [x for x in (text.find("\n## ", i + len(head)), text.find("<!-- SNAPSHOT:BEGIN -->", i)) if x >= 0]
        j = min(j_candidates) if j_candidates else len(text)
        section = text[i:j].rstrip("\n")
        text = text[:i] + section + "\n" + "\n".join(lines) + "\n\n" + text[j:].lstrip("\n")
    write(hp, text, crlf, bom)
    return "заметка добавлена в HANDOFF.md"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None, help="папка проекта (по умолчанию - где лежит скрипт)")
    ap.add_argument("--check", action="store_true", help="только проверить условия")
    args = ap.parse_args()

    root = Path(args.root) if args.root else Path(__file__).resolve().parent
    fe = root / "frontend"
    src = fe / "src"
    rs = fe / "src-tauri" / "src"
    pipeline, agent, lib = src / "pipeline.js", src / "agentChat.js", rs / "lib.rs"
    stream_js, local_rs = src / "streamLayer.js", rs / "local.rs"

    print(f"Проект: {root}")
    missing = [str(p) for p in (pipeline, agent, lib) if not p.exists()]
    if missing:
        print("Не найдены файлы:\n  " + "\n  ".join(missing))
        sys.exit(1)

    p_text, p_crlf, p_bom = read(pipeline)
    a_text, a_crlf, a_bom = read(agent)
    l_text, l_crlf, l_bom = read(lib)

    new_p, new_a, new_l = p_text, a_text, l_text
    todo = []

    # --- pipeline.js: экспорт оценки случая и выбор роли по id ---
    if "export function isGood(" not in new_p:
        new_p = replace_once(new_p, "function isGood(c) {", "export function isGood(c) {", "pipeline.js isGood")
        new_p = replace_once(new_p, "function isBad(c) {", "export function isBad(c) {", "pipeline.js isBad")
        todo.append("pipeline.js: экспорт isGood/isBad")
    if "export function roleTextById(" not in new_p:
        role_fn = (
            "/** Текст роли по идентификатору (для выбора роли локальной моделью). */\n"
            "export function roleTextById(id) {\n"
            "  const key = Object.keys(ROLE_FILES).find((p) => p.endsWith('/' + id + '.md'));\n"
            "  const body = key ? String(ROLE_FILES[key]) : '';\n"
            "  return body.length > 2500 ? body.slice(0, 2500) : body;\n"
            "}\n\n"
        )
        new_p = replace_once(new_p, "export function buildSystem({", role_fn + "export function buildSystem({",
                             "pipeline.js buildSystem")
        todo.append("pipeline.js: roleTextById")

    # --- agentChat.js: вызов слоя СТРИМ ---
    if "prepareWithStream" not in new_a:
        new_a = replace_once(new_a, "} from './pipeline';\n",
                             "} from './pipeline';\nimport { prepareWithStream } from './streamLayer';\n",
                             "agentChat.js import")
        old = (
            "    const experience = experienceBlock(findSimilar(clean, foldJournal(events)));\n"
            "    const system = buildSystem({ toolsText: sum.text, experience, project: projectName, mode: modeLabel, roots, request: clean });\n"
        )
        new = (
            "    const known = foldJournal(events);\n"
            "    const prep = await prepareWithStream({ text: clean, cases: known, lexical: findSimilar(clean, known) });\n"
            "    if (prep.notes.length) append({ role: 'system', content: `СТРИМ: ${prep.notes.join('; ')}.` });\n"
            "    const system = buildSystem({ toolsText: sum.text, experience: prep.experience, roleText: prep.roleText, project: projectName, mode: modeLabel, roots, request: clean });\n"
        )
        new_a = replace_once(new_a, old, new, "agentChat.js run")
        todo.append("agentChat.js: вызов prepareWithStream")

    # --- lib.rs: модуль и регистрация команд ---
    if "mod local;" not in new_l:
        new_l = replace_once(new_l, "mod mcp;\n", "mod local;\nmod mcp;\n", "lib.rs mod")
        todo.append("lib.rs: mod local")
    if "local::local_status" not in new_l:
        m = re.search(r"\n(\s*)journal_info,\n", new_l)
        if not m or len(re.findall(r"\n\s*journal_info,\n", new_l)) != 1:
            raise Fail("lib.rs: не найдена единственная строка journal_info в generate_handler!")
        ind = m.group(1)
        add = f"\n{ind}journal_info,\n{ind}local::local_status,\n{ind}local::local_embed,\n{ind}local::local_chat,\n"
        new_l = new_l[:m.start()] + add + new_l[m.end():]
        todo.append("lib.rs: регистрация local_status, local_embed, local_chat")

    if not local_rs.exists():
        todo.append("local.rs: новый файл")
    if not stream_js.exists():
        todo.append("streamLayer.js: новый файл")

    if not todo:
        print("Всё уже применено, делать нечего.")
        note = add_handoff_note(root, [])
        return
    print("Будет сделано:\n  " + "\n  ".join(todo))
    if args.check:
        print("Режим --check: файлы не менялись.")
        return

    # --- базовые проверки до правки ---
    js_files = [pipeline, agent]
    base = run_checks(root, js_files)
    base_ok = {n: c == 0 for n, c, _ in base}

    # --- резервные копии ---
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = root / "logs" / f"stream_layer_backup_{ts}"
    bdir.mkdir(parents=True, exist_ok=True)
    for p in (pipeline, agent, lib):
        shutil.copy2(p, bdir / p.name)
    created = []

    def rollback():
        for p in (pipeline, agent, lib):
            shutil.copy2(bdir / p.name, p)
        for p in created:
            if p.exists():
                p.unlink()

    try:
        write(pipeline, new_p, p_crlf, p_bom)
        write(agent, new_a, a_crlf, a_bom)
        write(lib, new_l, l_crlf, l_bom)
        if not local_rs.exists():
            write(local_rs, LOCAL_RS, l_crlf)
            created.append(local_rs)
        if not stream_js.exists():
            write(stream_js, STREAM_JS, p_crlf)
            created.append(stream_js)
    except Exception as e:
        rollback()
        print(f"Ошибка записи: {e}. Всё возвращено из копии {bdir}.")
        sys.exit(1)

    # --- проверки после правки ---
    after = run_checks(root, js_files + ([stream_js] if stream_js.exists() else []))
    broken = [(n, c, o) for n, c, o in after if c != 0 and base_ok.get(n, True)]
    if broken:
        rollback()
        print("\nПроверки не прошли, изменения отменены (файлы возвращены из копии):")
        for n, c, o in broken:
            print(f"\n--- {n} (код {c}) ---\n{tail(o, 25)}")
        sys.exit(1)

    # --- журнал роли и заметка в handoff ---
    log_state = "не записано"
    if (root / "agent_log.py").exists():
        code, _ = run([sys.executable, "agent_log.py", "add", "--role", "stream-model",
                       "--task", "Слой СТРИМ: локальный поиск по опыту и подбор роли через Ollama"], root, 60)
        log_state = "записано" if code == 0 else "не записано (формат вызова agent_log.py другой)"
    note = add_handoff_note(root, [
        f"- {MARK}: `frontend/src/streamLayer.js` и `frontend/src-tauri/src/local.rs`. Перед облачной моделью запрос проходит локальный слой: "
        "похожие случаи из журнала ищутся эмбеддингами (bge-m3 в Ollama), роль из `agents/*.md` при необходимости подбирает локальная модель "
        "(qwen3.5, иначе stream-1). Настройки в localStorage `streamxr.stream`: enabled, embedModel, routeModel. Ollama не запущена: чат работает как раньше. "
        "Rust не компилировался, поведение с запущенной Ollama не проверено. Копии: `" + str(bdir.relative_to(root)) + "`."
    ])

    print("\n=== Итог ===")
    print("Изменено:\n  " + "\n  ".join(todo))
    print("Проверено:")
    for n, c, _ in after:
        mark = "ок" if c == 0 else ("замечания были и до правки" if not base_ok.get(n, True) else "ошибка")
        print(f"  {n}: {mark}")
    print("Не проверено: компиляция Rust, работа с запущенной Ollama, поведение в окне.")
    print(f"agent_log: {log_state}; {note}")
    print(f"Копии исходников: {bdir}")
    print("Дальше: git-коммит как точка отката, затем python auto_builder.py. Ошибки сборки читать из BUILD_LOG.txt.")


if __name__ == "__main__":
    try:
        main()
    except Fail as e:
        print(f"Остановлено: {e}")
        sys.exit(1)
