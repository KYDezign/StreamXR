#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Автономная связь СТРИМ <-> внешний ИИ (MCP).

  python mcp_autolink.py          -> раздел в UI + автономность + сборка + установка
  python mcp_autolink.py --check  -> только диагностика, без изменений
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from repo_root import repository_root
ROOT = repository_root()
FRONT = ROOT / "frontend"
SRC = FRONT / "src"
APP = SRC / "App.jsx"
TAURI = FRONT / "src-tauri"
REL = ROOT / "release"
SERVER = ROOT / "tools" / "streamxr_mcp_server.js"
CONFIG = ROOT / "mcp_qwen.json"
PROFILE = Path(os.environ.get("APPDATA", "")) / "com.streamxr.desktop"
BRIDGE = PROFILE / "mcp"
MARK = "SX_MCP_LINK_V1"
NOTES = []

CONST_ANCHOR = "const IN_TAURI = typeof window !== 'undefined' && 'TAURI_INTERNALS' in window;"
CONST_ADD = """
// SX_MCP_LINK_V1: конфигурация внешнего MCP-клиента
const MCP_CLIENT_CONFIG = JSON.stringify({
  mcpServers: { streamxr: { command: 'node', args: [__SX_SERVER__] } },
}, null, 2);
"""

PANEL = """function McpLinkPanel({ link, onToggle, stats, project, model, configured, onAuto, config }) {
  const [copied, setCopied] = useState('');
  async function copy() {
    try { await navigator.clipboard.writeText(config); setCopied('JSON скопирован'); }
    catch (e) { setCopied('Выдели текст ниже и нажми Ctrl+C'); }
  }
  const ready = Boolean(project && model && configured);
  return (
    <div className="section">
      <h2>Связь с ИИ</h2>
      <div className="conn">
        <div className="conn-head">
          <span className={`dot ${link && ready ? 'ok' : ''}`}>Мост поручений</span>
          <em>{link ? (ready ? 'готов принимать' : 'включён, ждёт настройки') : 'выключен'}</em>
        </div>
        <p className="hint">Внешний ИИ ставит поручения в очередь. СТРИМ забирает их сам каждые 2 секунды, выполняет и возвращает результат.</p>
        <label className="auto-conn">
          <input type="checkbox" checked={link} onChange={(e) => onToggle(e.target.checked)} />
          Автономная связь: принимать поручения без подтверждений
        </label>
        <div className="conn-row" style={{ marginTop: 10 }}>
          <button onClick={onAuto}>Автонастройка</button>
          <button className="ghost" onClick={copy}>Скопировать JSON</button>
        </div>
        {copied && <div className="note">{copied}</div>}
      </div>
      <div className="conn" style={{ marginTop: 12 }}>
        <div className="conn-head"><span className="dot">Состояние</span></div>
        <ul className="list">
          <li><span>Проект</span><em>{project ? project.name : 'не выбран'}</em></li>
          <li><span>Модель</span><em>{model || 'не выбрана'}</em></li>
          <li><span>Ключ провайдера</span><em>{configured ? 'задан' : 'не задан'}</em></li>
          <li><span>Опросов очереди</span><em>{stats.polls}</em></li>
          <li><span>Принято поручений</span><em>{stats.jobs}</em></li>
          <li><span>Завершено</span><em>{stats.done}</em></li>
          <li><span>Последнее</span><em>{stats.last || '—'}</em></li>
        </ul>
        {stats.error && <div className="note">{stats.error}</div>}
      </div>
      <div className="conn" style={{ marginTop: 12 }}>
        <div className="conn-head"><span className="dot">Подключение клиента</span></div>
        <p className="hint">Qwen: Настройки → MCP → Добавить с использованием JSON.</p>
        <pre className="sx-pre">{config}</pre>
      </div>
    </div>
  );
}

"""

STATE_ANCHOR = "  const [panelOn, setPanelOn] = useState(true);"
STATE_ADD = """
  const [mcpLink, setMcpLink] = useState(() => load('streamxr.mcpLink', true));
  const [mcpStats, setMcpStats] = useState({ polls: 0, jobs: 0, done: 0, last: '', error: '' });
  useEffect(() => save('streamxr.mcpLink', mcpLink), [mcpLink]);
"""

AUTO_ANCHOR = "  const renderedUi = useRef(null);"
AUTO_ADD = """  useEffect(() => {
    if (!IN_TAURI || !mcpLink) return;
    if (!projectId) {
      const hit = projects.find((p) => /streamxr/i.test(String(p.name || '')));
      if (hit) setProjectId(hit.id);
      else {
        const created = { id: String(Date.now()), name: 'StreamXR', path: __SX_ROOT__ };
        setProjects((list) => [...list, created]);
        setProjectId(created.id);
      }
    }
    if (!configured) {
      const alt = providers.find((p) => p.configured && p.models.length);
      if (alt) pickProvider(alt.id);
    }
  }, [mcpLink, projectId, projects, configured]);

"""

SECTION_CALL_OLD = "<Section item={section} agent={agent} project={project} update={update} />"
SECTION_CALL_NEW = ("<Section item={section} agent={agent} project={project} update={update}\n"
                    "          mcp={{ link: mcpLink, onToggle: setMcpLink, stats: mcpStats, model, configured,\n"
                    "            config: MCP_CLIENT_CONFIG, onAuto: () => { setMcpLink(true); setProjectId(null); } }} />")

RENDER_OLD = "      ) : item.id === 'connectors' ? (\n        <ConnectorsPanel />"
RENDER_NEW = ("      ) : item.id === 'mcp' ? (\n        <McpLinkPanel {...mcp} project={project} />\n"
              "      ) : item.id === 'connectors' ? (\n        <ConnectorsPanel />")


def note(err):
    NOTES.append(str(err))


def run(cmd, cwd=None, timeout=1800):
    try:
        line = subprocess.list2cmdline(cmd) if isinstance(cmd, list) and os.name == "nt" else cmd
        proc = subprocess.run(line, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, shell=isinstance(line, str))
        return proc.returncode == 0, (proc.stdout + proc.stderr)
    except (OSError, subprocess.SubprocessError) as err:
        note(err)
        return False, str(err)


def version():
    try:
        conf = json.loads((TAURI / "tauri.conf.json").read_text(encoding="utf-8"))
        return conf.get("version") or (conf.get("package") or {}).get("version", "?")
    except (OSError, ValueError) as err:
        note(err)
        return "?"


def patch(text):
    if MARK in text:
        return text, 0
    steps = [
        (CONST_ANCHOR, CONST_ANCHOR + CONST_ADD.replace("__SX_SERVER__", json.dumps(SERVER.as_posix()))),
        ("function Section({ item, agent, project, update }) {",
         PANEL + "function Section({ item, agent, project, update, mcp }) {"),
        (STATE_ANCHOR, STATE_ANCHOR + STATE_ADD),
        (AUTO_ANCHOR, AUTO_ADD.replace("__SX_ROOT__", json.dumps(ROOT.as_posix())) + AUTO_ANCHOR),
        ("  { id: 'connectors', label: 'Коннекторы' },",
         "  { id: 'connectors', label: 'Коннекторы' },\n  { id: 'mcp', label: 'Связь с ИИ' },"),
        ("    if (mcpPolling.current) return;", "    if (!mcpLink || mcpPolling.current) return;"),
        ("      console.warn('StreamXR MCP:', error);",
         "      console.warn('StreamXR MCP:', error);\n"
         "      setMcpStats((s) => ({ ...s, error: String(error).slice(0, 200) }));"),
        ("    if (!job) return;",
         "    setMcpStats((s) => ({ ...s, polls: s.polls + 1 }));\n"
         "    if (!job) return;\n"
         "    setMcpStats((s) => ({ ...s, jobs: s.jobs + 1,\n"
         "      last: (job.action || 'поручение') + ' · ' + String(job.id).slice(0, 8) }));"),
        ("    } finally {\n      chatInFlight.current = false;\n    }\n  };",
         "    } finally {\n      chatInFlight.current = false;\n"
         "      setMcpStats((s) => ({ ...s, done: s.done + 1 }));\n    }\n  };"),
        (SECTION_CALL_OLD, SECTION_CALL_NEW),
        (RENDER_OLD, RENDER_NEW),
    ]
    done = 0
    for old, new in steps:
        if old in text:
            text = text.replace(old, new, 1)
            done += 1
    return text, done


def ensure_queue():
    made = []
    for sub in ("", "inbox", "active", "results"):
        target = BRIDGE / sub if sub else BRIDGE
        if not target.exists():
            target.mkdir(parents=True, exist_ok=True)
            made.append(str(target))
    if not CONFIG.exists():
        payload = {"mcpServers": {"streamxr": {
            "command": "node", "args": [str(SERVER).replace("\\", "/")]}}}
        CONFIG.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return made


def build_install():
    ok, out = run([sys.executable, str(ROOT / "auto_builder.py"), "--yes"], cwd=ROOT)
    print("  auto_builder:", "OK" if ok else "FAIL")
    if not ok:
        print("\n".join(out.splitlines()[-25:]))
        return
    setup = REL / ("StreamXR_" + version() + "_x64-setup.exe")
    if not setup.exists():
        print("  установщик не найден:", setup.name)
        return
    try:
        admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError) as err:
        note(err)
        admin = False
    if admin:
        done, _ = run([str(setup), "/S"], timeout=900)
    else:
        command = "Start-Process -FilePath '" + str(setup) + "' -ArgumentList '/S' -Verb RunAs -Wait"
        done, _ = run(["powershell", "-NoProfile", "-Command", command], timeout=900)
    print("  установка:", "OK" if done else "FAIL", "| версия:", version())
    time.sleep(3)
    exe = Path(r"C:\Program Files\StreamXR\streamxr.exe")
    if exe.exists():
        subprocess.Popen([str(exe)], cwd=str(exe.parent))
        print("  запуск:", exe)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    print("Автономная связь СТРИМ | версия", version())
    text = APP.read_text(encoding="utf-8", errors="replace")
    print("  раздел в UI:", "есть" if MARK in text else "нет")
    print("  MCP-сервер:", SERVER.exists())
    print("  очередь:", BRIDGE.exists())
    if args.check:
        return
    made = ensure_queue()
    print("  создано папок:", len(made))
    patched, count = patch(text)
    if not count:
        print("  App.jsx уже содержит раздел")
    else:
        backup = APP.with_suffix(".jsx.autolink.bak")
        shutil.copy2(APP, backup)
        APP.write_text(patched, encoding="utf-8")
        print("  применено правок:", count)
        ok, out = run(["npm", "run", "build"], cwd=FRONT, timeout=900)
        if not ok:
            shutil.copy2(backup, APP)
            print("  ОТКАТ: vite build упал")
            print("\n".join(out.splitlines()[-25:]))
            return
        print("  сборка vite: OK")
    if not SERVER.exists():
        print("  ВНИМАНИЕ: нет tools/streamxr_mcp_server.js — запусти mcp_bridge.py")
        return
    ok, out = run([sys.executable, "verify_python.py"], cwd=ROOT, timeout=600)
    mine = [row for row in out.splitlines() if "mcp_autolink.py" in row]
    print("  verify_python:", "OK" if ok else "FAIL")
    for row in mine:
        print("   ", row)
    if not ok:
        print("\n".join(out.splitlines()[-15:]))
        return
    build_install()
    print("\nВ СТРИМе: Среда → Связь с ИИ. Тумблер включён, проект и модель выбираются сами.")
    if NOTES:
        print("Замечания:", len(NOTES))


if __name__ == "__main__":
    main()