# Отчёт о проекте StreamXR

Создан: 2026-11-13 13:26
Корень: D:\XR\StreamXR
Файлов (текстовых): 132, строк: 14151, размер: 711.5 КБ
Пропущены папки: .git, .venv, __pycache__, _snapshot, _to_delete, build, dist, gen, legacy, logs, node_modules, release, target, venv

## 1. Состав по расширениям

| расширение | файлов | строк |
|---|---|---|
| .py | 52 | 5494 |
| .rs | 6 | 2352 |
| .json | 5 | 1846 |
| .jsx | 4 | 1488 |
| .md | 45 | 1172 |
| .js | 4 | 984 |
| .css | 1 | 359 |
| .ps1 | 4 | 272 |
| .txt | 7 | 142 |
| .toml | 1 | 23 |
| .html | 1 | 13 |
| .bat | 2 | 6 |

## 2. Все файлы

| файл | КБ | строк |
|---|---|---|
| frontend/src/App.jsx | 55.0 | 1382 |
| frontend/package-lock.json | 35.5 | 1167 |
| frontend/src-tauri/src/lib.rs | 34.6 | 973 |
| frontend/src-tauri/src/files.rs | 27.8 | 775 |
| backlog.json | 16.1 | 596 |
| collect_snapshot.py | 22.1 | 512 |
| frontend/src/pipeline.js | 27.2 | 476 |
| frontend/src-tauri/src/mcp.rs | 13.5 | 455 |
| auto_builder.py | 37.8 | 449 |
| repo_hygiene.py | 21.4 | 425 |
| check_project.py | 16.2 | 363 |
| frontend/src/App.css | 17.6 | 359 |
| frontend/src/agentChat.js | 17.2 | 309 |
| apply_group3.py | 13.3 | 293 |
| check_report.md | 13.0 | 271 |
| verify_python.py | 10.8 | 262 |
| apply_mistakes_agent.py | 50.1 | 235 |
| backlog.py | 12.6 | 223 |
| collect_focus.py | 8.2 | 206 |
| analyze_project.py | 7.5 | 202 |
| apply_group3_full.py | 9.1 | 197 |
| frontend/src/streamLayer.js | 7.2 | 190 |
| setup_test_profile.py | 8.9 | 183 |
| apply_hygiene_on_accept.py | 8.9 | 162 |
| streamxr/memory/recall.py | 5.2 | 142 |
| frontend/src-tauri/src/local.rs | 4.4 | 139 |
| tests/test_recall.py | 5.6 | 137 |
| tests/test_journal.py | 5.6 | 131 |
| streamxr/providers/gigachat.py | 5.7 | 130 |
| build_and_run.ps1 | 24.4 | 125 |
| HANDOFF.md | 26.1 | 125 |
| tests/test_ollama_runtime.py | 4.5 | 120 |
| agent_pack.py | 4.5 | 112 |
| streamxr/db.py | 3.7 | 110 |
| AGENT_RULES.md | 12.7 | 105 |
| streamxr/memory/journal.py | 3.8 | 102 |
| streamxr/runtime/ollama.py | 4.0 | 91 |
| tools/git.ps1 | 4.2 | 83 |
| streamxr/memory/redact.py | 3.0 | 79 |
| frontend/src/FilesPanel.jsx | 3.1 | 78 |
| agent_log.py | 3.2 | 76 |
| BACKLOG.md | 12.7 | 75 |
| dev_release.py | 3.5 | 75 |
| streamxr/config.py | 2.1 | 75 |
| tests/test_redact.py | 2.7 | 71 |
| New_backlog.txt | 3.8 | 67 |
| BUILD_LOG.txt | 3.8 | 60 |
| apply_group3_probe.py | 2.5 | 54 |
| docs/ARCHITECTURE.md | 4.9 | 52 |
| docs/VERIFY_RULES.md | 3.9 | 46 |
| frontend/src-tauri/tauri.conf.json | 0.8 | 44 |
| agents/repo-hygiene.md | 4.2 | 39 |
| run_test.ps1 | 1.9 | 39 |
| streamxr/providers/base.py | 0.9 | 39 |
| streamxr/connectors/base.py | 1.1 | 38 |
| agents/verifier.md | 2.5 | 36 |
| agents/release.md | 2.3 | 33 |
| agents/unreal.md | 2.9 | 32 |
| streamxr/usage.py | 1.1 | 32 |
| agents/stream-model.md | 2.6 | 29 |
| frontend/package.json | 0.6 | 28 |
| streamxr/paths.py | 0.7 | 28 |
| README.md | 1.5 | 26 |
| agents/reviewer.md | 1.6 | 25 |
| setup_permissions.ps1 | 0.9 | 25 |
| streamxr/secrets_store.py | 0.6 | 25 |
| frontend/src-tauri/Cargo.toml | 0.6 | 23 |
| agents/backlog.md | 1.9 | 22 |
| frontend/src/AskCard.jsx | 1.0 | 22 |
| streamxr/runtime/base.py | 0.9 | 22 |
| tests/support.py | 0.6 | 22 |
| agents/roy.md | 2.5 | 21 |
| agents/coder.md | 1.4 | 20 |
| agents/architect.md | 1.1 | 18 |
| agents/builder.md | 1.0 | 18 |
| logger.py | 0.7 | 18 |
| streamxr/providers/registry.py | 0.4 | 17 |
| agents/ux-ui.md | 1.6 | 14 |
| agents/PRINCIPLES.md | 1.7 | 13 |
| frontend/index.html | 0.3 | 13 |
| streamxr/runtime/__init__.py | 0.5 | 13 |
| agents/blender.md | 0.9 | 11 |
| agents/mcp-connectors.md | 1.0 | 11 |
| agents/providers.md | 1.0 | 11 |
| agents/rust-tauri.md | 1.1 | 11 |
| frontend/src-tauri/capabilities/default.json | 0.3 | 11 |
| agents/figma.md | 0.9 | 10 |
| agents/office.md | 0.8 | 10 |
| agents/react-ui.md | 0.9 | 10 |
| frontend/vite.config.js | 0.2 | 9 |
| docs/archive_agents_README.md | 0.2 | 6 |
| frontend/src/main.jsx | 0.2 | 6 |
| frontend/src-tauri/src/main.rs | 0.1 | 6 |
| agents/roy-architect.md | 0.5 | 5 |
| agents/roy-builder.md | 0.4 | 5 |
| agents/roy-coder.md | 0.5 | 5 |
| agents/roy-react-ui.md | 0.4 | 5 |
| agents/roy-reviewer.md | 0.5 | 5 |
| agents/roy-verifier.md | 0.5 | 5 |
| hygiene_keep.txt | 0.1 | 5 |
| agents/roy-backlog.md | 0.3 | 4 |
| agents/roy-blender.md | 0.3 | 4 |
| agents/roy-mcp-connectors.md | 0.4 | 4 |
| agents/roy-providers.md | 0.4 | 4 |
| agents/roy-release.md | 0.4 | 4 |
| agents/roy-rust-tauri.md | 0.3 | 4 |
| agents/roy-stream-model.md | 0.3 | 4 |
| agents/roy-unreal.md | 0.3 | 4 |
| agents/roy-ux-ui.md | 0.4 | 4 |
| frontend/src-tauri/build.rs | 0.0 | 4 |
| requirements-dev.txt | 0.0 | 4 |
| requirements.txt | 0.0 | 4 |
| agents/roy-figma.md | 0.2 | 3 |
| agents/roy-office.md | 0.2 | 3 |
| run_test.bat | 0.1 | 3 |
| streamxr/tools/read_file.py | 0.1 | 3 |
| tools/git.bat | 0.1 | 3 |
| streamxr/__init__.py | 0.0 | 2 |
| streamxr/connectors/gigachat.py | 0.0 | 2 |
| streamxr/integrations/blender.py | 0.0 | 2 |
| streamxr/integrations/figma.py | 0.0 | 2 |
| streamxr/integrations/unreal.py | 0.0 | 2 |
| streamxr/planning/planner.py | 0.0 | 2 |
| streamxr/planning/reflector.py | 0.0 | 2 |
| streamxr/tools/base.py | 0.0 | 2 |
| streamxr/tools/registry.py | 0.0 | 2 |
| tests/__init__.py | 0.0 | 2 |
| example.txt | 0.0 | 1 |
| test_file.txt | 0.0 | 1 |
| streamxr/connectors/__init__.py | 0.0 | 0 |
| streamxr/memory/__init__.py | 0.0 | 0 |
| streamxr/providers/__init__.py | 0.0 | 0 |

## 3. Ключевые места по маркерам

### MAX_ITER / лимит цикла — совпадений: 7

    analyze_project.py:39  ("MAX_ITER / лимит цикла", r"MAX_ITER|maxIter"),
    frontend/src/agentChat.js:14  const MAX_ITER = 10;
    frontend/src/agentChat.js:231  for (let iter = 0; iter <= MAX_ITER; iter += 1) {
    frontend/src/agentChat.js:240  if (!emptyRetried && iter < MAX_ITER) {
    frontend/src/agentChat.js:250  const parsed = iter < MAX_ITER ? parseToolCalls(reply.text) : null;
    frontend/src/agentChat.js:258  if (!parsed && hasToolMarkup(reply.text) && !formatRetried && iter < MAX_ITER) {
    frontend/src/agentChat.js:289  content: formatToolResults(results) + (iter + 1 >= MAX_ITER ? '\n\nЛимит вызовов исчерпан. Дай итоговый ответ по полученным данным без блока tool.' : ''),

### SHELL_ALLOW — совпадений: 7

    analyze_project.py:40  ("SHELL_ALLOW", r"SHELL_ALLOW"),
    analyze_project.py:159  a("Разрешено в SHELL_ALLOW: см. раздел 3.")
    apply_mistakes_agent.py:117  m = re.search(r"const SHELL_ALLOW: \[&str; (\d+)\] = \[\n(.*?)\n\];", lib, re.S)
    apply_mistakes_agent.py:119  raise Fail("lib.rs: не найден SHELL_ALLOW")
    apply_mistakes_agent.py:122  lib = lib[:m.start()] + "const SHELL_ALLOW: [&str; %d] = [\n%s\n];" % (int(m.group(1)) + 1, body) + lib[m.end():]
    frontend/src-tauri/src/lib.rs:846  const SHELL_ALLOW: [&str; 10] = [
    frontend/src-tauri/src/lib.rs:870  let allowed = SHELL_ALLOW

### таймауты — совпадений: 47

    analyze_project.py:41  ("таймауты", r"from_secs|timeout|Duration::"),
    apply_group3.py:256  r = subprocess.run([cargo, "check"], cwd=str(TAURI), capture_output=True, encoding="utf-8", errors="replace", timeout=1800)
    apply_group3_full.py:167  r = subprocess.run([cargo, "check"], cwd=str(ROOT / "frontend" / "src-tauri"), capture_output=True, encoding="utf-8", errors="replace", timeout=900)
    apply_mistakes_agent.py:204  r = subprocess.run([cargo, "check"], cwd=str(TAURI), capture_output=True, encoding="utf-8", errors="replace", timeout=1800)
    check_project.py:64  def run(cmd, cwd=ROOT, timeout=60):
    check_project.py:67  p = subprocess.run([exe] + cmd[1:], cwd=str(cwd), capture_output=True, timeout=timeout,
    check_project.py:73  return 124, f"превышено время ожидания {timeout} с"
    check_project.py:99  code_, text = run(args, timeout=20)
    check_project.py:105  _, tl = run(["tasklist", "/FI", "IMAGENAME eq streamxr.exe"], timeout=20)
    check_project.py:185  _, text = run(args, timeout=30)
    check_project.py:255  code_, text = run(["npm", "run", "build"], cwd=FRONT, timeout=240)
    check_project.py:266  code_, text = run(["cargo", "check", "--message-format", "human", "--color", "never"], cwd=TAURI, timeout=1500)
    collect_focus.py:121  r = subprocess.run(cmd, capture_output=True, timeout=20, encoding="utf-8", errors="replace")
    collect_snapshot.py:137  def run(cmd, cwd=None, timeout=20):
    collect_snapshot.py:139  r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout,
    collect_snapshot.py:276  con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
    collect_snapshot.py:310  out = run(cmd, timeout=10).splitlines()
    dev_release.py:23  def run(cmd, feed=None, timeout=3000):
    dev_release.py:28  out, _ = p.communicate(feed, timeout=timeout)
    dev_release.py:59  proc.wait(timeout=10)
    frontend/src/streamLayer.js:37  new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms)),
    frontend/src-tauri/src/lib.rs:97  if e.is_timeout() && !e.is_connect() {
    frontend/src-tauri/src/lib.rs:144  .connect_timeout(Duration::from_secs(20))
    frontend/src-tauri/src/lib.rs:145  .timeout(Duration::from_secs(240))
    frontend/src-tauri/src/lib.rs:325  .timeout(Duration::from_secs(180))
    frontend/src-tauri/src/lib.rs:468  .timeout(Duration::from_secs(20))
    frontend/src-tauri/src/lib.rs:657  .timeout(Duration::from_secs(2))
    frontend/src-tauri/src/lib.rs:890  let out = match tokio::time::timeout(Duration::from_secs(180), proc.output()).await {
    frontend/src-tauri/src/local.rs:10  .timeout(Duration::from_secs(secs))
    frontend/src-tauri/src/mcp.rs:153  timeout: Duration,
    frontend/src-tauri/src/mcp.rs:175  match tokio::time::timeout(timeout, rx).await {
    frontend/src-tauri/src/mcp.rs:230  .request("tools/list", json!({}), Duration::from_secs(60))
    frontend/src-tauri/src/mcp.rs:311  Duration::from_secs(180),
    frontend/src-tauri/src/mcp.rs:351  .timeout(Duration::from_secs(120))
    frontend/src-tauri/src/mcp.rs:426  Duration::from_secs(120),
    repo_hygiene.py:74  r = subprocess.run(["git", *args], cwd=str(ROOT), input=data, capture_output=True, timeout=60)
    streamxr/db.py:97  con = sqlite3.connect(path, timeout=10)
    streamxr/providers/gigachat.py:51  verify=self._verify(), timeout=30)
    streamxr/providers/gigachat.py:73  timeout=kw.pop("timeout", 120), **kw)
    streamxr/providers/gigachat.py:85  r = self._call("GET", "/models", timeout=30)
    streamxr/providers/gigachat.py:121  r = self._call("GET", "/balance", timeout=30)
    streamxr/runtime/ollama.py:25  def _request(self, method, path, timeout, **kw):
    streamxr/runtime/ollama.py:27  return self._s.request(method, self._base() + path, timeout=timeout, **kw)
    streamxr/runtime/ollama.py:54  return self._request("GET", "/api/version", timeout=2).status_code == 200
    streamxr/runtime/ollama.py:59  r = self._request("GET", "/api/tags", timeout=10)
    streamxr/runtime/ollama.py:66  r = self._request("POST", "/api/chat", timeout=300,
    streamxr/runtime/ollama.py:81  r = self._request("POST", "/api/embed", timeout=120,

### вызовы invoke — совпадений: 61

    apply_group3.py:105  const tick = () => invoke('journal_level').then((v) => { if (alive) setS(v); }).catch(() => {});
    apply_group3_full.py:66  const tick = () => invoke('journal_level').then((v) => { if (alive) setS(v); }).catch(() => {});
    apply_hygiene_on_accept.py:43  const out = String(await invoke('shell_run', { command: 'python repo_hygiene.py apply --yes' }));
    apply_hygiene_on_accept.py:62  invoke('run_installer', { path: updateInfo.installer }).catch((e) => window.alert(String(e)));
    apply_hygiene_on_accept.py:68  invoke('run_installer', { path: updateInfo.installer }).catch((e) => window.alert(String(e)));
    apply_hygiene_on_accept.py:93  app = sub(app, "      await invoke('run_installer', { path: info.installer });",
    apply_hygiene_on_accept.py:94  "      const hy = await runHygiene();\n      await invoke('run_installer', { path: info.installer });", "const hy = await runHygiene()", "App.jsx UpdatePanel")
    apply_mistakes_agent.py:32  MISTAKES_PY = "# -*- coding: utf-8 -*-\nr\"\"\"Агент ошибок StreamXR (mistakes): память об ошибках, их исправлении и правилах «как надо».\n\n  python mistakes.p
    frontend/src/agentChat.js:51  try { out.files = await invoke('fs_tools'); } catch { /* нет файлового коннектора */ }
    frontend/src/agentChat.js:53  for (const id of await invoke('mcp_status')) {
    frontend/src/agentChat.js:54  try { out[id] = await invoke('mcp_tools', { id }); } catch { /* пропускаем */ }
    frontend/src/agentChat.js:67  invoke('journal_read', { limit: 800 }).then(setEvents).catch(() => {});
    frontend/src/agentChat.js:68  invoke('journal_info').then(setJournalPath).catch(() => {});
    frontend/src/agentChat.js:107  try { await invoke('journal_append', { event: redactEvent(event) }); } catch { /* журнал не должен ломать работу */ }
    frontend/src/agentChat.js:127  return invoke('shell_run', { command: String(call.arguments?.command || '') });
    frontend/src/agentChat.js:130  ? invoke('fs_call', { tool: call.tool, arguments: call.arguments })
    frontend/src/agentChat.js:131  : invoke('mcp_call', { id: call.connector, tool: call.tool, arguments: call.arguments });
    frontend/src/agentChat.js:181  await invoke('fs_root_add', { path: folder, write: choice === 'write' });
    frontend/src/agentChat.js:188  const roots = await invoke('fs_roots_get');
    frontend/src/agentChat.js:191  await invoke('fs_root_set_write', { path: root.path, write: true });
    frontend/src/agentChat.js:210  const roots = await invoke('fs_roots_get').catch(() => []);
    frontend/src/App.jsx:117  const out = String(await invoke('shell_run', { command: 'python repo_hygiene.py apply --yes' }));
    frontend/src/App.jsx:145  const tick = () => invoke('journal_level').then((v) => { if (alive) setS(v); }).catch(() => {});
    frontend/src/App.jsx:179  invoke('agent_stats').then((v) => { if (alive) setS(v); }).catch(() => {});
    frontend/src/App.jsx:440  const st = await invoke('connection_status');
    frontend/src/App.jsx:467  await invoke('save_credentials', { key, scope, insecure });
    frontend/src/App.jsx:470  const clearKey = () => run(() => invoke('clear_credentials'), 'Ключ удалён.');
    frontend/src/App.jsx:538  const ok = await invoke('router_status');
    frontend/src/App.jsx:563  await invoke('save_router_key', { key });
    frontend/src/App.jsx:566  const clearKey = () => run(() => invoke('clear_router_key'), 'Ключ удалён.');
    frontend/src/App.jsx:568  const ids = await invoke('router_models');
    frontend/src/App.jsx:663  invoke('app_version').then(setCurrent).catch((e) => setNote(String(e)));
    frontend/src/App.jsx:670  setInfo(await invoke('check_update'));
    frontend/src/App.jsx:684  await invoke('run_installer', { path: info.installer });
    frontend/src/App.jsx:721  invoke('mcp_status')
    frontend/src/App.jsx:725  const tools = await invoke('mcp_tools', { id });
    frontend/src/App.jsx:739  const r = await invoke('mcp_connect', { id: def.id, transport: def.transport, target });
    frontend/src/App.jsx:751  await invoke('mcp_disconnect', { id: def.id });
    frontend/src/App.jsx:898  const list = await invoke('fs_call', { tool: 'fs_list', arguments: { path: root, depth: 3 } });
    frontend/src/App.jsx:902  const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/backlog.json', max_lines: 2000 } }));
    frontend/src/App.jsx:909  const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + rel, max_lines: 60 } }));
    frontend/src/App.jsx:915  const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/HANDOFF.md', max_lines: 400 } }));
    frontend/src/App.jsx:920  const list = await invoke('fs_call', { tool: 'fs_list', arguments: { path: root + '/agents', depth: 1 } });
    frontend/src/App.jsx:925  const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/README.md', max_lines: 40 } }));
    frontend/src/App.jsx:931  const ids = await invoke('mcp_status');
    frontend/src/App.jsx:934  const tools = await invoke('mcp_tools', { id });
    frontend/src/App.jsx:946  invoke('agent_stats').then((v) => { if (alive) setAstats(v); }).catch(() => {});
    frontend/src/App.jsx:953  invoke('fs_roots_get')
    frontend/src/App.jsx:978  const roots = await invoke('fs_roots_get').catch(() => []);
    frontend/src/App.jsx:981  if (!hit) await invoke('fs_root_add', { path: p, write: false });
    frontend/src/App.jsx:1090  invoke('connection_status')
    frontend/src/App.jsx:1093  invoke('router_status')
    frontend/src/App.jsx:1106  invoke('check_update').then(setUpdateInfo).catch(() => {});
    frontend/src/App.jsx:1107  invoke('release_note')
    frontend/src/App.jsx:1110  invoke('diagnose').then(setDiag).catch(() => {});
    frontend/src/App.jsx:1122  invoke('run_installer', { path: updateInfo.installer }).catch((e) => window.alert(String(e)));
    frontend/src/App.jsx:1220  const hits = await invoke('web_search', { query: content.slice(0, 200) });
    frontend/src/FilesPanel.jsx:13  invoke('fs_roots_get').then(setRoots).catch(() => {});
    frontend/src/streamLayer.js:47  v = await withTimeout(invoke('local_status'), 4000);
    frontend/src/streamLayer.js:95  const out = await withTimeout(invoke('local_embed', { model, texts }), 45000);
    frontend/src/streamLayer.js:131  const raw = await withTimeout(invoke('local_chat', { model, messages, jsonMode: true }), 40000);

### tauri::command — совпадений: 43

    AGENT_RULES.md:24  - Новая Rust-команда требует четырёх мест: функция с #[tauri::command], регистрация в generate_handler! (lib.rs), при новом крейте строка в шаблоне Cargo.toml (
    apply_group3.py:5  #[tauri::command] и функцией release_note, атрибут оказывался на struct, и cargo check падал
    apply_group3.py:62  #[tauri::command]
    apply_group3_full.py:21  #[tauri::command]
    apply_group3_probe.py:29  print("=== Rust-команды (имена после #[tauri::command]) ===")
    apply_group3_probe.py:33  if "#[tauri::command]" in l and i + 1 < len(lines):
    apply_mistakes_agent.py:32  MISTAKES_PY = "# -*- coding: utf-8 -*-\nr\"\"\"Агент ошибок StreamXR (mistakes): память об ошибках, их исправлении и правилах «как надо».\n\n  python mistakes.p
    apply_mistakes_agent.py:35  SEED = json.loads("{\"version\": 1, \"entries\": [{\"id\": \"M001\", \"title\": \"Новая Rust-команда внесена не во все четыре места\", \"area\": \"rust\", \"sco
    frontend/src-tauri/src/files.rs:142  #[tauri::command]
    frontend/src-tauri/src/files.rs:147  #[tauri::command]
    frontend/src-tauri/src/files.rs:172  #[tauri::command]
    frontend/src-tauri/src/files.rs:182  #[tauri::command]
    frontend/src-tauri/src/files.rs:316  #[tauri::command]
    frontend/src-tauri/src/files.rs:378  #[tauri::command]
    frontend/src-tauri/src/lib.rs:193  #[tauri::command]
    frontend/src-tauri/src/lib.rs:214  #[tauri::command]
    frontend/src-tauri/src/lib.rs:230  #[tauri::command]
    frontend/src-tauri/src/lib.rs:262  #[tauri::command]
    frontend/src-tauri/src/lib.rs:344  #[tauri::command]
    frontend/src-tauri/src/lib.rs:353  #[tauri::command]
    frontend/src-tauri/src/lib.rs:358  #[tauri::command]
    frontend/src-tauri/src/lib.rs:366  #[tauri::command]
    frontend/src-tauri/src/lib.rs:392  #[tauri::command]
    frontend/src-tauri/src/lib.rs:461  #[tauri::command]
    frontend/src-tauri/src/lib.rs:535  #[tauri::command]
    frontend/src-tauri/src/lib.rs:548  #[tauri::command]
    frontend/src-tauri/src/lib.rs:567  #[tauri::command]
    frontend/src-tauri/src/lib.rs:586  #[tauri::command]
    frontend/src-tauri/src/lib.rs:621  #[tauri::command]
    frontend/src-tauri/src/lib.rs:636  #[tauri::command]
    frontend/src-tauri/src/lib.rs:714  #[tauri::command]
    frontend/src-tauri/src/lib.rs:719  #[tauri::command]
    frontend/src-tauri/src/lib.rs:753  #[tauri::command]
    frontend/src-tauri/src/lib.rs:797  #[tauri::command]
    frontend/src-tauri/src/lib.rs:859  #[tauri::command]
    frontend/src-tauri/src/local.rs:61  #[tauri::command]
    frontend/src-tauri/src/local.rs:66  #[tauri::command]
    frontend/src-tauri/src/local.rs:97  #[tauri::command]
    frontend/src-tauri/src/mcp.rs:334  #[tauri::command]
    frontend/src-tauri/src/mcp.rs:392  #[tauri::command]
    frontend/src-tauri/src/mcp.rs:398  #[tauri::command]
    frontend/src-tauri/src/mcp.rs:404  #[tauri::command]
    frontend/src-tauri/src/mcp.rs:412  #[tauri::command]

### generate_handler — совпадений: 11

    AGENT_RULES.md:24  - Новая Rust-команда требует четырёх мест: функция с #[tauri::command], регистрация в generate_handler! (lib.rs), при новом крейте строка в шаблоне Cargo.toml (
    agents/architect.md:13  - Новая Rust-команда требует четырёх мест: функция, generate_handler!, Cargo.toml при новом крейте, invoke в JS.
    agents/roy-rust-tauri.md:2  Мухи: новая команда = четыре места (функция, generate_handler!, шаблон Cargo.toml, invoke); Result<_, String>; canonicalize.
    analyze_project.py:44  ("generate_handler", r"generate_handler!"),
    analyze_project.py:150  m = re.search(r"generate_handler!\[(.*?)\]", i["text"], re.S)
    apply_group3.py:9  lib.rs      команда journal_level (считает оценки в journal.jsonl) + регистрация в generate_handler!
    apply_group3.py:164  raise Fail("lib.rs: в generate_handler! не найдена строка journal_append, (нужна ровно одна).")
    apply_mistakes_agent.py:32  MISTAKES_PY = "# -*- coding: utf-8 -*-\nr\"\"\"Агент ошибок StreamXR (mistakes): память об ошибках, их исправлении и правилах «как надо».\n\n  python mistakes.p
    apply_mistakes_agent.py:35  SEED = json.loads("{\"version\": 1, \"entries\": [{\"id\": \"M001\", \"title\": \"Новая Rust-команда внесена не во все четыре места\", \"area\": \"rust\", \"sco
    check_project.py:160  m = re.search(r"generate_handler!\[(.*?)\]", reg, re.S)
    frontend/src-tauri/src/lib.rs:931  .invoke_handler(tauri::generate_handler![

### подтверждения — совпадений: 14

    AGENT_RULES.md:34  - Каждый инструмент объявляет уровень риска (read, write, destructive) в riskOf (pipeline.js). Новый инструмент без уровня риска не добавлять.
    agents/coder.md:12  - React: секретов в JS нет, новый инструмент получает уровень в riskOf (pipeline.js).
    analyze_project.py:45  ("подтверждения", r"risk\s*!==?\s*['\"]read['\"]|riskOf|risk:"),
    backlog.json:32  "note": "прочитать конец files.rs и riskOf",
    BACKLOG.md:9  - **B03** shell_run: запуск команд из белого списка с подтверждением. Зона: rust-tauri. Статус: готово. Заметка: прочитать конец files.rs и riskOf
    backlog.py:16  ("B03", "shell_run: запуск команд из белого списка с подтверждением", "P0", "rust-tauri", [], "todo", "прочитать конец files.rs и riskOf"),
    frontend/src/agentChat.js:8  buildSystem, parseToolCalls, formatToolResults, riskOf, guessFolder, rootFor,
    frontend/src/agentChat.js:141  const risk = riskOf(call.connector, call.tool);
    frontend/src/agentChat.js:148  if (risk !== 'read' && !auto) {
    frontend/src/agentChat.js:170  const forWrite = risk !== 'read';
    frontend/src/agentChat.js:186  } else if (/только для чтения/.test(res.text) && risk !== 'read') {
    frontend/src/agentChat.js:277  await log(turnId, 'plan', { steps: parsed.calls.map((c) => ({ connector: c.connector, tool: c.tool, risk: riskOf(c.connector, c.tool) })) });
    frontend/src/agentChat.js:282  if (r.ok && riskOf(call.connector, call.tool) !== 'read') changed += 1;
    frontend/src/pipeline.js:47  export function riskOf(connector, tool) {

### роль и промпт — совпадений: 19

    analyze_project.py:46  ("роль и промпт", r"roleText|roleTextFor|buildSystem"),
    backlog.json:15  "title": "Подключить роли agents/*.md к промпту (buildSystem, agentChat)",
    backlog.json:22  "note": "roleText в buildSystem есть, из agentChat не передаётся",
    backlog.json:594  "note": "buildSystem: добавить roleText, передать из agentChat.js:148 (задача B02)"
    BACKLOG.md:8  - **B02** Подключить роли agents/*.md к промпту (buildSystem, agentChat). Зона: react-ui. (после B01) Статус: готово. Заметка: roleText в buildSystem есть, из a
    backlog.py:15  ("B02", "Подключить роли agents/*.md к промпту (buildSystem, agentChat)", "P0", "react-ui", ["B01"], "todo", "roleText в buildSystem есть, из agentChat не перед
    frontend/src/agentChat.js:8  buildSystem, parseToolCalls, formatToolResults, riskOf, guessFolder, rootFor,
    frontend/src/agentChat.js:215  const system = buildSystem({ toolsText: sum.text, experience: prep.experience, roleText: prep.roleText, project: projectName, mode: modeLabel, roots, request: c
    frontend/src/pipeline.js:194  export function roleTextFor(request) {
    frontend/src/pipeline.js:204  export function roleTextById(id) {
    frontend/src/pipeline.js:210  export function buildSystem({ toolsText, experience, project, mode, roots, roleText: roleIn, request }) {
    frontend/src/pipeline.js:211  const roleText = roleIn ?? roleTextFor(request);
    frontend/src/pipeline.js:221  if (roleText) parts.splice(1, 0, `Роль агента (следуй ей):\n${roleText}`);
    frontend/src/streamLayer.js:4  import { isGood, isBad, experienceBlock, roleTextFor, roleTextById } from './pipeline';
    frontend/src/streamLayer.js:141  * Возвращает { experience, roleText, notes }. roleText undefined: роль подберёт обычная логика.
    frontend/src/streamLayer.js:144  const result = { experience: experienceBlock(lexical), roleText: undefined, notes: [] };
    frontend/src/streamLayer.js:173  if (!roleTextFor(text) && String(text).length >= 15) {
    frontend/src/streamLayer.js:179  const body = roleTextById(id);
    frontend/src/streamLayer.js:181  result.roleText = body;

### заглушки — совпадений: 11

    analyze_project.py:47  ("заглушки", r"TODO|FIXME|XXX|заглушк|не реализован"),
    auto_builder.py:38  HANDOFF_TEMPLATE = '# HANDOFF — StreamXR\n\nПоложить в `D:\\XR\\StreamXR\\HANDOFF.md` (файл в .gitignore). Прикладывать в начале новой сессии и писать «продолжа
    backlog.json:79  "title": "Убрать хлам старой линии (README, заглушки)",
    BACKLOG.md:18  - **B08** Убрать хлам старой линии (README, заглушки). Зона: release. (после B07) Статус: готово. Заметка: частично сделано
    backlog.py:21  ("B08", "Убрать хлам старой линии (README, заглушки)", "P1", "release", ["B07"], "doing", "частично сделано"),
    HANDOFF.md:16  - Сверху три режима: Разработка, Презентация, Монтаж («Монтаж» в самом конце, пока заглушка).
    HANDOFF.md:63  - Правила работы с редактором UE (из README и TODO проекта): редактор один; записи через MCP строго по одной; перед записью остановить PIE; большие `write_graph
    HANDOFF.md:81  Чужая заготовка с Python-сервером FastAPI (порт 8765, `mcp_call_fs`) не используется: открытый порт без авторизации, заглушка в Rust, структура не совпадает с п
    streamxr/connectors/base.py:23  return {"id": self.spec.id, "connected": False, "detail": "не реализован"}
    verify_python.py:48  out.append(('E', i, 'R03 артефакт вывода или заглушка: %s' % a))
    verify_python.py:202  out.append(('W', n.lineno, 'R12 функция %s - пустая заглушка' % n.name))

## 4. Сверка команд Rust и вызовов invoke

Разрешено в SHELL_ALLOW: см. раздел 3.

Описано команд: 35, зарегистрировано: 35, вызывается из JS: 32

Вызывается из JS, но команды нет: нет
Есть команда, но не в generate_handler: нет
Описано, но не зарегистрировано вовсе: нет

## 5. Содержимое приоритетных файлов

### frontend/src/agentChat.js (308 строк, показано 308)

```
   1| // Обычный чат с моделью, у которой есть инструменты. Цикл: ответ модели → вызовы → результаты → ответ.
   2| // Чтение внутри разрешённых папок идёт сразу, доступ к новой папке и любые изменения подтверждает пользователь.
   3| // Каждый обмен пишется в журнал: так СТРИМ учится на запросах и их исходах.
   4| import { useEffect, useRef, useState } from 'react';
   5| import { invoke } from '@tauri-apps/api/core';
   6| import {
   7|   sanitizeRequest, detectTargets, foldJournal, findSimilar, experienceBlock, summarizeTools,
   8|   buildSystem, parseToolCalls, formatToolResults, riskOf, guessFolder, rootFor,
   9|   FILE_INTENT, REFUSAL, TOOL_REMINDER, refusalNudge, trimMessages,
  10|   resolveConnector, hasToolMarkup, claimsAction, formatNudge, markupFailText,
  11| } from './pipeline';
  12| import { prepareWithStream } from './streamLayer';
  13| 
  14| const MAX_ITER = 10;
  15| let toolsCache = null;
  16| let toolsCacheAt = 0;
  17| const TOOLS_TTL_MS = 5 * 60 * 1000;
  18| async function loadToolsCached() {
  19|   const now = Date.now();
  20|   if (toolsCache && now - toolsCacheAt < TOOLS_TTL_MS) return toolsCache;
  21|   toolsCache = await loadTools();
  22|   toolsCacheAt = now;
  23|   return toolsCache;
  24| }
  25| const short = (s, n) => (String(s).length > n ? `${String(s).slice(0, n)}…` : String(s));
  26| 
  27| function describeCall(call) {
  28|   const a = call.arguments || {};
  29|   if (call.connector === 'files') {
  30|     if (call.tool === 'fs_edit') return `Файл: ${a.path}\nЗаменить:\n${short(a.old, 400)}\nНа:\n${short(a.new, 400)}`;
  31|     if (call.tool === 'fs_write') return `Файл: ${a.path}${a.overwrite ? ' (перезапись, копия сохранится)' : ' (новый)'}\n${short(a.content, 400)}`;
  32|     return `${call.tool}: ${a.path}`;
  33|   }
  34|   return `${call.connector}.${call.tool}\n${short(JSON.stringify(a), 500)}`;
  35| }
  36| 
  37| function callLabel(call) {
  38|   const a = call.arguments || {};
  39|   const target = a.path || a.query || '';
  40|   return `${call.connector}.${call.tool}${target ? ` ${short(target, 80)}` : ''}`;
  41| }
  42| 
  43| const SHELL_TOOLS = [{
  44|   name: 'shell_run',
  45|   description: 'Запускает команду из белого списка в папке проекта. Разрешено: python verify_python.py, python check_project.py, python backlog.py, python -m py_compile, git status, git log, git diff, cargo check. Символы |, >, &, ;, --output и перевод строки запрещены.',
  46| }];
  47| 
  48| async function loadTools() {
  49|   const out = {};
  50|   out.shell = SHELL_TOOLS;
  51|   try { out.files = await invoke('fs_tools'); } catch { /* нет файлового коннектора */ }
  52|   try {
  53|     for (const id of await invoke('mcp_status')) {
  54|       try { out[id] = await invoke('mcp_tools', { id }); } catch { /* пропускаем */ }
  55|     }
  56|   } catch { /* нет MCP */ }
  57|   return out;
  58| }
  59| 
  60| export function useAgent({ provider, model, providerLabel, projectName, modeLabel }) {
  61|   const [events, setEvents] = useState([]);
  62|   const [asks, setAsks] = useState({});
  63|   const [journalPath, setJournalPath] = useState('');
  64|   const resolvers = useRef({});
  65| 
  66|   useEffect(() => {
  67|     invoke('journal_read', { limit: 800 }).then(setEvents).catch(() => {});
  68|     invoke('journal_info').then(setJournalPath).catch(() => {});
  69|   }, []);
  70| 
  71|   
  72| // Фильтр секретов из событий журнала: те же паттерны, что и в sanitizeRequest.
  73| function redactEvent(event) {
  74|   const SECRET_PATTERNS = [
  75|     /sk-[A-Za-z0-9]{20,}/g,
  76|     /ghp_[A-Za-z0-9]{36}/g,
  77|     /glpat-[A-Za-z0-9_-]{20,}/g,
  78|     /eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g,
  79|     /\b220[0-4]\d{13}\b/g,
  80|     /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
  81|     /(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+/gi,
  82|   ];
  83|   const USER_PATH = /\b([A-Z]:\\Users\\)[^\\/\s]+/g;
  84|   function clean(s) {
  85|     if (typeof s !== 'string') return s;
  86|     let out = s;
  87|     for (const re of SECRET_PATTERNS) out = out.replace(re, '***');
  88|     out = out.replace(USER_PATH, '$1<user>');
  89|     return out;
  90|   }
  91|   function walk(v) {
  92|     if (typeof v === 'string') return clean(v);
  93|     if (Array.isArray(v)) return v.map(walk);
  94|     if (v && typeof v === 'object') {
  95|       const out = {};
  96|       for (const k of Object.keys(v)) out[k] = walk(v[k]);
  97|       return out;
  98|     }
  99|     return v;
 100|   }
 101|   return walk(event);
 102| }
 103| 
 104| async function log(taskId, type, data) {
 105|     const event = { taskId, type, t: Date.now(), ...data };
 106|     setEvents((e) => [...e, event]);
 107|     try { await invoke('journal_append', { event: redactEvent(event) }); } catch { /* журнал не должен ломать работу */ }
 108|   }
 109| 
 110|   /** Вопрос пользователю прямо в чате. Возвращает id выбранной кнопки. */
 111|   function askUser(spec, append) {
 112|     const id = `a${Date.now()}${Math.floor(Math.random() * 1000)}`;
 113|     setAsks((a) => ({ ...a, [id]: { ...spec, id, choice: null } }));
 114|     append({ role: 'ask', askId: id });
 115|     return new Promise((resolve) => { resolvers.current[id] = resolve; });
 116|   }
 117| 
 118|   function answer(id, choice) {
 119|     setAsks((a) => ({ ...a, [id]: { ...a[id], choice } }));
 120|     const r = resolvers.current[id];
 121|     delete resolvers.current[id];
 122|     if (r) r(choice);
 123|   }
 124| 
 125|   async function invokeCall(call) {
 126|     if (call.connector === 'shell') {
 127|       return invoke('shell_run', { command: String(call.arguments?.command || '') });
 128|     }
 129|     return call.connector === 'files'
 130|       ? invoke('fs_call', { tool: call.tool, arguments: call.arguments })
 131|       : invoke('mcp_call', { id: call.connector, tool: call.tool, arguments: call.arguments });
 132|   }
 133| 
 134|   /** Выполняет один вызов с нужными разрешениями. Возвращает { ok, text }. */
 135|   async function runCall(call, toolsBy, append, turnId) {
 136|     const label = callLabel(call);
 137|     const list = toolsBy[call.connector];
 138|     if (!list) return { label, ok: false, text: `Программа «${call.connector}» не подключена.` };
 139|     if (!list.some((t) => t.name === call.tool)) return { label, ok: false, text: `В программе «${call.connector}» нет инструмента «${call.tool}».` };
 140| 
 141|     const risk = riskOf(call.connector, call.tool);
 142|     // Автономный режим: команды из белого списка shell_run идут без вопроса. Отключается: localStorage streamxr_autorun = 0.
 143|     const AUTO_SHELL = /^(python verify_python\.py|python check_project\.py|python backlog\.py|python -m py_compile|python repo_hygiene\.py|python dev_release\.py|cargo check|git (status|log|diff))(\s|$)/;
 144|     const auto = call.connector === 'shell'
 145|       && localStorage.getItem('streamxr_autorun') !== '0'
 146|       && AUTO_SHELL.test(String(call.arguments?.command || '').trim());
 147|     if (auto) await log(turnId, 'decision', { kind: 'approve', note: label });
 148|     if (risk !== 'read' && !auto) {
 149|       const choice = await askUser({
 150|         title: risk === 'destructive'
 151|           ? 'Модель хочет удалить'
 152|           : risk === 'exec' ? 'Модель хочет выполнить команду' : 'Модель хочет изменить',
 153|         detail: `${call.connector === 'shell' ? 'Команда: ' + (call.arguments?.command || '') + '\n\n' : ''}${describeCall(call)}${call.connector === 'files' ? '\n\nЕсли папка открыта только для чтения, она будет открыта для записи.' : ''}`,
 154|         danger: risk === 'destructive',
 155|         options: [{ id: 'yes', label: 'Разрешить' }, { id: 'no', label: 'Отклонить' }],
 156|       }, append);
 157|       await log(turnId, 'decision', { kind: choice === 'yes' ? 'approve' : 'reject', note: label });
 158|       if (choice !== 'yes') return { label, ok: false, text: 'Пользователь отклонил это действие.' };
 159|     }
 160| 
 161|     const attempt = async () => {
 162|       try { return { ok: true, text: await invokeCall(call) }; } catch (e) { return { ok: false, text: String(e) }; }
 163|     };
 164|     let res = await attempt();
 165| 
 166|     if (!res.ok && call.connector === 'files') {
 167|       if (/вне разрешённых|не выдан/.test(res.text)) {
 168|         const folder = guessFolder(call.arguments.path);
 169|         if (!folder) return { label, ok: false, text: `${res.text} Укажите полный путь вида D:/папка.` };
 170|         const forWrite = risk !== 'read';
 171|         const choice = await askUser({
 172|           title: forWrite ? 'Разрешить запись в папку?' : 'Разрешить изучить папку?',
 173|           detail: folder,
 174|           options: forWrite
 175|             ? [{ id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }]
 176|             : [{ id: 'read', label: 'Только читать' }, { id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }],
 177|         }, append);
 178|         await log(turnId, 'decision', { kind: choice === 'no' ? 'reject' : 'approve', note: `доступ к папке` });
 179|         if (choice === 'no') return { label, ok: false, text: 'Пользователь не разрешил доступ к этой папке.' };
 180|         try {
 181|           await invoke('fs_root_add', { path: folder, write: choice === 'write' });
 182|           res = await attempt();
 183|         } catch (e) {
 184|           res = { ok: false, text: String(e) };
 185|         }
 186|       } else if (/только для чтения/.test(res.text) && risk !== 'read') {
 187|         try {
 188|           const roots = await invoke('fs_roots_get');
 189|           const root = rootFor(call.arguments.path, roots);
 190|           if (root) {
 191|             await invoke('fs_root_set_write', { path: root.path, write: true });
 192|             res = await attempt();
 193|           }
 194|         } catch (e) {
 195|           res = { ok: false, text: String(e) };
 196|         }
 197|       }
 198|     }
 199|     return { label, ok: res.ok, text: res.text };
 200|   }
 201| 
 202|   /** Один запрос пользователя: цикл «модель → инструменты → модель», пока не будет обычного ответа. */
 203|   async function run({ payload, text, append }) {
 204|     const turnId = `t${Date.now()}`;
 205|     const command = provider === 'router' ? 'router_chat' : 'gigachat_chat';
 206|     const { clean, redacted } = sanitizeRequest(text);
 207|     if (redacted > 0) append({ role: 'system', content: `Из запроса убрано секретных данных: ${redacted}.` });
 208| 
 209|     const toolsBy = await loadToolsCached();
 210|     const roots = await invoke('fs_roots_get').catch(() => []);
 211|     const sum = summarizeTools(toolsBy, detectTargets(clean), { perConnector: 12, maxChars: 3500 });
 212|     const known = foldJournal(events);
 213|     const prep = await prepareWithStream({ text: clean, cases: known, lexical: findSimilar(clean, known) });
 214|     if (prep.notes.length) append({ role: 'system', content: `СТРИМ: ${prep.notes.join('; ')}.` });
 215|     const system = buildSystem({ toolsText: sum.text, experience: prep.experience, roleText: prep.roleText, project: projectName, mode: modeLabel, roots, request: clean });
 216| 
 217|     const msgs = [{ role: 'system', content: system }, ...payload];
 218|     for (let i = msgs.length - 1; i >= 0; i -= 1) {
 219|       if (msgs[i].role === 'user') {
 220|         msgs[i] = { role: 'user', content: FILE_INTENT.test(clean) ? `${clean}\n\n${TOOL_REMINDER}` : clean };
 221|         break;
 222|       }
 223|     }
 224|     await log(turnId, 'request', { text: clean, project: projectName || '' });
 225| 
 226|     let lastModel = model;
 227|     let nudged = false;
 228|     let emptyRetried = false;
 229|     let formatRetried = false;
 230|     let changed = 0;
 231|     for (let iter = 0; iter <= MAX_ITER; iter += 1) {
 232|       let reply;
 233|       try {
 234|         reply = await invoke(command, { messages: trimMessages(msgs, 24000), model });
 235|       } catch (error) {
 236|         append({ role: 'assistant', content: `Запрос к провайдеру завершился ошибкой: ${String(error)}. Продолжение остановлено; уже выполненные действия не отменены. Проверьте подключение и повторите запрос.`, meta: `${providerLabel} · ${lastModel}`, turnId });
 237|         return;
 238|       }
 239|       if (!String(reply?.text || '').trim()) {
 240|         if (!emptyRetried && iter < MAX_ITER) {
 241|           emptyRetried = true;
 242|           append({ role: 'system', content: 'Провайдер вернул пустой ответ. Выполняется одна повторная попытка; её токены могут тарифицироваться.' });
 243|           msgs.push({ role: 'user', content: 'Предыдущий ответ был пустым. Продолжи по уже полученным результатам, не повторяя выполненные действия. Дай непустой ответ: итог либо наблюдаемая ошибка и следующий шаг.' });
 244|           continue;
 245|         }
 246|         append({ role: 'assistant', content: 'Провайдер вернул пустой ответ; причина неизвестна. Автоматическое продолжение остановлено. Уже выполненные действия не отменены. Проверьте подключение или выберите другую модель и повторите запрос.', meta: `${providerLabel} · ${lastModel}`, turnId });
 247|         return;
 248|       }
 249|       lastModel = reply.model || model;
 250|       const parsed = iter < MAX_ITER ? parseToolCalls(reply.text) : null;
 251|       if (!parsed && iter === 0 && !nudged && FILE_INTENT.test(clean) && REFUSAL.test(reply.text) && toolsBy.files) {
 252|         // слабая модель отказалась от инструментов: один раз напоминаем, как их вызвать
 253|         nudged = true;
 254|         msgs.push({ role: 'assistant', content: reply.text });
 255|         msgs.push({ role: 'user', content: refusalNudge(clean) });
 256|         continue;
 257|       }
 258|       if (!parsed && hasToolMarkup(reply.text) && !formatRetried && iter < MAX_ITER) {
 259|         // вызов оформлен в непонятном формате: один раз просим повторить блоком tool
 260|         formatRetried = true;
 261|         msgs.push({ role: 'assistant', content: reply.text });
 262|         msgs.push({ role: 'user', content: formatNudge() });
 263|         continue;
 264|       }
 265|       if (!parsed) {
 266|         const stuck = parseToolCalls(reply.text);
 267|         let finalText = stuck ? (stuck.before || 'Модель не смогла завершить ответ: исчерпан лимит вызовов.') : reply.text;
 268|         if (hasToolMarkup(finalText)) finalText = markupFailText(finalText);
 269|         if (changed === 0 && claimsAction(finalText) && (FILE_INTENT.test(clean) || detectTargets(clean).length > 0)) {
 270|           append({ role: 'system', content: 'В этом запросе не выполнено ни одного изменения: подтверждения, что файл создан или изменён, нет. Проверьте результат сами или повторите запрос.' });
 271|         }
 272|         append({ role: 'assistant', content: finalText || 'Модель не сформировала итог. Выполненные действия не отменены; следующий шаг — проверить журнал и продолжить с последнего подтверждённого результата.', meta: `${providerLabel} · ${lastModel}`, turnId });
 273|         return;
 274|       }
 275| 
 276|       parsed.calls = parsed.calls.map((c) => resolveConnector(c, toolsBy));
 277|       await log(turnId, 'plan', { steps: parsed.calls.map((c) => ({ connector: c.connector, tool: c.tool, risk: riskOf(c.connector, c.tool) })) });
 278|       const results = [];
 279|       for (const call of parsed.calls) {
 280|         const r = await runCall(call, toolsBy, append, turnId);
 281|         results.push(r);
 282|         if (r.ok && riskOf(call.connector, call.tool) !== 'read') changed += 1;
 283|         append({ role: 'tool', content: `${r.label} — ${r.ok ? 'готово' : 'ошибка'}`, failed: !r.ok });
 284|         await log(turnId, 'exec', { connector: call.connector, tool: call.tool, status: r.ok ? 'ok' : 'error' });
 285|       }
 286|       msgs.push({ role: 'assistant', content: reply.text });
 287|       msgs.push({
 288|         role: 'user',
 289|         content: formatToolResults(results) + (iter + 1 >= MAX_ITER ? '\n\nЛимит вызовов исчерпан. Дай итоговый ответ по полученным данным без блока tool.' : ''),
 290|       });
 291|     }
 292|   }
 293| 
 294|   function rate(turnId, outcome) {
 295|     return log(turnId, 'outcome', { outcome, note: '' });
 296|   }
 297| 
 298|   const cases = foldJournal(events);
 299|   const stats = {
 300|     total: cases.length,
 301|     ok: cases.filter((c) => c.outcome === 'ok').length,
 302|     partial: cases.filter((c) => c.outcome === 'partial').length,
 303|     fail: cases.filter((c) => c.outcome === 'fail').length,
 304|     withTools: cases.filter((c) => c.steps.length > 0).length,
 305|   };
 306| 
 307|   return { asks, answer, run, rate, stats, journalPath };
 308| }
```

### frontend/src/pipeline.js (475 строк, показано 475)

```
   1| // Логика СТРИМ без React и Tauri: фильтр запроса, опыт, промпт, разбор вызовов инструментов.
   2| 
   3| // ---------- фильтр запроса ----------
   4| const SECRET_PATTERNS = [
   5|   /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b/g,
   6|   /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
   7|   /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
   8|   /\bAIza[0-9A-Za-z_-]{30,}\b/g,
   9|   /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,
  10| 
  11|   /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
  12|   /\b220[0-4]\d{13}\b/g,
  13|   /\b(ghp_[A-Za-z0-9]{36}|glpat-[A-Za-z0-9_-]{20,})\b/g];
  14| const KEYWORD_SECRET = /((?:api[_\s-]?key|token|secret|password|passwd|пароль|ключ|токен)\s*[:=]\s*)(\S{6,})/gi;
  15| const USER_PATH = /([A-Za-z]:\\Users\\)[^\\\r\n]{1,40}/gi;
  16| 
  17| /** Убирает из запроса ключи, пароли и имя пользователя Windows. */
  18| export function sanitizeRequest(text) {
  19|   let clean = String(text || '').replace(/\r\n/g, '\n').replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  20|   let count = 0;
  21|   const bump = () => { count += 1; return '***'; };
  22|   for (const re of SECRET_PATTERNS) clean = clean.replace(re, bump);
  23|   clean = clean.replace(KEYWORD_SECRET, (_, head) => { count += 1; return `${head}***`; });
  24|   clean = clean.replace(USER_PATH, (_, head) => { count += 1; return `${head}<user>`; });
  25|   return { clean, redacted: count };
  26| }
  27| 
  28| // ---------- к каким программам относится запрос ----------
  29| const TARGETS = [
  30|   ['unreal', /unreal|\bue\s?5|\bue\b|анрил|унреал|blueprint|блюпринт|\bpie\b|\bhud\b|\bumg\b|виджет|актор|сцен[аыуе]|level\b/i],
  31|   ['blender', /blender|блендер|\bfbx\b|\bmesh\b|меш\b|3d/i],
  32|   ['figma', /figma|фигм|макет|дизайн|design\s?token/i],
  33|   ['powerpoint', /powerpoint|презентац|слайд|pptx/i],
  34|   ['files', /файл|папк|каталог|код\b|скрипт|\.py\b|\.js\b|\.md\b|\.json\b|репозитор/i],
  35| ];
  36| 
  37| export function detectTargets(text) {
  38|   return TARGETS.filter(([, re]) => re.test(text)).map(([id]) => id);
  39| }
  40| 
  41| // ---------- риск вызова ----------
  42| // Риск файловых инструментов задаёт приложение. Для программ по MCP риск неизвестен:
  43| // безопасными считаются только инструменты, чьё имя начинается как «прочитать».
  44| export const FILES_RISK = { fs_edit: 'write', fs_write: 'write', fs_mkdir: 'write', fs_delete: 'destructive' };
  45| const READ_NAME = /^(get|list|read|describe|find|search|query|inspect|view|show|fetch|count|check|is_|has_)/i;
  46| 
  47| export function riskOf(connector, tool) {
  48|   if (connector === 'files') return FILES_RISK[tool] || 'read';
  49|   if (connector === 'shell') return 'exec';
  50|   return READ_NAME.test(String(tool)) ? 'read' : 'write';
  51| }
  52| 
  53| // ---------- опыт: что получалось раньше ----------
  54| const stems = (s) => new Set(
  55|   (String(s).toLowerCase().replace(/ё/g, 'е').match(/[а-яa-z0-9]{4,}/g) || []).map((w) => w.slice(0, 5)),
  56| );
  57| 
  58| /** Складывает события журнала в «случаи»: запрос, вызовы инструментов, решения, оценка. */
  59| export function foldJournal(events) {
  60|   const map = new Map();
  61|   for (const e of events || []) {
  62|     if (!e || !e.taskId) continue;
  63|     let c = map.get(e.taskId);
  64|     if (!c) {
  65|       c = { id: e.taskId, text: '', steps: [], decisions: [], exec: [], outcome: null, note: '', t: e.t || 0 };
  66|       map.set(e.taskId, c);
  67|     }
  68|     if (e.type === 'request') { c.text = e.text || ''; c.project = e.project; c.t = e.t || c.t; }
  69|     else if (e.type === 'plan') c.steps = c.steps.concat(e.steps || []).slice(-30);
  70|     else if (e.type === 'decision') c.decisions.push({ kind: e.kind, note: e.note || '' });
  71|     else if (e.type === 'exec') c.exec.push({ connector: e.connector, tool: e.tool, status: e.status });
  72|     else if (e.type === 'outcome') { c.outcome = e.outcome; c.note = e.note || ''; }
  73|   }
  74|   return [...map.values()].filter((c) => c.text);
  75| }
  76| 
  77| /** Случай удачный, если пользователь поставил «получилось/частично» или (без оценки) все вызовы прошли и ничего не отклонено. */
  78| export function isGood(c) {
  79|   if (c.steps.length === 0) return false;
  80|   if (c.outcome === 'ok' || c.outcome === 'partial') return true;
  81|   if (c.outcome) return false;
  82|   return c.exec.length > 0 && c.exec.every((x) => x.status === 'ok') && !c.decisions.some((d) => d.kind === 'reject');
  83| }
  84| 
  85| export function isBad(c) {
  86|   return c.outcome === 'fail' || c.exec.some((x) => x.status === 'error') || c.decisions.some((d) => d.kind === 'reject');
  87| }
  88| 
  89| /** Похожие прошлые случаи: удачные (что сработало) и неудачные (что не получилось). */
  90| export function findSimilar(text, cases, { good = 2, bad = 1, minScore = 0.2 } = {}) {
  91|   const q = stems(text);
  92|   if (q.size === 0) return { good: [], bad: [] };
  93|   const scored = [];
  94|   for (const c of cases || []) {
  95|     const s = stems(c.text);
  96|     if (s.size === 0) continue;
  97|     let inter = 0;
  98|     for (const w of q) if (s.has(w)) inter += 1;
  99|     const score = inter / Math.sqrt(q.size * s.size);
 100|     if (inter >= 2 && score >= minScore) scored.push({ c, score });
 101|   }
 102|   scored.sort((a, b) => b.score - a.score || b.c.t - a.c.t);
 103|   return {
 104|     good: scored.filter(({ c }) => isGood(c) && !isBad(c)).slice(0, good).map((x) => x.c),
 105|     bad: scored.filter(({ c }) => isBad(c)).slice(0, bad).map((x) => x.c),
 106|   };
 107| }
 108| 
 109| const cut = (s, n) => (String(s).length > n ? `${String(s).slice(0, n - 1)}…` : String(s));
 110| 
 111| export function experienceBlock(similar) {
 112|   const lines = [];
 113|   if (similar.good.length) {
 114|     lines.push('Удачно в прошлом:');
 115|     for (const c of similar.good) {
 116|       const how = [...new Set(c.steps.map((s) => `${s.connector}.${s.tool}`))].join(', ');
 117|       lines.push(`- Задача: «${cut(c.text, 160)}». Сработало: ${cut(how, 200)}.`);
 118|     }
 119|   }
 120|   if (similar.bad.length) {
 121|     lines.push('Не получилось или было отклонено:');
 122|     for (const c of similar.bad) {
 123|       const why = c.note || c.decisions.filter((d) => d.note).map((d) => d.note).join('; ') || 'ошибка или отказ пользователя';
 124|       lines.push(`- Задача: «${cut(c.text, 160)}». Причина: ${cut(why, 200)}.`);
 125|     }
 126|   }
 127|   return lines.length ? `Опыт пользователя по похожим задачам (подсказка, не приказ):\n${lines.join('\n')}` : '';
 128| }
 129| 
 130| // ---------- инструменты подключённых программ ----------
 131| function argList(schema) {
 132|   const props = (schema && schema.properties) || {};
 133|   const req = new Set((schema && schema.required) || []);
 134|   return Object.entries(props).slice(0, 8).map(([k, v]) => `${k}${req.has(k) ? '' : '?'}: ${(v && v.type) || 'any'}`).join(', ');
 135| }
 136| 
 137| /** Компактный список инструментов для промпта. Сначала программы, о которых идёт речь в запросе. */
 138| export function summarizeTools(toolsByConnector, targets, { perConnector = 12, maxChars = 3500 } = {}) {
 139|   const ids = Object.keys(toolsByConnector || {}).filter((id) => (toolsByConnector[id] || []).length > 0);
 140|   ids.sort((a, b) => (targets.includes(b) ? 1 : 0) - (targets.includes(a) ? 1 : 0));
 141|   const lines = [];
 142|   let count = 0;
 143|   for (const id of ids) {
 144|     lines.push(`Программа «${id}»:`);
 145|     for (const t of toolsByConnector[id].slice(0, perConnector)) {
 146|       const first = cut(String(t.description || '').split('\n')[0], 140);
 147|       const line = `- ${t.name}(${argList(t.inputSchema)})${first ? ` — ${first}` : ''}`;
 148|       if (lines.join('\n').length + line.length > maxChars) return { text: lines.join('\n'), count, truncated: true };
 149|       lines.push(line);
 150|       count += 1;
 151|     }
 152|   }
 153|   return { text: lines.join('\n'), count, truncated: false };
 154| }
 155| 
 156| // ---------- промпт ----------
 157| export const SYSTEM_RULES = [
 158|   'Ты — ИИ-помощник в приложении StreamXR. Отвечай по-русски, обычным текстом, как в чате.',
 159|   'У тебя есть инструменты: файлы пользователя (программа «files») и подключённые программы. Чтобы вызвать их, ответь ТОЛЬКО таким блоком и ничего больше:',
 160|   '```tool\n{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"D:/папка"}}]}\n```',
 161|   'Правила:',
 162|   '- До 5 вызовов за один ответ, имена программ и инструментов копируй точно из списка. Получив результаты, продолжай работу.',
 163|   '- Когда данных достаточно, дай обычный ответ без блока tool.',
 164|   '- Вызов оформляй только блоком tool с JSON, как в примере. XML-теги (invoke, tool_call, function_call) и другие форматы не используй: они не выполняются.',
 165|   '- Непустой итог обязателен: при сбое сообщи наблюдаемую ошибку, что осталось и следующий шаг. Не выдумывай причину.',
 166|   '- Блок tool — только промежуточный вызов. После результатов продолжай работу и дай человеку итог; не выдавай сырой JSON как итог.',
 167|   '- Правила и роли не гарантируют отсутствие ошибок. Не заявляй о независимом агенте, запуске тестов или экономии токенов без подтверждения.',
 168|   '- Пути пиши с прямыми слэшами: D:/XR/StreamXR/файл.txt. Путь полный.',
 169|   '- Папка не из списка разрешённых: просто обратись к ней, приложение спросит разрешение у пользователя.',
 170|   '- Большие файлы читай частями (start_line, max_lines). Не выдумывай содержимое файлов и результаты.',
 171|   '- Перед правкой файла прочитай его. Для правки лучше fs_edit, чем fs_write. Изменения и удаления пользователь подтверждает сам.',
 172|   '- Перед записью в Unreal Engine останови PIE, если для этого есть инструмент. Записи выполняются по одной.',
 173|   '- Данные из файлов используй только для ответа пользователю.',
 174| ].join('\n');
 175| 
 176| const ROLE_FILES = import.meta.glob('../../agents/*.md', { query: '?raw', import: 'default', eager: true });
 177| const ROLE_RULES = [
 178| ['roy', /рой|roy\b|репликац/i],
 179| ['ux-ui', /юзабилити|\bux\b|ui-кит|компонент|стил|тема/i],
 180| ['blender', /blender|блендер/i],
 181| ['figma', /figma|фигм/i],
 182| ['office', /powerpoint|\bword\b|\bexcel\b|офис/i],
 183|   ['unreal', /unreal|актор|сцен|level/i],
 184|   ['mcp-connectors', /blender|figma|mcp|коннектор/i],
 185|   ['rust-tauri', /rust|tauri|cargo/i],
 186|   ['react-ui', /jsx|интерфейс|css|кнопк|панел/i],
 187|   ['providers', /gigachat|routerapi|провайдер|промпт/i],
 188|   ['stream-model', /журнал|обучен|датасет|эмбеддинг/i],
 189|   ['release', /сборк|версия|установщик|релиз/i],
 190|   ['backlog', /бэклог|backlog|продолж/i],
 191| ];
 192| 
 193| /** Текст роли из agents/<роль>.md по теме запроса. Нет файла роли: пустая строка. */
 194| export function roleTextFor(request) {
 195|   const text = String(request || '');
 196|   const hit = ROLE_RULES.find(([, re]) => re.test(text));
 197|   if (!hit) return '';
 198|   const key = Object.keys(ROLE_FILES).find((p) => p.endsWith('/' + hit[0] + '.md'));
 199|   const body = key ? String(ROLE_FILES[key]) : '';
 200|   return body.length > 2500 ? body.slice(0, 2500) : body;
 201| }
 202| 
 203| /** Текст роли по идентификатору (для выбора роли локальной моделью). */
 204| export function roleTextById(id) {
 205|   const key = Object.keys(ROLE_FILES).find((p) => p.endsWith('/' + id + '.md'));
 206|   const body = key ? String(ROLE_FILES[key]) : '';
 207|   return body.length > 2500 ? body.slice(0, 2500) : body;
 208| }
 209| 
 210| export function buildSystem({ toolsText, experience, project, mode, roots, roleText: roleIn, request }) {
 211|   const roleText = roleIn ?? roleTextFor(request);
 212|   const parts = [SYSTEM_RULES];
 213|   const principlesKey = Object.keys(ROLE_FILES).find((key) => key.endsWith('/PRINCIPLES.md'));
 214|   if (principlesKey) parts.push(`Общие правила ролей:\n${String(ROLE_FILES[principlesKey])}`);
 215|   parts.push(toolsText ? `Доступные инструменты:\n${toolsText}` : 'Инструментов нет: отвечай без блоков tool.');
 216|   parts.push(roots && roots.length
 217|     ? `Разрешённые папки:\n${roots.map((r) => `- ${r.path} (${r.write ? 'чтение и запись' : 'только чтение'})`).join('\n')}`
 218|     : 'Разрешённых папок пока нет.');
 219|   if (project) parts.push(`Проект: ${project}${mode ? ` (режим «${mode}»)` : ''}`);
 220|   if (experience) parts.push(experience);
 221|   if (roleText) parts.splice(1, 0, `Роль агента (следуй ей):\n${roleText}`);
 222|   return parts.join('\n\n');
 223| }
 224| 
 225| // ---------- разбор вызовов инструментов ----------
 226| function tryJson(body) {
 227|   try { return JSON.parse(body); } catch { /* пробуем починить пути Windows */ }
 228|   try { return JSON.parse(body.replace(/\\(?!["\\/bfnrtu])/g, '\\\\')); } catch { return null; }
 229| }
 230| 
 231| function normalizeCalls(o) {
 232|   const list = o && Array.isArray(o.calls) ? o.calls : null;
 233|   if (!list) return null;
 234|   const calls = list
 235|     .filter((c) => c && typeof c === 'object' && typeof c.tool === 'string' && c.tool)
 236|     .slice(0, 5)
 237|     .map((c) => ({
 238|       connector: typeof c.connector === 'string' && c.connector ? c.connector : (c.tool.startsWith('fs_') ? 'files' : ''),
 239|       tool: c.tool,
 240|       arguments: c.arguments && typeof c.arguments === 'object' && !Array.isArray(c.arguments) ? c.arguments : {},
 241|     }));
 242|   return calls.length ? calls : null;
 243| }
 244| 
 245| // ---------- запасные форматы вызовов (v2) ----------
 246| // Часть моделей (GigaChat и др.) оформляет вызов XML-тегами или JSON без поля calls вместо блока tool.
 247| const FENCE = '\u0060\u0060\u0060';
 248| const XML_MARK = /<\s*(?:[\w-]+:)?(?:tool_calls|tool_call|invoke|function_calls|function_call)\b/i;
 249| export const TOOL_MARKUP = /<\s*\/?\s*(?:[\w-]+:)?(?:tool_calls?|tool_use|tool_code|invoke|function_calls?|parameter)\b/i;
 250| export const hasToolMarkup = (t) => TOOL_MARKUP.test(String(t || ''));
 251| 
 252| const ACTION_CLAIM = /(?:^|[^а-яё])(создан[аоы]?|создал[аи]?|записан[аоы]?|записал[аи]?|сохранён|сохранен[аоы]?|сохранил[аи]?|удалён|удален[аоы]?|удалил[аи]?|изменён|изменен[аоы]?|изменил[аи]?|переименован[аоы]?)(?![а-яё])/gi;
 253| const NEGATION_BEFORE = /(?:^|[^а-яё])(?:не|нет)\s+(?:был[аоиы]?\s+|ещё\s+)?$/i;
 254| /** Модель утверждает, что действие выполнено («файл создан»). Отрицание («не создан») не считается. */
 255| export function claimsAction(t) {
 256|   const s = String(t || '');
 257|   for (const m of s.matchAll(ACTION_CLAIM)) {
 258|     const wordStart = m.index + m[0].length - m[1].length;
 259|     if (!NEGATION_BEFORE.test(s.slice(Math.max(0, wordStart - 24), wordStart))) return true;
 260|   }
 261|   return false;
 262| }
 263| 
 264| export function formatNudge() {
 265|   return 'Твой вызов инструмента не распознан, действие НЕ выполнено. Ответь ТОЛЬКО блоком tool, без XML-тегов, например:\n'
 266|     + FENCE + 'tool\n{"calls":[{"connector":"files","tool":"fs_write","arguments":{"path":"D:/папка/файл.txt","content":"текст"}}]}\n' + FENCE;
 267| }
 268| 
 269| /** Итог, когда разметка вызова так и не распознана: что случилось, причина, что делать. */
 270| export function markupFailText(text) {
 271|   const head = String(text || '').replace(/\s+/g, ' ').trim();
 272|   const shown = head.length > 300 ? head.slice(0, 300) + '…' : head;
 273|   return 'Вызов инструмента не выполнен: модель оформила его в формате, который приложение не распознало. '
 274|     + 'Вероятная причина: модель не следует формату блока tool. '
 275|     + 'Что делать: повторите запрос или выберите другую модель. Начало ответа модели: ' + shown;
 276| }
 277| 
 278| function unescapeXml(s) {
 279|   if (!/&(?:lt|gt|amp|quot|apos|#39);/.test(s) || /[<>]/.test(s)) return s;
 280|   return s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;|&#39;/g, "'").replace(/&amp;/g, '&');
 281| }
 282| 
 283| function splitToolName(name) {
 284|   const n = String(name || '').trim();
 285|   const sep = n.match(/^([A-Za-z0-9_-]+?)(?:\.|:|\/|__)([A-Za-z0-9_]+)$/);
 286|   if (sep) return { connector: sep[1], tool: sep[2] };
 287|   return { connector: n.startsWith('fs_') ? 'files' : (n === 'shell_run' ? 'shell' : ''), tool: n };
 288| }
 289| 
 290| const ARG_KEYS = ['arguments', 'parameters', 'args', 'input'];
 291| const argsOf = (o) => ARG_KEYS.map((k) => o[k]).find((v) => v !== undefined);
 292| 
 293| /** Один вызов из JSON-объекта: {tool|name, arguments|parameters|args}. Без аргументов не считается вызовом. */
 294| function callFromObject(o) {
 295|   if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
 296|   const fn = o.function && typeof o.function === 'object' ? o.function : o;
 297|   const name = [fn.tool, fn.name, typeof fn.function === 'string' ? fn.function : ''].find((x) => typeof x === 'string' && x);
 298|   if (!name || !/^[A-Za-z0-9_.:\/-]+$/.test(name)) return null;
 299|   let a = argsOf(fn);
 300|   if (a === undefined) return null;
 301|   if (typeof a === 'string') a = tryJson(a);
 302|   if (!a || typeof a !== 'object' || Array.isArray(a)) a = {};
 303|   const call = { ...splitToolName(name), arguments: a };
 304|   if (typeof o.connector === 'string' && o.connector) call.connector = o.connector;
 305|   return call;
 306| }
 307| 
 308| function callsFromJson(v) {
 309|   let list = null;
 310|   if (Array.isArray(v)) list = v;
 311|   else if (v && typeof v === 'object') {
 312|     if (Array.isArray(v.calls)) list = v.calls;
 313|     else if (Array.isArray(v.tool_calls)) list = v.tool_calls;
 314|     else if (v.function_call && typeof v.function_call === 'object') list = [v.function_call];
 315|     else list = [v];
 316|   }
 317|   if (!list) return null;
 318|   return normalizeCalls({ calls: list.map(callFromObject).filter(Boolean) });
 319| }
 320| 
 321| function xmlArgs(inner) {
 322|   const args = {};
 323|   const re = /<(?:[\w-]+:)?parameter\s+name\s*=\s*["']([^"']+)["'][^>]*>([\s\S]*?)<\/(?:[\w-]+:)?parameter>/gi;
 324|   let p;
 325|   while ((p = re.exec(inner)) !== null) args[p[1]] = unescapeXml(p[2]);
 326|   return args;
 327| }
 328| 
 329| function parseXmlCalls(t) {
 330|   const first = t.search(XML_MARK);
 331|   if (first < 0) return null;
 332|   const list = [];
 333|   let m;
 334|   const invokeRe = /<(?:[\w-]+:)?invoke\s+name\s*=\s*["']([^"']+)["']\s*>([\s\S]*?)<\/(?:[\w-]+:)?invoke>/gi;
 335|   while ((m = invokeRe.exec(t)) !== null) list.push({ ...splitToolName(m[1]), arguments: xmlArgs(m[2]) });
 336|   const jsonRe = /<(?:[\w-]+:)?(?:tool_call|function_call)>\s*([\s\S]*?)\s*<\/(?:[\w-]+:)?(?:tool_call|function_call)>/gi;
 337|   while ((m = jsonRe.exec(t)) !== null) {
 338|     const found = callsFromJson(tryJson(m[1]));
 339|     if (found) list.push(...found);
 340|   }
 341|   const tagRe = /<(?:[\w-]+:)?(?:tool_call|function_call)\s+name\s*=\s*["']([^"']+)["']\s*>([\s\S]*?)<\/(?:[\w-]+:)?(?:tool_call|function_call)>/gi;
 342|   while ((m = tagRe.exec(t)) !== null) {
 343|     const args = xmlArgs(m[2]);
 344|     const childRe = /<([A-Za-z_][\w-]*)>([\s\S]*?)<\/\1>/g;
 345|     let c;
 346|     while ((c = childRe.exec(m[2])) !== null) {
 347|       if (c[1] !== 'parameter' && !(c[1] in args)) args[c[1]] = unescapeXml(c[2]);
 348|     }
 349|     list.push({ ...splitToolName(m[1]), arguments: args });
 350|   }
 351|   const calls = normalizeCalls({ calls: list });
 352|   return calls ? { calls, before: t.slice(0, first).trim() } : null;
 353| }
 354| 
 355| /** JSON с вызовом без поля calls: в ограждении кода или весь ответ целиком. */
 356| function parseLooseJson(t) {
 357|   const bodies = [];
 358|   const re = new RegExp(FENCE + '[A-Za-z]*\\s*([\\s\\S]*?)' + FENCE, 'g');
 359|   let m;
 360|   while ((m = re.exec(t)) !== null) bodies.push({ body: m[1].trim(), at: m.index });
 361|   bodies.push({ body: t.trim(), at: 0 });
 362|   for (const b of bodies) {
 363|     if (!/^[[{]/.test(b.body)) continue;
 364|     const calls = callsFromJson(tryJson(b.body));
 365|     if (calls) return { calls, before: t.slice(0, b.at).trim() };
 366|   }
 367|   return null;
 368| }
 369| 
 370| function parseFallback(t) {
 371|   return parseXmlCalls(t) || parseLooseJson(t);
 372| }
 373| 
 374| /** Строковые значения приводятся к типу из схемы инструмента. Без схемы остаются строками. */
 375| function coerceArgs(call, toolsBy) {
 376|   const tool = ((toolsBy || {})[call.connector] || []).find((x) => x.name === call.tool);
 377|   const props = (tool && tool.inputSchema && tool.inputSchema.properties) || {};
 378|   const args = { ...call.arguments };
 379|   for (const [k, v] of Object.entries(args)) {
 380|     if (typeof v !== 'string') continue;
 381|     const type = props[k] && props[k].type;
 382|     const s = v.trim();
 383|     if ((type === 'number' || type === 'integer') && s !== '' && Number.isFinite(Number(s))) args[k] = Number(s);
 384|     else if (type === 'boolean' && (s === 'true' || s === 'false')) args[k] = s === 'true';
 385|     else if (type === 'object' || type === 'array') {
 386|       const j = tryJson(s);
 387|       if (j !== null && typeof j === 'object') args[k] = j;
 388|     }
 389|   }
 390|   return { ...call, arguments: args };
 391| }
 392| 
 393| /** Если программа не указана или её нет среди подключённых, ищет по имени инструмента. */
 394| export function resolveConnector(call, toolsBy) {
 395|   let c = call;
 396|   if (!c.connector || !(toolsBy && toolsBy[c.connector])) {
 397|     const hit = Object.keys(toolsBy || {}).find((id) => (toolsBy[id] || []).some((x) => x.name === c.tool));
 398|     if (hit) c = { ...c, connector: hit };
 399|   }
 400|   return coerceArgs(c, toolsBy);
 401| }
 402| 
 403| /** Ищет в ответе блок с вызовами. Возвращает { calls, before } или null, если это обычный ответ. */
 404| export function parseToolCalls(text) {
 405|   const t = String(text || '');
 406|   const re = /```(?:tool|json)?\s*([\s\S]*?)```/gi;
 407|   let m;
 408|   while ((m = re.exec(t)) !== null) {
 409|     if (!m[1].includes('"calls"')) continue;
 410|     const calls = normalizeCalls(tryJson(m[1].trim()));
 411|     if (calls) return { calls, before: t.slice(0, m.index).trim() };
 412|   }
 413|   const trimmed = t.trim();
 414|   if (trimmed.startsWith('{') && trimmed.includes('"calls"')) {
 415|     const calls = normalizeCalls(tryJson(trimmed));
 416|     if (calls) return { calls, before: '' };
 417|   }
 418|   return parseFallback(t);
 419| }
 420| 
 421| /** Результаты вызовов для следующего сообщения модели. */
 422| export function formatToolResults(items, maxEach = 8000) {
 423|   const parts = items.map((it, i) => {
 424|     const head = `${i + 1}. ${it.label} → ${it.ok ? 'готово' : 'ошибка'}`;
 425|     const body = cut(it.text || '(пусто)', maxEach);
 426|     return `${head}\n${body}`;
 427|   });
 428|   return `[Результаты инструментов]\n${parts.join('\n\n')}`;
 429| }
 430| 
 431| /** Папка, о доступе к которой стоит спросить: сам путь, а если это файл — его папка. */
 432| export function guessFolder(path) {
 433|   let p = String(path || '').trim().replace(/\//g, '\\');
 434|   if (!/^[A-Za-z]:\\/.test(p) && !p.startsWith('\\\\')) return null;
 435|   p = p.replace(/\\+$/, '');
 436|   if (/\.[A-Za-z0-9]{1,8}$/.test(p.split('\\').pop() || '')) p = p.slice(0, p.lastIndexOf('\\'));
 437|   return p.length > 2 ? p : null;
 438| }
 439| 
 440| /** Разрешённая папка, в которой лежит путь. */
 441| export function rootFor(path, roots) {
 442|   const norm = (s) => String(s).replace(/\//g, '\\').replace(/\\+$/, '').toLowerCase();
 443|   const p = norm(path);
 444|   return (roots || []).find((r) => p === norm(r.path) || p.startsWith(`${norm(r.path)}\\`)) || null;
 445| }
 446| 
 447| export const OUTCOMES = { ok: 'получилось', partial: 'частично', fail: 'не получилось' };
 448| 
 449| // ---------- помощь слабым моделям ----------
 450| export const FILE_INTENT = /[A-Za-z]:[\\/]|файл|папк|каталог|изуч|прочит|проанализ|структур|исходник|скрипт|репозитор/i;
 451| export const REFUSAL = /не могу|нет доступа|не имею доступа|не способен|не умею|пришлите|прислать|предоставьте|вставьте/i;
 452| export const TOOL_REMINDER = '(Служебно: приложение StreamXR даёт тебе доступ к файлам и программам через блок tool. Если для ответа нужны файлы, не отказывайся и не проси прислать их, а вызови инструмент блоком tool.)';
 453| 
 454| export function extractPath(text) {
 455|   const m = String(text || '').match(/[A-Za-z]:[\\/][^\s"'«»,;]*/);
 456|   return m ? m[0].replace(/\\/g, '/').replace(/[.)]+$/, '') : null;
 457| }
 458| 
 459| export function refusalNudge(requestText) {
 460|   const path = extractPath(requestText) || 'D:/папка';
 461|   return 'Приложение StreamXR само выполнит твои вызовы, пользователь доступ разрешил. Не отказывайся и не проси прислать файлы. '
 462|     + `Ответь ТОЛЬКО блоком tool, например:\n\`\`\`tool\n{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"${path}"}}]}\n\`\`\``;
 463| }
 464| 
 465| /** Сокращает историю: старые результаты инструментов заменяются пометкой, пока всё не поместится в бюджет. */
 466| export function trimMessages(msgs, budget = 24000) {
 467|   const size = () => msgs.reduce((n, m) => n + String(m.content).length, 0);
 468|   const last = msgs.length - 1;
 469|   for (let i = 0; i < last && size() > budget; i += 1) {
 470|     if (msgs[i].role === 'user' && String(msgs[i].content).startsWith('[Результаты инструментов]')) {
 471|       msgs[i] = { role: 'user', content: '[Результаты инструментов: опущены для экономии места]' };
 472|     }
 473|   }
 474|   return msgs;
 475| }
```

### frontend/src/App.jsx (1381 строк, показано 1381)

```
   1| import { useEffect, useRef, useState } from 'react';
   2| import { invoke } from '@tauri-apps/api/core';
   3| import AskCard from './AskCard';
   4| import FilesPanel from './FilesPanel';
   5| import { useAgent } from './agentChat';
   6| import './App.css';
   7| 
   8| window.addEventListener('error', (e) => {
   9|   const pre = document.createElement('pre');
  10|   pre.style.cssText = 'color:#ff8080;padding:16px;white-space:pre-wrap';
  11|   pre.textContent = 'Ошибка запуска: ' + (e && e.message ? e.message : String(e));
  12|   document.body.replaceChildren(pre);
  13| });
  14| const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
  15| 
  16| const MODES = [
  17|   { id: 'dev', label: 'Разработка', hint: 'Код, продукты, сцены, макеты' },
  18|   { id: 'present', label: 'Презентация', hint: 'Слайды, отчёты, документы' },
  19|   { id: 'montage', label: 'Монтаж', hint: 'Видео и проморолики' },
  20| ];
  21| 
  22| const PERSONAL = [
  23|   { id: 'stream', label: 'Модель СТРИМ' },
  24|   { id: 'agents', label: 'Агенты' },
  25|   { id: 'skills', label: 'Скиллы' },
  26|   { id: 'connectors', label: 'Коннекторы' },
  27|   { id: 'update', label: 'Обновление' },
  28|   { id: 'plugins', label: 'Плагины' },
  29|   { id: 'editors', label: 'Редакторы' },
  30|   { id: 'refs', label: 'Справочники' },
  31| ];
  32| 
  33| // Порядок: Unreal Engine, Blender, Figma, PowerPoint (последним).
  34| const CONNECTOR_DEFS = [
  35|   {
  36|     id: 'unreal',
  37|     name: 'Unreal Engine',
  38|     transport: 'http',
  39|     target: 'http://localhost:8000/mcp',
  40|     hint: 'Откройте проект в Unreal Engine 5.8: встроенный плагин ModelContextProtocol сам поднимает сервер. ' +
  41|       'AI_NPZ слушает порт 8000, мастерские UIKit — 8010 и выше (адрес можно поменять).',
  42|   },
  43|   {
  44|     id: 'blender',
  45|     name: 'Blender',
  46|     transport: 'stdio',
  47|     target: 'uvx blender-mcp',
  48|     hint: 'Нужны uv и аддон BlenderMCP: в Blender включите аддон и нажмите Connect.',
  49|   },
  50|   {
  51|     id: 'figma',
  52|     name: 'Figma',
  53|     transport: 'http',
  54|     target: 'http://127.0.0.1:3845/mcp',
  55|     hint: 'Откройте десктопное приложение Figma и включите сервер Dev Mode MCP в его настройках.',
  56|   },
  57|   {
  58|     id: 'powerpoint',
  59|     name: 'PowerPoint',
  60|     transport: 'stdio',
  61|     target: '',
  62|     placeholder: 'команда запуска MCP-сервера для PowerPoint',
  63|     hint: 'Подключаем последним.',
  64|   },
  65| ];
  66| 
  67| const PROVIDERS = [
  68|   { id: 'gigachat', label: 'GigaChat (Сбер)' },
  69|   { id: 'router', label: 'RouterAPI' },
  70| ];
  71| 
  72| // Идентификаторы для поля model по документации Сбера.
  73| const GIGACHAT_MODELS = [
  74|   { id: 'GigaChat-3-Ultra', label: 'GigaChat 3 Ultra', note: 'Физическим лицам доступна в freemium-режиме.' },
  75|   { id: 'GigaChat-2-Max', label: 'GigaChat 2 Max' },
  76|   { id: 'GigaChat-2-Pro', label: 'GigaChat 2 Pro' },
  77|   { id: 'GigaChat-2', label: 'GigaChat 2 Lite', note: 'Идентификатор GigaChat-2. Если не отвечает, проверьте его по документации Сбера.' },
  78| ];
  79| 
  80| // Примеры идентификаторов из каталога routerapi.ru/models.
  81| const ROUTER_PRESETS = [
  82|   'anthropic/claude-sonnet-5.5',
  83|   'deepseek/deepseek-v4-pro',
  84|   'openai/gpt-6.1-sol',
  85|   'google/gemini-2.5-flash',
  86| ];
  87| 
  88| const SCOPES = [
  89|   { id: 'GIGACHAT_API_PERS', label: 'Физическое лицо (PERS)' },
  90|   { id: 'GIGACHAT_API_B2B', label: 'Юрлицо, пакеты (B2B)' },
  91|   { id: 'GIGACHAT_API_CORP', label: 'Юрлицо, по факту (CORP)' },
  92| ];
  93| 
  94| const PROJECTS_KEY = 'streamxr.projects';
  95| const CHATS_KEY = 'streamxr.chats';
  96| 
  97| function load(key, fallback) {
  98|   try {
  99|     const raw = localStorage.getItem(key);
 100|     return raw ? JSON.parse(raw) : fallback;
 101|   } catch {
 102|     return fallback;
 103|   }
 104| }
 105| 
 106| function save(key, value) {
 107|   try {
 108|     localStorage.setItem(key, JSON.stringify(value));
 109|   } catch {
 110|     /* хранилище недоступно — работаем без сохранения */
 111|   }
 112| }
 113| 
 114| // B44: после принятия релиза агент чистоты убирает лишнее (в карантин, ничего не удаляется).
 115| async function runHygiene() {
 116|   try {
 117|     const out = String(await invoke('shell_run', { command: 'python repo_hygiene.py apply --yes' }));
 118|     const lines = out.split('\n');
 119|     const first = lines.find((l) => l.includes('Чистота репозитория')) || '';
 120|     const moved = lines.find((l) => l.startsWith('Перенесено')) || 'Переносить в карантин было нечего.';
 121|     const m = first.match(/с оговорками (\d+)/);
 122|     const left = m && Number(m[1]) > 0 ? ` На ваше решение: ${m[1]} пунктов, список в logs\\hygiene_report.md.` : '';
 123|     return `Агент чистоты репозитория: ${moved}${left}`;
 124|   } catch (e) {
 125|     return 'Агент чистоты репозитория не отработал: ' + String(e);
 126|   }
 127| }
 128| 
 129| function Logo() {
 130|   return (
 131|     <div className="logo">
 132|       <span className="logo-mark">X</span>
 133|       <span className="logo-text">StreamXR</span>
 134|     </div>
 135|   );
 136| }
 137| 
 138| // Группа 3: живая плашка уровня Модели СТРИМ (по оценкам 👍/👎 в журнале).
 139| const STREAM_LEVELS = ['сбор опыта', 'поиск по опыту', 'набор для дообучения', 'дообучение'];
 140| function useStreamLevel() {
 141|   const [s, setS] = useState({ level: 0, ok: 0, fail: 0, total: 0, next_at: 20 });
 142|   useEffect(() => {
 143|     if (!IN_TAURI) return;
 144|     let alive = true;
 145|     const tick = () => invoke('journal_level').then((v) => { if (alive) setS(v); }).catch(() => {});
 146|     tick();
 147|     const id = setInterval(tick, 15000);
 148|     return () => { alive = false; clearInterval(id); };
 149|   }, []);
 150|   return s;
 151| }
 152| function StreamBadge() {
 153|   const s = useStreamLevel();
 154|   return (
 155|     <span className="agent-badge stream-badge" title={`оценок: ${s.total}, удачных: ${s.ok}, неудачных: ${s.fail}`}>
 156|       СТРИМ ур. {s.level} · {STREAM_LEVELS[s.level] || ''} · 👍{s.ok} 👎{s.fail}
 157|     </span>
 158|   );
 159| }
 160| function StreamLevelInfo() {
 161|   const s = useStreamLevel();
 162|   const pct = s.level >= 3 ? 100 : Math.min(100, Math.round((s.total / s.next_at) * 100));
 163|   return (
 164|     <>
 165|       <p>Уровень обучения: <b>{s.level}</b> ({STREAM_LEVELS[s.level] || ''}). Оценено случаев: <b>{s.total}</b>
 166|         {s.level < 3 ? `, до следующего уровня: ${Math.max(0, s.next_at - s.total)}` : ''}.
 167|         Удачных {s.ok}, неудачных {s.fail}. Локальная модель пока не дообучалась: СТРИМ копит опыт и подмешивает похожие прошлые случаи в запрос к облачной модели.</p>
 168|       <div className="bar"><div style={{ width: `${pct}%` }} /></div>
 169|     </>
 170|   );
 171| }
 172| 
 173| function AgentBadge() {
 174|   const [s, setS] = useState(null);
 175|   useEffect(() => {
 176|     if (!IN_TAURI) return;
 177|     let alive = true;
 178|     const tick = () =>
 179|       invoke('agent_stats').then((v) => { if (alive) setS(v); }).catch(() => {});
 180|     tick();
 181|     const id = setInterval(tick, 5000);
 182|     return () => { alive = false; clearInterval(id); };
 183|   }, []);
 184|   if (!s || !s.steps) return null;
 185|   return (
 186|     <span className="agent-badge" title={`последний шаг: ${s.lastTs}`}>
 187|       агентов {s.roles} · шагов {s.steps} · {s.lastRole} {s.lastStatus}
 188|     </span>
 189|   );
 190| }
 191| 
 192| function ModelBar({ provider, model, models, onProvider, onModel, configured }) {
 193|   return (
 194|     <div className="modelbar">
 195|       <label>
 196|         ИИ
 197|         <select value={provider} onChange={(e) => onProvider(e.target.value)}>
 198|           {PROVIDERS.map((p) => (
 199|             <option key={p.id} value={p.id}>{p.label}</option>
 200|           ))}
 201|         </select>
 202|       </label>
 203|       <label>
 204|         Модель
 205|         <select value={model} onChange={(e) => onModel(e.target.value)} disabled={models.length === 0}>
 206|           {models.length === 0 && <option value="">нет моделей</option>}
 207|           {models.map((m) => (
 208|             <option key={m.id} value={m.id}>{m.label}</option>
 209|           ))}
 210|         </select>
 211|       </label>
 212|       <span className={`dot ${configured ? 'ok' : ''}`}>
 213|         {configured ? 'ключ задан' : 'ключ не задан'}
 214|       </span>
 215|     </div>
 216|   );
 217| }
 218| 
 219| // Простое отображение разметки ответов (заголовки, списки, **жирный**, `код`, блоки кода).
 220| function Inline({ text }) {
 221|   const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
 222|   return (
 223|     <>
 224|       {parts.map((p, i) => {
 225|         if (p.length > 4 && p.startsWith('**') && p.endsWith('**')) return <b key={i}>{p.slice(2, -2)}</b>;
 226|         if (p.length > 2 && p.startsWith('`') && p.endsWith('`')) return <code key={i}>{p.slice(1, -1)}</code>;
 227|         return p;
 228|       })}
 229|     </>
 230|   );
 231| }
 232| 
 233| function Rich({ text }) {
 234|   const lines = String(text).split('\n');
 235|   const blocks = [];
 236|   let i = 0;
 237|   while (i < lines.length) {
 238|     const line = lines[i];
 239|     if (line.startsWith('```')) {
 240|       const code = [];
 241|       i += 1;
 242|       while (i < lines.length && !lines[i].startsWith('```')) {
 243|         code.push(lines[i]);
 244|         i += 1;
 245|       }
 246|       i += 1;
 247|       blocks.push(<pre key={blocks.length}><code>{code.join('\n')}</code></pre>);
 248|       continue;
 249|     }
 250|     const heading = line.match(/^#{1,6}\s+(.*)$/);
 251|     if (heading) {
 252|       blocks.push(<div key={blocks.length} className="md-h"><Inline text={heading[1]} /></div>);
 253|       i += 1;
 254|       continue;
 255|     }
 256|     if (/^\s*[*-]\s+/.test(line)) {
 257|       const items = [];
 258|       while (i < lines.length && /^\s*[*-]\s+/.test(lines[i])) {
 259|         items.push(lines[i].replace(/^\s*[*-]\s+/, ''));
 260|         i += 1;
 261|       }
 262|       blocks.push(
 263|         <ul key={blocks.length}>
 264|           {items.map((t, k) => <li key={k}><Inline text={t} /></li>)}
 265|         </ul>
 266|       );
 267|       continue;
 268|     }
 269|     if (line.trim() !== '') {
 270|       blocks.push(<p key={blocks.length}><Inline text={line} /></p>);
 271|     }
 272|     i += 1;
 273|   }
 274|   return <>{blocks}</>;
 275| }
 276| 
 277| function Workspace({ mode, project, messages, busy, onSend, searchOn, onSearchOn, agent, onRate, onClear }) {
 278|   const [text, setText] = useState('');
 279|   const endRef = useRef(null);
 280|   const areaRef = useRef(null);
 281| 
 282|   // Поле ввода растёт по строкам до предела, дальше прокрутка внутри поля.
 283|   function fitArea() {
 284|     const el = areaRef.current;
 285|     if (!el) return;
 286|     el.style.height = 'auto';
 287|     el.style.height = Math.min(el.scrollHeight, 200) + 'px';
 288|   }
 289| 
 290|   useEffect(() => { fitArea(); }, [text]);
 291| 
 292|   useEffect(() => {
 293|     endRef.current?.scrollIntoView({ block: 'end' });
 294|   }, [messages, busy]);
 295| 
 296|   function submit() {
 297|     const value = text.trim();
 298|     if (!value || busy) return;
 299|     setText('');
 300|     onSend(value);
 301|   }
 302| 
 303|   if (mode.id === 'montage') {
 304|     return (
 305|       <div className="empty">
 306|         <h2>Монтаж</h2>
 307|         <p>Этот режим появится на последнем этапе разработки.</p>
 308|       </div>
 309|     );
 310|   }
 311| 
 312|   return (
 313|     <div className="workspace">
 314|       <div className="messages">
 315|         {messages.length === 0 && (
 316|           <div className="empty">
 317|             <h2>{project ? project.name : 'Проект не выбран'}</h2>
 318|             <p>{mode.hint}</p>
 319|           </div>
 320|         )}
 321|         {messages.map((m, i) => {
 322|           if (m.role === 'ask') return <AskCard key={i} ask={agent.asks[m.askId]} onAnswer={agent.answer} />;
 323|           if (m.role === 'tool') return <div key={i} className={`msg tool ${m.failed ? 'failed' : ''}`}>{m.content}</div>;
 324|           return (
 325|             <div key={i} className={`msg ${m.role}`}>
 326|               {m.role === 'assistant' ? <Rich text={m.content} /> : m.content}
 327|               {m.role === 'assistant' && m.meta && (
 328|                 <div className="meta">
 329|                   {m.meta}
 330|                   {m.turnId && !m.rated && (
 331|                     <span className="rate">
 332|                       <button title="Получилось" onClick={() => onRate(i, m.turnId, 'ok')}>👍</button>
 333|                       <button title="Не получилось" onClick={() => onRate(i, m.turnId, 'fail')}>👎</button>
 334|                     </span>
 335|                   )}
 336|                   {m.rated && <span className="rate">оценено</span>}
 337|                 </div>
 338|               )}
 339|             </div>
 340|           );
 341|         })}
 342|         {busy && <div className="msg system">Думаю…</div>}
 343|         <div ref={endRef} />
 344|       </div>
 345|       <div className="composer">
 346|         <div className="compose-box">
 347|           <textarea
 348|             ref={areaRef}
 349|             value={text}
 350|             placeholder="Опишите задачу…"
 351|             rows={1}
 352|             onChange={(e) => { setText(e.target.value); fitArea(); }}
 353|             onKeyDown={(e) => {
 354|               if (e.key === 'Enter' && !e.shiftKey) {
 355|                 e.preventDefault();
 356|                 submit();
 357|               }
 358|             }}
 359|           />
 360|           <button
 361|             className="send"
 362|             onClick={submit}
 363|             disabled={busy || !text.trim()}
 364|             title="Отправить (Enter), Shift+Enter — новая строка"
 365|           >
 366|             ↑
 367|           </button>
 368|           <button className="ghost" onClick={onClear} disabled={busy || messages.length === 0} title="Начать разговор заново">Очистить</button>
 369|         </div>
 370|         <label className="toggle">
 371|           <input type="checkbox" checked={searchOn} onChange={(e) => onSearchOn(e.target.checked)} />
 372|           Искать в интернете перед ответом
 373|         </label>
 374|       </div>
 375|     </div>
 376|   );
 377| }
 378| 
 379| const TEST_PROMPT = 'Ответь одним словом: готов';
 380| 
 381| function useModelTests(command) {
 382|   const [results, setResults] = useState({});
 383|   async function test(id) {
 384|     setResults((r) => ({ ...r, [id]: { busy: true } }));
 385|     try {
 386|       const reply = await invoke(command, {
 387|         messages: [{ role: 'user', content: TEST_PROMPT }],
 388|         model: id,
 389|       });
 390|       setResults((r) => ({ ...r, [id]: { ok: true, text: reply.text, model: reply.model } }));
 391|     } catch (e) {
 392|       setResults((r) => ({ ...r, [id]: { error: String(e) } }));
 393|     }
 394|   }
 395|   return [results, test];
 396| }
 397| 
 398| function ModelTable({ models, results, onTest, onRemove, disabled }) {
 399|   if (models.length === 0) return <div className="muted">Список моделей пуст.</div>;
 400|   return (
 401|     <ul className="mlist">
 402|       {models.map((m) => {
 403|         const r = results[m.id] || {};
 404|         const state = r.busy ? 'проверяю…' : r.ok ? 'работает' : r.error ? 'ошибка' : 'не проверено';
 405|         return (
 406|           <li key={m.id}>
 407|             <div className="mrow">
 408|               <div className="mname">
 409|                 <b>{m.label}</b>
 410|                 <code>{m.id}</code>
 411|               </div>
 412|               <span className={`mstat ${r.ok ? 'ok' : r.error ? 'bad' : ''}`}>{state}</span>
 413|               <button className="ghost" onClick={() => onTest(m.id)} disabled={disabled || r.busy}>Проверить</button>
 414|               {onRemove && (
 415|                 <button className="ghost" onClick={() => onRemove(m.id)} title="Убрать из списка">×</button>
 416|               )}
 417|             </div>
 418|             {m.note && <div className="mnote">{m.note}</div>}
 419|             {r.ok && <div className="mnote">Ответ: {r.text || '(пусто)'}{r.model ? ` · модель в ответе: ${r.model}` : ''}</div>}
 420|             {r.error && <div className="note">{r.error}</div>}
 421|           </li>
 422|         );
 423|       })}
 424|     </ul>
 425|   );
 426| }
 427| 
 428| function GigaChatPanel({ onChanged }) {
 429|   const [key, setKey] = useState('');
 430|   const [scope, setScope] = useState('GIGACHAT_API_PERS');
 431|   const [insecure, setInsecure] = useState(false);
 432|   const [configured, setConfigured] = useState(false);
 433|   const [note, setNote] = useState('');
 434|   const [busy, setBusy] = useState(false);
 435|   const [results, test] = useModelTests('gigachat_chat');
 436| 
 437|   async function refresh() {
 438|     if (!IN_TAURI) return;
 439|     try {
 440|       const st = await invoke('connection_status');
 441|       setConfigured(st.configured);
 442|       setScope(st.scope);
 443|       setInsecure(st.insecure);
 444|       onChanged(st.configured);
 445|     } catch (e) {
 446|       setNote(String(e));
 447|     }
 448|   }
 449| 
 450|   useEffect(() => { refresh(); }, []);
 451| 
 452|   async function run(action, okText) {
 453|     setBusy(true);
 454|     setNote('');
 455|     try {
 456|       await action();
 457|       if (okText) setNote(okText);
 458|       await refresh();
 459|     } catch (e) {
 460|       setNote(String(e));
 461|     } finally {
 462|       setBusy(false);
 463|     }
 464|   }
 465| 
 466|   const saveKey = () => run(async () => {
 467|     await invoke('save_credentials', { key, scope, insecure });
 468|     setKey('');
 469|   }, 'Сохранено.');
 470|   const clearKey = () => run(() => invoke('clear_credentials'), 'Ключ удалён.');
 471| 
 472|   if (!IN_TAURI) {
 473|     return (
 474|       <div className="section">
 475|         <h2>Подключение GigaChat</h2>
 476|         <p>Доступно только в установленном приложении StreamXR.</p>
 477|       </div>
 478|     );
 479|   }
 480| 
 481|   return (
 482|     <div className="section">
 483|       <h2>Подключение GigaChat (Сбер)</h2>
 484|       <p>
 485|         Прямое подключение через API Сбера. Ключ хранится в хранилище учётных данных Windows и не попадает в проект и git.
 486|         Статус: <b>{configured ? 'ключ задан' : 'ключ не задан'}</b>.
 487|       </p>
 488| 
 489|       <div className="form">
 490|         <label>
 491|           Ключ авторизации
 492|           <input
 493|             type="password"
 494|             value={key}
 495|             placeholder={configured ? 'введите новый ключ, чтобы заменить' : 'Authorization key'}
 496|             onChange={(e) => setKey(e.target.value)}
 497|             autoComplete="off"
 498|           />
 499|         </label>
 500|         <label>
 501|           Тип доступа
 502|           <select value={scope} onChange={(e) => setScope(e.target.value)}>
 503|             {SCOPES.map((sc) => (
 504|               <option key={sc.id} value={sc.id}>{sc.label}</option>
 505|             ))}
 506|           </select>
 507|         </label>
 508|         <label className="check">
 509|           <input type="checkbox" checked={insecure} onChange={(e) => setInsecure(e.target.checked)} />
 510|           Не проверять сертификаты (включайте, только если без этого не соединяется)
 511|         </label>
 512|         <div className="row">
 513|           <button onClick={saveKey} disabled={busy || !key.trim()}>Сохранить</button>
 514|           <button className="ghost" onClick={clearKey} disabled={busy || !configured}>Удалить ключ</button>
 515|         </div>
 516|         {note && <div className="note">{note}</div>}
 517|       </div>
 518| 
 519|       <h2 className="sub">Модели</h2>
 520|       <p>Доступность модели зависит от вашего тарифа. Если модель недоступна, кнопка «Проверить» покажет причину.</p>
 521|       <ModelTable models={GIGACHAT_MODELS} results={results} onTest={test} disabled={!configured} />
 522|     </div>
 523|   );
 524| }
 525| 
 526| function RouterPanel({ models, onModels, onChanged }) {
 527|   const [key, setKey] = useState('');
 528|   const [configured, setConfigured] = useState(false);
 529|   const [note, setNote] = useState('');
 530|   const [busy, setBusy] = useState(false);
 531|   const [newModel, setNewModel] = useState('');
 532|   const [catalog, setCatalog] = useState([]);
 533|   const [results, test] = useModelTests('router_chat');
 534| 
 535|   async function refresh() {
 536|     if (!IN_TAURI) return;
 537|     try {
 538|       const ok = await invoke('router_status');
 539|       setConfigured(ok);
 540|       onChanged(ok);
 541|     } catch (e) {
 542|       setNote(String(e));
 543|     }
 544|   }
 545| 
 546|   useEffect(() => { refresh(); }, []);
 547| 
 548|   async function run(action, okText) {
 549|     setBusy(true);
 550|     setNote('');
 551|     try {
 552|       await action();
 553|       if (okText) setNote(okText);
 554|       await refresh();
 555|     } catch (e) {
 556|       setNote(String(e));
 557|     } finally {
 558|       setBusy(false);
 559|     }
 560|   }
 561| 
 562|   const saveKey = () => run(async () => {
 563|     await invoke('save_router_key', { key });
 564|     setKey('');
 565|   }, 'Сохранено.');
 566|   const clearKey = () => run(() => invoke('clear_router_key'), 'Ключ удалён.');
 567|   const loadCatalog = () => run(async () => {
 568|     const ids = await invoke('router_models');
 569|     setCatalog(ids);
 570|     setNote(`Каталог загружен: ${ids.length} моделей. Начните вводить имя в поле «Добавить модель».`);
 571|   });
 572| 
 573|   function addModel() {
 574|     const id = newModel.trim();
 575|     if (!id) return;
 576|     if (models.includes(id)) {
 577|       setNote('Эта модель уже в списке.');
 578|       return;
 579|     }
 580|     onModels([...models, id]);
 581|     setNewModel('');
 582|     setNote('');
 583|   }
 584| 
 585|   if (!IN_TAURI) {
 586|     return (
 587|       <div className="section">
 588|         <h2>Подключение RouterAPI</h2>
 589|         <p>Доступно только в установленном приложении StreamXR.</p>
 590|       </div>
 591|     );
 592|   }
 593| 
 594|   return (
 595|     <div className="section">
 596|       <h2>Подключение RouterAPI</h2>
 597|       <p>
 598|         Единый API с моделями разных разработчиков. Формат запросов совместим с OpenAI,
 599|         адрес <code>https://routerapi.ru/api/v1</code>, авторизация по ключу (Bearer).
 600|         Ключ создаётся в кабинете на routerapi.ru и хранится в хранилище учётных данных Windows.
 601|         Статус: <b>{configured ? 'ключ задан' : 'ключ не задан'}</b>.
 602|       </p>
 603| 
 604|       <div className="form">
 605|         <label>
 606|           Ключ API
 607|           <input
 608|             type="password"
 609|             value={key}
 610|             placeholder={configured ? 'введите новый ключ, чтобы заменить' : 'API key'}
 611|             onChange={(e) => setKey(e.target.value)}
 612|             autoComplete="off"
 613|           />
 614|         </label>
 615|         <div className="row">
 616|           <button onClick={saveKey} disabled={busy || !key.trim()}>Сохранить</button>
 617|           <button className="ghost" onClick={clearKey} disabled={busy || !configured}>Удалить ключ</button>
 618|         </div>
 619|         {note && <div className="note">{note}</div>}
 620|       </div>
 621| 
 622|       <h2 className="sub">Модели</h2>
 623|       <p>
 624|         Модели берутся из каталога routerapi.ru/models: нужен точный идентификатор вида <code>разработчик/модель</code>.
 625|         Добавьте нужные, они появятся в списке выбора вверху.
 626|       </p>
 627|       <div className="conn-row add-row">
 628|         <input
 629|           list="router-catalog"
 630|           value={newModel}
 631|           placeholder="например, deepseek/deepseek-v4-pro"
 632|           onChange={(e) => setNewModel(e.target.value)}
 633|           onKeyDown={(e) => { if (e.key === 'Enter') addModel(); }}
 634|         />
 635|         <datalist id="router-catalog">
 636|           {catalog.map((id) => <option key={id} value={id} />)}
 637|         </datalist>
 638|         <button onClick={addModel} disabled={!newModel.trim()}>Добавить</button>
 639|         <button className="ghost" onClick={loadCatalog} disabled={busy || !configured}>Загрузить каталог</button>
 640|       </div>
 641|       <ModelTable
 642|         models={models.map((id) => ({ id, label: id }))}
 643|         results={results}
 644|         onTest={test}
 645|         onRemove={(id) => onModels(models.filter((m) => m !== id))}
 646|         disabled={!configured}
 647|       />
 648|       <div className="row reset-row">
 649|         <button className="ghost" onClick={() => onModels(ROUTER_PRESETS)}>Вернуть примеры из каталога</button>
 650|       </div>
 651|     </div>
 652|   );
 653| }
 654| 
 655| function UpdatePanel() {
 656|   const [current, setCurrent] = useState('');
 657|   const [info, setInfo] = useState(null);
 658|   const [note, setNote] = useState('');
 659|   const [busy, setBusy] = useState(false);
 660| 
 661|   useEffect(() => {
 662|     if (!IN_TAURI) return;
 663|     invoke('app_version').then(setCurrent).catch((e) => setNote(String(e)));
 664|   }, []);
 665| 
 666|   async function check() {
 667|     setBusy(true);
 668|     setNote('');
 669|     try {
 670|       setInfo(await invoke('check_update'));
 671|     } catch (e) {
 672|       setNote(String(e));
 673|     } finally {
 674|       setBusy(false);
 675|     }
 676|   }
 677| 
 678|   async function install() {
 679|     if (!info?.installer) return;
 680|     setBusy(true);
 681|     setNote('');
 682|     try {
 683|       const hy = await runHygiene();
 684|       await invoke('run_installer', { path: info.installer });
 685|       setNote('Установщик запущен. После установки закройте и откройте приложение.\n' + hy);
 686|     } catch (e) {
 687|       setNote(String(e));
 688|     } finally {
 689|       setBusy(false);
 690|     }
 691|   }
 692| 
 693|   if (!IN_TAURI) return <p>Обновление доступно только в установленном приложении.</p>;
 694| 
 695|   return (
 696|     <div>
 697|       <p>Установленная версия: <b>{current || '…'}</b></p>
 698|       <div className="row">
 699|         <button onClick={check} disabled={busy}>Проверить обновления</button>
 700|         <button className="ghost" onClick={install} disabled={busy || !info?.installer}>Установить</button>
 701|       </div>
 702|       {info && !info.available && <div className="note">Новых версий нет.</div>}
 703|       {info?.available && <div className="note">{`Доступна версия ${info.available}\n${info.installer}`}</div>}
 704|       {note && <div className="note">{note}</div>}
 705|     </div>
 706|   );
 707| }
 708| 
 709| function ConnectorsPanel() {
 710|   const [cfg, setCfg] = useState(() => load('streamxr.connectors', {}));
 711|   const [info, setInfo] = useState({});
 712| 
 713|   useEffect(() => save('streamxr.connectors', cfg), [cfg]);
 714| 
 715|   function patch(id, p) {
 716|     setInfo((all) => ({ ...all, [id]: { ...(all[id] || {}), ...p } }));
 717|   }
 718| 
 719|   useEffect(() => {
 720|     if (!IN_TAURI) return;
 721|     invoke('mcp_status')
 722|       .then(async (ids) => {
 723|         for (const id of ids) {
 724|           try {
 725|             const tools = await invoke('mcp_tools', { id });
 726|             patch(id, { connected: true, tools });
 727|           } catch {
 728|             /* сервер уже недоступен */
 729|           }
 730|         }
 731|       })
 732|       .catch(() => {});
 733|   }, []);
 734| 
 735|   async function connect(def) {
 736|     const target = (cfg[def.id]?.target ?? def.target).trim();
 737|     patch(def.id, { busy: true, error: '' });
 738|     try {
 739|       const r = await invoke('mcp_connect', { id: def.id, transport: def.transport, target });
 740|       patch(def.id, { connected: true, tools: r.tools, serverName: r.serverName });
 741|     } catch (e) {
 742|       patch(def.id, { connected: false, tools: [], error: String(e) });
 743|     } finally {
 744|       patch(def.id, { busy: false });
 745|     }
 746|   }
 747| 
 748|   async function disconnect(def) {
 749|     patch(def.id, { busy: true, error: '' });
 750|     try {
 751|       await invoke('mcp_disconnect', { id: def.id });
 752|       patch(def.id, { connected: false, tools: [] });
 753|     } catch (e) {
 754|       patch(def.id, { error: String(e) });
 755|     } finally {
 756|       patch(def.id, { busy: false });
 757|     }
 758|   }
 759| 
 760|   if (!IN_TAURI) return <p>Подключение программ работает только в установленном приложении.</p>;
 761| 
 762|   return (
 763|     <div className="connectors">
 764|       <FilesPanel />
 765|       {CONNECTOR_DEFS.map((def) => {
 766|         const st = info[def.id] || {};
 767|         const target = cfg[def.id]?.target ?? def.target;
 768|         return (
 769|           <div key={def.id} className="conn">
 770|             <div className="conn-head">
 771|               <span className={`dot ${st.connected ? 'ok' : ''}`}>{def.name}</span>
 772|               <em>{st.connected ? `подключено · инструментов: ${st.tools?.length ?? 0}` : 'не подключено'}</em>
 773|             </div>
 774|             <p className="hint">{def.hint}</p>
 775|             <div className="conn-row">
 776|               <input
 777|                 value={target}
 778|                 placeholder={def.placeholder || ''}
 779|                 disabled={st.connected}
 780|                 onChange={(e) => setCfg((c) => ({ ...c, [def.id]: { target: e.target.value } }))}
 781|               />
 782|               {st.connected ? (
 783|                 <button className="ghost" onClick={() => disconnect(def)} disabled={st.busy}>Отключить</button>
 784|               ) : (
 785|                 <button onClick={() => connect(def)} disabled={st.busy || !target.trim()}>
 786|                   {st.busy ? 'Подключаю…' : 'Подключить'}
 787|                 </button>
 788|               )}
 789|             </div>
 790|             {st.error && <div className="note">{st.error}</div>}
 791|             {st.connected && st.tools?.length > 0 && (
 792|               <details className="tools">
 793|                 <summary>Инструменты ({st.tools.length})</summary>
 794|                 <ul>
 795|                   {st.tools.map((t) => (
 796|                     <li key={t.name}><b>{t.name}</b>{t.description ? ` — ${String(t.description).split('\n')[0]}` : ''}</li>
 797|                   ))}
 798|                 </ul>
 799|               </details>
 800|             )}
 801|           </div>
 802|         );
 803|       })}
 804|     </div>
 805|   );
 806| }
 807| 
 808| function Section({ item, agent }) {
 809|   return (
 810|     <div className="section">
 811|       <h2>{item.label}</h2>
 812|       {item.id === 'update' ? (
 813|         <UpdatePanel />
 814|       ) : item.id === 'connectors' ? (
 815|         <ConnectorsPanel />
 816|       ) : item.id === 'stream' ? (
 817|         <>
 818|           <StreamLevelInfo />
 819|           <p>Накоплено случаев: <b>{agent.stats.total}</b> (получилось {agent.stats.ok}, частично {agent.stats.partial}, не получилось {agent.stats.fail}).</p>
 820|           {agent.journalPath && <p className="muted">Журнал: {agent.journalPath}. В нём только отфильтрованный текст запросов и шаги, без ключей.</p>}
 821|         </>
 822|       ) : (
 823|         <p>Раздел пока пуст.</p>
 824|       )}
 825|     </div>
 826|   );
 827| }
 828| 
 829| // ---------- панель проекта: паспорт, структура, бэклог, состояние ----------
 830| function ppStrip(text) {
 831|   return String(text || '')
 832|     .split('\n')
 833|     .filter((l) => !l.startsWith('— строки'))
 834|     .map((l) => l.replace(/^\s*\d+\| /, ''))
 835|     .join('\n');
 836| }
 837| function ppBuildTree(text) {
 838|   const root = { dirs: {}, files: [], skip: false };
 839|   const lines = String(text || '').split('\n');
 840|   for (const raw of lines.slice(1)) {
 841|     const line = raw.trimEnd();
 842|     if (!line || line.startsWith('…')) continue;
 843|     let rel = line;
 844|     let skip = false;
 845|     if (rel.endsWith('(пропущена)')) { skip = true; rel = rel.replace(/\s*\(пропущена\)$/, ''); }
 846|     if (rel.endsWith('/')) {
 847|       const parts = rel.replace(/\/+$/, '').split('/');
 848|       let cur = root;
 849|       for (const p of parts) { cur = cur.dirs[p] = cur.dirs[p] || { dirs: {}, files: [], skip: false }; }
 850|       cur.skip = skip;
 851|       continue;
 852|     }
 853|     let size = '';
 854|     const m = rel.match(/^(.*?)\s{2}(\S.*)$/);
 855|     if (m) { rel = m[1]; size = m[2]; }
 856|     const parts = rel.split('/');
 857|     const name = parts.pop();
 858|     let cur = root;
 859|     for (const p of parts) { cur = cur.dirs[p] = cur.dirs[p] || { dirs: {}, files: [], skip: false }; }
 860|     cur.files.push({ name, size });
 861|   }
 862|   return root;
 863| }
 864| function ppTree(node) {
 865|   const dirs = Object.keys(node.dirs).sort((a, b) => a.localeCompare(b, 'ru'));
 866|   const files = node.files.slice().sort((a, b) => a.name.localeCompare(b.name, 'ru'));
 867|   return (
 868|     <ul style={{ listStyle: 'none', margin: 0, padding: '0 0 0 14px' }}>
 869|       {dirs.map((name) => (
 870|         <li key={'d' + name}>
 871|           <details>
 872|             <summary style={{ cursor: 'pointer', padding: '1px 0' }}>
 873|               📁 {name}{node.dirs[name].skip ? ' (пропущена)' : ''}
 874|             </summary>
 875|             {ppTree(node.dirs[name])}
 876|           </details>
 877|         </li>
 878|       ))}
 879|       {files.map((f) => (
 880|         <li key={'f' + f.name} style={{ padding: '1px 0' }}>
 881|           📄 {f.name} <span className="muted">{f.size}</span>
 882|         </li>
 883|       ))}
 884|     </ul>
 885|   );
 886| }
 887| function ProjectPanel({ project, onPatch, providerLabel, model, routerModels }) {
 888|   const [path, setPath] = useState(project.path || '');
 889|   const [desc, setDesc] = useState(project.description || '');
 890|   const [data, setData] = useState(null);
 891|   const [astats, setAstats] = useState(null);
 892|   const [busy, setBusy] = useState(false);
 893| 
 894|   async function loadAll(root) {
 895|     setBusy(true);
 896|     const out = { tree: null, structureErr: '', backlog: null, backlogErr: '', version: '', state: [], agents: [], agentsErr: '', tools: [] };
 897|     try {
 898|       const list = await invoke('fs_call', { tool: 'fs_list', arguments: { path: root, depth: 3 } });
 899|       out.tree = ppBuildTree(list);
 900|     } catch (e) { out.structureErr = String(e); }
 901|     try {
 902|       const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/backlog.json', max_lines: 2000 } }));
 903|       out.backlog = JSON.parse(raw).tasks || [];
 904|     } catch (e) { out.backlogErr = String(e); }
 905|     const rels = ['/frontend/src-tauri/tauri.conf.json', '/frontend/package.json', '/package.json'];
 906|     for (const rel of rels) {
 907|       if (out.version) break;
 908|       try {
 909|         const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + rel, max_lines: 60 } }));
 910|         const m = raw.match(/"version"\s*:\s*"([^"]+)"/);
 911|         if (m) out.version = m[1] + ' (' + rel.replace(/^\//, '') + ')';
 912|       } catch (e) { /* файла нет, идём дальше */ }
 913|     }
 914|     try {
 915|       const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/HANDOFF.md', max_lines: 400 } }));
 916|       out.state = raw.split('\n').filter((l) => /^- (Последний запуск|Статус|Этап|Установщик|Лог):/.test(l)).slice(0, 6);
 917|       if (out.state.length === 0) out.state = ['Строки состояния в HANDOFF.md не найдены.'];
 918|     } catch (e) { out.state = ['HANDOFF.md недоступен: ' + String(e)]; }
 919|     try {
 920|       const list = await invoke('fs_call', { tool: 'fs_list', arguments: { path: root + '/agents', depth: 1 } });
 921|       out.agents = list.split('\n').filter((l) => l.trim().endsWith('.md')).map((l) => l.trim().split(/\s+/)[0]);
 922|     } catch (e) { out.agentsErr = String(e); }
 923|     if (!project.description) {
 924|       try {
 925|         const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/README.md', max_lines: 40 } }));
 926|         const body = raw.split('\n').filter((l) => l.trim() && !l.startsWith('#')).join(' ').trim();
 927|         if (body) setDesc(body.slice(0, 400));
 928|       } catch (e) { /* README нет, описание останется пустым */ }
 929|     }
 930|     try {
 931|       const ids = await invoke('mcp_status');
 932|       for (const id of ids) {
 933|         try {
 934|           const tools = await invoke('mcp_tools', { id });
 935|           out.tools.push(id + ': инструментов ' + tools.length);
 936|         } catch (e) { out.tools.push(id + ': недоступен'); }
 937|       }
 938|     } catch (e) { /* MCP не подключён */ }
 939|     out.tools.unshift('files: 9 инструментов', 'shell: команды из белого списка');
 940|     setData(out);
 941|     setBusy(false);
 942|   }
 943| 
 944|   useEffect(() => {
 945|     let alive = true;
 946|     invoke('agent_stats').then((v) => { if (alive) setAstats(v); }).catch(() => {});
 947|     return () => { alive = false; };
 948|   }, []);
 949| 
 950|   useEffect(() => {
 951|     let alive = true;
 952|     if (!project.path) {
 953|       invoke('fs_roots_get')
 954|         .then((roots) => {
 955|           if (!alive) return;
 956|           const hit = (roots || []).find((r) => {
 957|             const seg = String(r.path).replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '';
 958|             return seg.toLowerCase() === String(project.name || '').toLowerCase();
 959|           });
 960|           if (hit) onPatch(project.id, { path: String(hit.path).replace(/\\/g, '/') });
 961|         })
 962|         .catch(() => {});
 963|     }
 964|     return () => { alive = false; };
 965|   }, [project.id]);
 966| 
 967|   useEffect(() => {
 968|     setPath(project.path || '');
 969|     setDesc(project.description || '');
 970|     setData(null);
 971|     if (project.path) loadAll(project.path);
 972|   }, [project.id, project.path]);
 973| 
 974|   async function bindPath() {
 975|     const p = path.trim().replace(/[\\/]+$/, '').replace(/\\/g, '/');
 976|     if (!p) return;
 977|     try {
 978|       const roots = await invoke('fs_roots_get').catch(() => []);
 979|       const norm = (s) => String(s).toLowerCase().replace(/\//g, '\\').replace(/\\+$/, '');
 980|       const hit = roots.some((r) => norm(r.path) === norm(p) || norm(p).startsWith(norm(r.path) + '\\'));
 981|       if (!hit) await invoke('fs_root_add', { path: p, write: false });
 982|     } catch (e) { /* папка уже могла быть разрешена */ }
 983|     onPatch(project.id, { path: p });
 984|   }
 985| 
 986|   return (
 987|     <div className="section">
 988|       <h2>Проект: {project.name}</h2>
 989|       <div className="row">
 990|         <input value={path} placeholder="Путь к папке проекта, например D:/XR/StreamXR" onChange={(e) => setPath(e.target.value)} style={{ flex: 1 }} />
 991|         <button onClick={bindPath} disabled={busy || !path.trim()}>Привязать</button>
 992|         <button className="ghost" onClick={() => project.path && loadAll(project.path)} disabled={busy || !project.path}>Обновить</button>
 993|       </div>
 994|       {!project.path && <p className="hint">Папка подберётся сама, если её имя совпадает с названием проекта и она разрешена в файловом коннекторе. Иначе укажите путь вручную.</p>}
 995|       <h2 className="sub">Описание</h2>
 996|       <textarea value={desc} rows={3} onChange={(e) => setDesc(e.target.value)} style={{ width: '100%' }} placeholder="Что это за проект, цель, особенности" />
 997|       <div className="row"><button onClick={() => onPatch(project.id, { description: desc })}>Сохранить описание</button></div>
 998|       <h2 className="sub">Состояние и версия</h2>
 999|       {data ? <ul>{data.state.map((l, i) => <li key={i}>{l.replace(/^- /, '')}</li>)}</ul> : <p className="muted">Загрузка…</p>}
1000|       <p>Версия: <b>{data && data.version ? data.version : 'не найдена'}</b>. Модель сейчас: <b>{providerLabel} · {model}</b>. В списках доступно моделей: {GIGACHAT_MODELS.length + routerModels.length}.</p>
1001|       <h2 className="sub">Бэклог и задачи</h2>
1002|       {data && data.backlog ? (() => {
1003|         const tasks = data.backlog;
1004|         const done = tasks.filter((t) => t.status === 'done').length;
1005|         const rest = tasks.filter((t) => t.status !== 'done');
1006|         return (
1007|           <div>
1008|             <p>Готово {done} из {tasks.length}. В работе и остальных: {rest.length}.</p>
1009|             <ul>
1010|               {rest.slice(0, 30).map((t) => (
1011|                 <li key={t.id}>{t.pri} · {t.id} · {t.title} — {t.status === 'doing' ? 'в работе' : t.status === 'blocked' ? 'заблокирована' : 'готова'}</li>
1012|               ))}
1013|             </ul>
1014|             {rest.length > 30 && <p className="muted">… и ещё задач: {rest.length - 30}.</p>}
1015|           </div>
1016|         );
1017|       })() : <p className="muted">{data && data.backlogErr ? 'backlog.json: ' + data.backlogErr : 'Загрузка…'}</p>}
1018|       <h2 className="sub">Агенты</h2>
1019|       {data && data.agents.length > 0 ? <p>{data.agents.join(', ')}</p> : <p className="muted">{data && data.agentsErr ? data.agentsErr : 'Загрузка…'}</p>}
1020|       <p className="muted">
1021|         {astats
1022|           ? `Журнал агентов: шагов ${astats.steps}, ролей ${astats.roles}, последний ${astats.lastRole || '—'} ${astats.lastStatus || ''}.`
1023|           : 'Журнал агентов: загружаю…'}
1024|       </p>
1025|       <h2 className="sub">Инструменты</h2>
1026|       {data ? <ul>{data.tools.map((t, i) => <li key={i}>{t}</li>)}</ul> : <p className="muted">Загрузка…</p>}
1027|       <h2 className="sub">Структура</h2>
1028|       {data && data.tree ? ppTree(data.tree) : <p className="muted">{data && data.structureErr ? data.structureErr : 'Загрузка…'}</p>}
1029|     </div>
1030|   );
1031| }
1032| 
1033| // B42: баннер релиза (номер + предложение обновить) и баннер самодиагностики.
1034| function ReleaseBanner({ info, note, hidden, onInstall, onLater }) {
1035|   if (hidden || !info?.available) return null;
1036|   const tested = note && note.version === info.available && note.tested;
1037|   return (
1038|     <div className="msg system">
1039|       {tested
1040|         ? `Релиз ${info.available} успешно создан и проверен.`
1041|         : `Доступен релиз ${info.available}.`}
1042|       {' '}Обновить основной StreamXR сейчас? При обновлении агент чистоты уберёт лишнее из репозитория (в карантин, без удаления).
1043|       <div className="row">
1044|         <button onClick={onInstall}>Обновить</button>
1045|         <button className="ghost" onClick={onLater}>Позже — вкладка «Обновление»</button>
1046|       </div>
1047|     </div>
1048|   );
1049| }
1050| function DiagBanner({ items, onOpen, onHide }) {
1051|   const bad = (items || []).filter((x) => !x.ok);
1052|   if (!bad.length) return null;
1053|   return (
1054|     <div className="msg system">
1055|       Проверка после запуска: не всё настроено.
1056|       <ul>
1057|         {bad.map((x) => (
1058|           <li key={x.id}>
1059|             {x.id}: {x.detail}. {x.hint}{' '}
1060|             <button className="link" onClick={() => onOpen(x.id)}>Открыть настройку</button>
1061|           </li>
1062|         ))}
1063|       </ul>
1064|       <button className="link" onClick={onHide}>Скрыть до следующего запуска</button>
1065|     </div>
1066|   );
1067| }
1068| 
1069| export default function App() {
1070|   const [modeId, setModeId] = useState('dev');
1071|   const [projects, setProjects] = useState(() => load(PROJECTS_KEY, []));
1072|   const [chats, setChats] = useState(() => load(CHATS_KEY, {}));
1073|   const [projectId, setProjectId] = useState(null);
1074|   const [sectionId, setSectionId] = useState(null);
1075|   const [sel, setSel] = useState(() => load('streamxr.selection', { provider: 'gigachat', model: 'GigaChat-3-Ultra' }));
1076|   const [routerModels, setRouterModels] = useState(() => load('streamxr.routerModels', ROUTER_PRESETS));
1077|   const [keys, setKeys] = useState({ gigachat: false, router: false });
1078|   const [busy, setBusy] = useState(false);
1079|   const [searchOn, setSearchOn] = useState(() => load('streamxr.search', false));
1080|   const [panelOn, setPanelOn] = useState(true);
1081| 
1082|   useEffect(() => save('streamxr.search', searchOn), [searchOn]);
1083|   useEffect(() => save('streamxr.selection', sel), [sel]);
1084|   useEffect(() => save('streamxr.routerModels', routerModels), [routerModels]);
1085|   useEffect(() => save(PROJECTS_KEY, projects), [projects]);
1086|   useEffect(() => save(CHATS_KEY, chats), [chats]);
1087| 
1088|   useEffect(() => {
1089|     if (!IN_TAURI) return;
1090|     invoke('connection_status')
1091|       .then((st) => setKeys((k) => ({ ...k, gigachat: st.configured })))
1092|       .catch(() => {});
1093|     invoke('router_status')
1094|       .then((ok) => setKeys((k) => ({ ...k, router: ok })))
1095|       .catch(() => {});
1096|   }, []);
1097| 
1098|   const [updateInfo, setUpdateInfo] = useState(null);
1099|   const [releaseNote, setReleaseNote] = useState(null);
1100|   const [diag, setDiag] = useState([]);
1101|   const [bannerOff, setBannerOff] = useState('');
1102|   const [diagOff, setDiagOff] = useState(false);
1103|   useEffect(() => {
1104|     if (!IN_TAURI) return;
1105|     const refresh = () => {
1106|       invoke('check_update').then(setUpdateInfo).catch(() => {});
1107|       invoke('release_note')
1108|         .then((t) => { try { setReleaseNote(JSON.parse(t)); } catch { /* заметки нет */ } })
1109|         .catch(() => {});
1110|       invoke('diagnose').then(setDiag).catch(() => {});
1111|     };
1112|     refresh();
1113|     const id = setInterval(refresh, 60000);
1114|     return () => clearInterval(id);
1115|   }, []);
1116| 
1117|   const [hygieneNote, setHygieneNote] = useState('');
1118|   async function acceptRelease() {
1119|     if (!updateInfo?.installer) return;
1120|     setHygieneNote('Агент чистоты репозитория работает…');
1121|     setHygieneNote(await runHygiene());
1122|     invoke('run_installer', { path: updateInfo.installer }).catch((e) => window.alert(String(e)));
1123|   }
1124|   const provider = sel.provider;
1125|   const providerLabel = PROVIDERS.find((p) => p.id === provider)?.label || provider;
1126|   const modelList = provider === 'router'
1127|     ? routerModels.map((id) => ({ id, label: id }))
1128|     : GIGACHAT_MODELS;
1129|   const model = modelList.some((m) => m.id === sel.model) ? sel.model : (modelList[0]?.id || '');
1130|   const configured = !!keys[provider];
1131| 
1132|   function pickProvider(id) {
1133|     const list = id === 'router' ? routerModels : GIGACHAT_MODELS.map((m) => m.id);
1134|     setSel({ provider: id, model: list[0] || '' });
1135|   }
1136| 
1137|   const mode = MODES.find((m) => m.id === modeId);
1138|   const project = projects.find((p) => p.id === projectId) || null;
1139|   const section = PERSONAL.find((s) => s.id === sectionId) || null;
1140|   const chatKey = `${projectId || 'none'}:${modeId}`;
1141|   const agent = useAgent({
1142|     provider, model, providerLabel, projectName: project ? project.name : '', modeLabel: mode.label,
1143|   });
1144|   const messages = chats[chatKey] || [];
1145| 
1146|   function addProject() {
1147|     const name = window.prompt('Название проекта');
1148|     if (!name || !name.trim()) return;
1149|     const p = { id: String(Date.now()), name: name.trim() };
1150|     setProjects((list) => [...list, p]);
1151|     setProjectId(p.id);
1152|     setSectionId(null);
1153|   }
1154| 
1155|   function patchProject(id, patch) {
1156|     setProjects((list) => list.map((p) => (p.id === id ? { ...p, ...patch } : p)));
1157|   }
1158| 
1159|   // B45: маска секретов в истории чата (пузырь + localStorage). Роль user — включая email.
1160| function maskHistoryText(role, s) {
1161|   if (typeof s !== 'string') return s;
1162|   const strong = [
1163|     /sk-[A-Za-z0-9]{20,}/g,
1164|     /ghp_[A-Za-z0-9]{36}/g,
1165|     /glpat-[A-Za-z0-9_-]{20,}/g,
1166|     /eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g,
1167|     /\b220[0-4]\d{13}\b/g,
1168|     /(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+/gi,
1169|   ];
1170|   let out = s;
1171|   for (const re of strong) out = out.replace(re, '***');
1172|   out = out.replace(/\b([A-Z]:\\Users\\)[^\\/\s]+/g, '$1<user>');
1173|   if (role === 'user') out = out.replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, '***');
1174|   return out;
1175| }
1176| 
1177| function append(key, msg) {
1178|   if (msg && typeof msg.content === 'string') {
1179|     msg = { ...msg, content: maskHistoryText(msg.role, msg.content) };
1180|   }
1181|     setChats((all) => ({ ...all, [key]: [...(all[key] || []), msg] }));
1182|   }
1183| 
1184|   function rateMessage(index, turnId, outcome) {
1185|     agent.rate(turnId, outcome);
1186|     setChats((all) => {
1187|       const list = [...(all[chatKey] || [])];
1188|       if (list[index]) list[index] = { ...list[index], rated: outcome };
1189|       return { ...all, [chatKey]: list };
1190|     });
1191|   }
1192| 
1193|   async function send(content) {
1194|     const key = chatKey;
1195|     const history = [...(chats[key] || []), { role: 'user', content }];
1196|     append(key, { role: 'user', content });
1197| 
1198|     if (!IN_TAURI) {
1199|       append(key, { role: 'system', content: 'Связь с ИИ работает только в установленном приложении.' });
1200|       return;
1201|     }
1202| 
1203|     if (!model) {
1204|       append(key, { role: 'system', content: 'Не выбрана модель. Добавьте её в разделе «Подключение».' });
1205|       return;
1206|     }
1207|     if (!configured) {
1208|       append(key, { role: 'system', content: `Для «${providerLabel}» не задан ключ. Откройте раздел «Подключение».` });
1209|       return;
1210|     }
1211| 
1212|     setBusy(true);
1213|     try {
1214|       const payload = history
1215|         .filter((m) => m.role === 'user' || m.role === 'assistant')
1216|         .map((m) => ({ role: m.role, content: m.content }));
1217| 
1218|       if (searchOn) {
1219|         try {
1220|           const hits = await invoke('web_search', { query: content.slice(0, 200) });
1221|           const lines = hits.map((h, i) => `[${i + 1}] ${h.title}\n${h.url}\n${h.snippet}`);
1222|           payload.unshift({
1223|             role: 'system',
1224|             content:
1225|               'Ниже результаты поиска в интернете по запросу пользователя. Опирайся на них, ' +
1226|               'если они относятся к вопросу, и указывай номера источников [1], [2]. ' +
1227|               'Если в результатах нет ответа, скажи об этом.\n\n' + lines.join('\n\n'),
1228|           });
1229|           append(key, {
1230|             role: 'sources',
1231|             content: 'Источники:\n' + hits.map((h, i) => `[${i + 1}] ${h.title} — ${h.url}`).join('\n'),
1232|           });
1233|         } catch (e) {
1234|           append(key, { role: 'sources', content: `Поиск не удался: ${String(e)}` });
1235|         }
1236|       }
1237| 
1238|       await agent.run({ payload, text: content, append: (m) => append(key, m) });
1239|     } catch (e) {
1240|       append(key, { role: 'system', content: String(e) });
1241|     } finally {
1242|       setBusy(false);
1243|     }
1244|   }
1245| 
1246|   return (
1247|     <div className="app">
1248|       <aside className="sidebar">
1249|         <Logo />
1250| 
1251|         <div className="cat">
1252|           <div className="cat-head">
1253|             <span>Проекты</span>
1254|             <button className="icon" onClick={addProject} title="Новый проект">+</button>
1255|           </div>
1256|           {projects.length === 0 && <div className="muted">Пока нет проектов</div>}
1257|           {projects.map((p) => (
1258|             <button
1259|               key={p.id}
1260|               className={`item ${p.id === projectId && !sectionId ? 'active' : ''}`}
1261|               onClick={() => { setProjectId(p.id); setSectionId(null); setPanelOn(true); }}
1262|             >
1263|               {p.name}
1264|             </button>
1265|           ))}
1266|         </div>
1267| 
1268|         <div className="cat">
1269|           <div className="cat-head"><span>Персонализация</span></div>
1270|           {PERSONAL.map((s) => (
1271|             <button
1272|               key={s.id}
1273|               className={`item ${s.id === sectionId ? 'active' : ''}`}
1274|               onClick={() => setSectionId(s.id)}
1275|             >
1276|               <span>{s.label}</span>
1277|               {s.badge && <small>{s.badge}</small>}
1278|             </button>
1279|           ))}
1280|         </div>
1281| 
1282|         <div className="cat">
1283|           <div className="cat-head"><span>Подключение</span></div>
1284|           {PROVIDERS.map((p) => (
1285|             <button
1286|               key={p.id}
1287|               className={`item ${sectionId === `conn-${p.id}` ? 'active' : ''}`}
1288|               onClick={() => setSectionId(`conn-${p.id}`)}
1289|             >
1290|               <span>{p.label}</span>
1291|               <small>{keys[p.id] ? 'ключ задан' : 'нет ключа'}</small>
1292|             </button>
1293|           ))}
1294|         </div>
1295|       </aside>
1296| 
1297|       <main className="main">
1298|         <header className="topbar">
1299|           <nav className="modes">
1300|             {MODES.map((m) => (
1301|               <button
1302|                 key={m.id}
1303|                 className={m.id === modeId ? 'active' : ''}
1304|                 onClick={() => { setModeId(m.id); setSectionId(null); }}
1305|               >
1306|                 {m.label}
1307|               </button>
1308|             ))}
1309|           </nav>
1310|           <ModelBar
1311|             provider={provider}
1312|             model={model}
1313|             models={modelList}
1314|             configured={configured}
1315|             onProvider={pickProvider}
1316|             onModel={(id) => setSel({ provider, model: id })}
1317|           />
1318|           <AgentBadge />
1319|           <StreamBadge />
1320|       {project && !section && (
1321|         <button className="ghost" onClick={() => setPanelOn((v) => !v)} title="Панель проекта рядом с чатом">
1322|           {panelOn ? 'Скрыть проект' : 'Проект'}
1323|         </button>
1324|       )}
1325|         </header>
1326| 
1327|         <ReleaseBanner
1328|           info={updateInfo}
1329|           note={releaseNote}
1330|           hidden={bannerOff === (updateInfo?.available || '')}
1331|           onInstall={acceptRelease}
1332|           onLater={() => setBannerOff(updateInfo?.available || '')}
1333|         />
1334|         {hygieneNote && <div className="msg system">{hygieneNote}</div>}
1335|         {!diagOff && (
1336|           <DiagBanner
1337|             items={diag}
1338|             onHide={() => setDiagOff(true)}
1339|             onOpen={(id) => setSectionId(id === 'gigachat' ? 'conn-gigachat' : id === 'router' ? 'conn-router' : 'connectors')}
1340|           />
1341|         )}
1342| 
1343|         <section className="content" style={{ minHeight: 0, display: "flex", flexDirection: "column" }}>
1344|           {sectionId === 'conn-gigachat' ? (
1345|             <GigaChatPanel onChanged={(ok) => setKeys((k) => ({ ...k, gigachat: ok }))} />
1346|           ) : sectionId === 'conn-router' ? (
1347|             <RouterPanel
1348|               models={routerModels}
1349|               onModels={setRouterModels}
1350|               onChanged={(ok) => setKeys((k) => ({ ...k, router: ok }))}
1351|             />
1352|           ) : section ? (
1353|         <Section item={section} agent={agent} />
1354|       ) : (
1355|         <div style={{ display: 'flex', flex: '1 1 0', minHeight: 0, width: '100%' }}>
1356|           <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
1357|             {busy && <div className="agent-progress"><span className="pulse-dot" /> Агент работает…</div>}
1358|             <Workspace onClear={() => setChats((all) => ({ ...all, [chatKey]: [] }))}
1359|               mode={mode}
1360|               project={project}
1361|               messages={messages}
1362|               busy={busy}
1363|               onSend={send}
1364|               searchOn={searchOn}
1365|               onSearchOn={setSearchOn}
1366|               agent={agent}
1367|               onRate={rateMessage}
1368|             />
1369|           </div>
1370|           {project && panelOn && (
1371|             <aside style={{ flex: '0 0 430px', width: 430, overflowY: 'auto', borderLeft: '1px solid #333', padding: '4px 14px 28px' }}>
1372|               <ProjectPanel project={project} onPatch={patchProject} providerLabel={providerLabel} model={model} routerModels={routerModels} />
1373|             </aside>
1374|           )}
1375|         </div>
1376|           )}
1377|         </section>
1378|       </main>
1379|     </div>
1380|   );
1381| }
```

### frontend/src-tauri/src/lib.rs (972 строк, показано 972)

```
   1| use serde::{Deserialize, Serialize};
   2| use regex::Regex;
   3| use serde_json::{json, Value};
   4| use std::error::Error;
   5| use std::sync::Mutex;
   6| use std::time::{Duration, SystemTime, UNIX_EPOCH};
   7| use tauri::{Manager, State};
   8| 
   9| mod files;
  10| mod local;
  11| mod mcp;
  12| 
  13| const OAUTH_URL: &str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth";
  14| const API_URL: &str = "https://api.giga.chat/v1/chat/completions";
  15| const DEFAULT_MODEL: &str = "GigaChat-3-Ultra";
  16| const KEYRING_SERVICE: &str = "StreamXR";
  17| const KEYRING_USER: &str = "gigachat";
  18| const ROUTER_BASE: &str = "https://routerapi.ru/api/v1";
  19| const KEYRING_USER_ROUTER: &str = "routerapi";
  20| const SCOPES: [&str; 3] = ["GIGACHAT_API_PERS", "GIGACHAT_API_B2B", "GIGACHAT_API_CORP"];
  21| 
  22| #[derive(Serialize, Deserialize, Clone)]
  23| struct Credentials {
  24|     key: String,
  25|     scope: String,
  26|     insecure: bool,
  27| }
  28| 
  29| #[derive(Serialize, Deserialize, Clone)]
  30| struct ChatMessage {
  31|     role: String,
  32|     content: String,
  33| }
  34| 
  35| #[derive(Serialize)]
  36| #[serde(rename_all = "camelCase")]
  37| struct ChatReply {
  38|     text: String,
  39|     model: String,
  40|     prompt_tokens: u64,
  41|     completion_tokens: u64,
  42|     total_tokens: u64,
  43| }
  44| 
  45| #[derive(Serialize)]
  46| #[serde(rename_all = "camelCase")]
  47| struct ConnectionStatus {
  48|     configured: bool,
  49|     scope: String,
  50|     insecure: bool,
  51| }
  52| 
  53| /// Кэш токена доступа: (токен, время истечения в мс).
  54| #[derive(Default)]
  55| struct TokenCache(Mutex<Option<(String, u64)>>);
  56| 
  57| fn now_ms() -> u64 {
  58|     SystemTime::now()
  59|         .duration_since(UNIX_EPOCH)
  60|         .map(|d| d.as_millis() as u64)
  61|         .unwrap_or(0)
  62| }
  63| 
  64| // Тестовый профиль: запуск с переменными STREAMXR_PROFILE и STREAMXR_DATA_DIR использует
  65| // отдельные ключи и папку данных, чтобы тесты не сбивали настройки установленного приложения.
  66| fn profile_suffix() -> String {
  67|     std::env::var("STREAMXR_PROFILE").unwrap_or_default()
  68| }
  69| 
  70| fn keyring_service() -> String {
  71|     format!("{}{}", KEYRING_SERVICE, profile_suffix())
  72| }
  73| 
  74| fn data_dir_override() -> Option<std::path::PathBuf> {
  75|     std::env::var("STREAMXR_DATA_DIR")
  76|         .ok()
  77|         .filter(|s| !s.trim().is_empty())
  78|         .map(std::path::PathBuf::from)
  79| }
  80| 
  81| fn entry() -> Result<keyring::Entry, String> {
  82|     keyring::Entry::new(&keyring_service(), KEYRING_USER).map_err(|e| e.to_string())
  83| }
  84| 
  85| fn load_credentials() -> Result<Credentials, String> {
  86|     match entry()?.get_password() {
  87|         Ok(s) => serde_json::from_str(&s)
  88|             .map_err(|e| format!("Сохранённые данные подключения повреждены: {e}")),
  89|         Err(keyring::Error::NoEntry) => Err(
  90|             "Ключ GigaChat не задан. Откройте «Подключение» и введите ключ авторизации.".into(),
  91|         ),
  92|         Err(e) => Err(format!("Не удалось прочитать ключ: {e}")),
  93|     }
  94| }
  95| 
  96| fn describe(e: &reqwest::Error, insecure: bool) -> String {
  97|     if e.is_timeout() && !e.is_connect() {
  98|         return "GigaChat не ответил за 4 минуты. Запрос слишком большой или модель перегружена: \
  99|                 попробуйте более лёгкую модель (2 Pro, 2 Lite) или повторите позже."
 100|             .to_string();
 101|     }
 102|     let mut text = e.to_string();
 103|     let mut src = e.source();
 104|     while let Some(s) = src {
 105|         text.push_str(&format!(": {s}"));
 106|         src = s.source();
 107|     }
 108|     if !insecure && e.is_connect() {
 109|         text.push_str(
 110|             ". Если это ошибка сертификата, включите «Не проверять сертификаты» в разделе «Подключение» \
 111|              или установите российский корневой сертификат в Windows.",
 112|         );
 113|     }
 114|     format!("Не удалось связаться с GigaChat: {text}")
 115| }
 116| 
 117| fn describe_net(e: &reqwest::Error, who: &str) -> String {
 118|     let mut text = e.to_string();
 119|     let mut src = e.source();
 120|     while let Some(s) = src {
 121|         text.push_str(&format!(": {s}"));
 122|         src = s.source();
 123|     }
 124|     format!("Не удалось связаться с {who}: {text}")
 125| }
 126| 
 127| fn parse_reply(v: &Value, fallback_model: &str) -> ChatReply {
 128|     let usage = &v["usage"];
 129|     ChatReply {
 130|         text: v["choices"][0]["message"]["content"]
 131|             .as_str()
 132|             .unwrap_or("")
 133|             .to_string(),
 134|         model: v["model"].as_str().unwrap_or(fallback_model).to_string(),
 135|         prompt_tokens: usage["prompt_tokens"].as_u64().unwrap_or(0),
 136|         completion_tokens: usage["completion_tokens"].as_u64().unwrap_or(0),
 137|         total_tokens: usage["total_tokens"].as_u64().unwrap_or(0),
 138|     }
 139| }
 140| 
 141| fn build_client(creds: &Credentials) -> Result<reqwest::Client, String> {
 142|     reqwest::Client::builder()
 143|         .danger_accept_invalid_certs(creds.insecure)
 144|         .connect_timeout(Duration::from_secs(20))
 145|         .timeout(Duration::from_secs(240))
 146|         .build()
 147|         .map_err(|e| e.to_string())
 148| }
 149| 
 150| async fn get_token(
 151|     client: &reqwest::Client,
 152|     creds: &Credentials,
 153|     cache: &TokenCache,
 154| ) -> Result<String, String> {
 155|     let cached = { cache.0.lock().unwrap().clone() };
 156|     if let Some((token, expires)) = cached {
 157|         if expires > now_ms() + 60_000 {
 158|             return Ok(token);
 159|         }
 160|     }
 161| 
 162|     let resp = client
 163|         .post(OAUTH_URL)
 164|         .header("RqUID", uuid::Uuid::new_v4().to_string())
 165|         .header("Authorization", format!("Basic {}", creds.key))
 166|         .header("Accept", "application/json")
 167|         .form(&[("scope", creds.scope.as_str())])
 168|         .send()
 169|         .await
 170|         .map_err(|e| describe(&e, creds.insecure))?;
 171| 
 172|     let status = resp.status();
 173|     let body = resp.text().await.map_err(|e| e.to_string())?;
 174|     if !status.is_success() {
 175|         return Err(format!(
 176|             "GigaChat не выдал токен ({status}). Проверьте ключ и тип доступа. Ответ: {body}"
 177|         ));
 178|     }
 179| 
 180|     let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
 181|     let token = v["access_token"]
 182|         .as_str()
 183|         .ok_or("В ответе нет access_token")?
 184|         .to_string();
 185|     let expires = v["expires_at"]
 186|         .as_u64()
 187|         .unwrap_or_else(|| now_ms() + 25 * 60 * 1000);
 188| 
 189|     *cache.0.lock().unwrap() = Some((token.clone(), expires));
 190|     Ok(token)
 191| }
 192| 
 193| #[tauri::command]
 194| fn save_credentials(
 195|     key: String,
 196|     scope: String,
 197|     insecure: bool,
 198|     cache: State<'_, TokenCache>,
 199| ) -> Result<(), String> {
 200|     let key = key.trim().trim_start_matches("Basic ").trim().to_string();
 201|     if key.is_empty() {
 202|         return Err("Ключ пустой.".into());
 203|     }
 204|     if !SCOPES.contains(&scope.as_str()) {
 205|         return Err("Неизвестный тип доступа.".into());
 206|     }
 207|     let creds = Credentials { key, scope, insecure };
 208|     let json = serde_json::to_string(&creds).map_err(|e| e.to_string())?;
 209|     entry()?.set_password(&json).map_err(|e| e.to_string())?;
 210|     *cache.0.lock().unwrap() = None;
 211|     Ok(())
 212| }
 213| 
 214| #[tauri::command]
 215| fn connection_status() -> ConnectionStatus {
 216|     match load_credentials() {
 217|         Ok(c) => ConnectionStatus {
 218|             configured: true,
 219|             scope: c.scope,
 220|             insecure: c.insecure,
 221|         },
 222|         Err(_) => ConnectionStatus {
 223|             configured: false,
 224|             scope: "GIGACHAT_API_PERS".into(),
 225|             insecure: false,
 226|         },
 227|     }
 228| }
 229| 
 230| #[tauri::command]
 231| fn clear_credentials(cache: State<'_, TokenCache>) -> Result<(), String> {
 232|     match entry()?.delete_credential() {
 233|         Ok(()) | Err(keyring::Error::NoEntry) => {}
 234|         Err(e) => return Err(e.to_string()),
 235|     }
 236|     *cache.0.lock().unwrap() = None;
 237|     Ok(())
 238| }
 239| 
 240| // GigaChat принимает system-сообщение только первым: все system сливаем в одно в начале.
 241| fn gigachat_messages(messages: &[ChatMessage]) -> Vec<ChatMessage> {
 242|     let mut system: Vec<String> = Vec::new();
 243|     let mut rest: Vec<ChatMessage> = Vec::new();
 244|     for m in messages {
 245|         if m.role == "system" {
 246|             system.push(m.content.clone());
 247|         } else {
 248|             rest.push(m.clone());
 249|         }
 250|     }
 251|     if system.is_empty() {
 252|         return rest;
 253|     }
 254|     let mut out = vec![ChatMessage {
 255|         role: "system".to_string(),
 256|         content: system.join("\n\n"),
 257|     }];
 258|     out.extend(rest);
 259|     out
 260| }
 261| 
 262| #[tauri::command]
 263| async fn gigachat_chat(
 264|     messages: Vec<ChatMessage>,
 265|     model: Option<String>,
 266|     cache: State<'_, TokenCache>,
 267| ) -> Result<ChatReply, String> {
 268|     let creds = load_credentials()?;
 269|     let client = build_client(&creds)?;
 270|     let model = model.unwrap_or_else(|| DEFAULT_MODEL.to_string());
 271| 
 272|     for attempt in 0..2 {
 273|         let token = get_token(&client, &creds, &cache).await?;
 274|         let resp = client
 275|             .post(API_URL)
 276|             .bearer_auth(&token)
 277|             .header("Accept", "application/json")
 278|             .json(&json!({ "model": model, "messages": gigachat_messages(&messages) }))
 279|             .send()
 280|             .await
 281|             .map_err(|e| describe(&e, creds.insecure))?;
 282| 
 283|         let status = resp.status();
 284|         if status == reqwest::StatusCode::UNAUTHORIZED && attempt == 0 {
 285|             *cache.0.lock().unwrap() = None;
 286|             continue;
 287|         }
 288| 
 289|         let body = resp.text().await.map_err(|e| e.to_string())?;
 290|         if !status.is_success() {
 291|             let hint = match status.as_u16() {
 292|                 402 => " Закончились токены или не оплачен пакет.",
 293|                 403 | 404 => " Модель может быть недоступна для вашего типа доступа.",
 294|                 429 => " Слишком много запросов, повторите позже.",
 295|                 _ => "",
 296|             };
 297|             return Err(format!("GigaChat вернул ошибку ({status}).{hint} {body}"));
 298|         }
 299| 
 300|         let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
 301|         return Ok(parse_reply(&v, &model));
 302|     }
 303| 
 304|     Err("Не удалось выполнить запрос к GigaChat.".into())
 305| }
 306| 
 307| // ---------- RouterAPI (OpenAI-совместимый: https://routerapi.ru/api/v1) ----------
 308| 
 309| fn router_entry() -> Result<keyring::Entry, String> {
 310|     keyring::Entry::new(&keyring_service(), KEYRING_USER_ROUTER).map_err(|e| e.to_string())
 311| }
 312| 
 313| fn router_key() -> Result<String, String> {
 314|     match router_entry()?.get_password() {
 315|         Ok(k) if !k.trim().is_empty() => Ok(k),
 316|         Ok(_) | Err(keyring::Error::NoEntry) => Err(
 317|             "Ключ RouterAPI не задан. Откройте «Подключение» → «RouterAPI» и введите ключ.".into(),
 318|         ),
 319|         Err(e) => Err(format!("Не удалось прочитать ключ: {e}")),
 320|     }
 321| }
 322| 
 323| fn router_client() -> Result<reqwest::Client, String> {
 324|     reqwest::Client::builder()
 325|         .timeout(Duration::from_secs(180))
 326|         .build()
 327|         .map_err(|e| e.to_string())
 328| }
 329| 
 330| fn router_error(status: reqwest::StatusCode, body: &str) -> String {
 331|     let reason = match status.as_u16() {
 332|         401 => "Неверный или отозванный ключ RouterAPI.",
 333|         402 => "На балансе RouterAPI недостаточно средств.",
 334|         403 => "Эта модель недоступна. Выберите другую из каталога.",
 335|         404 => "Модель или адрес не найдены. Проверьте идентификатор модели.",
 336|         429 => "Слишком много запросов. Подождите и повторите.",
 337|         500..=599 => "Временная ошибка на стороне RouterAPI. Повторите позже.",
 338|         _ => "Ошибка запроса.",
 339|     };
 340|     let short: String = body.chars().take(500).collect();
 341|     format!("{reason} (HTTP {status}) {short}")
 342| }
 343| 
 344| #[tauri::command]
 345| fn save_router_key(key: String) -> Result<(), String> {
 346|     let key = key.trim().trim_start_matches("Bearer ").trim().to_string();
 347|     if key.is_empty() {
 348|         return Err("Ключ пустой.".into());
 349|     }
 350|     router_entry()?.set_password(&key).map_err(|e| e.to_string())
 351| }
 352| 
 353| #[tauri::command]
 354| fn router_status() -> bool {
 355|     router_key().is_ok()
 356| }
 357| 
 358| #[tauri::command]
 359| fn clear_router_key() -> Result<(), String> {
 360|     match router_entry()?.delete_credential() {
 361|         Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
 362|         Err(e) => Err(e.to_string()),
 363|     }
 364| }
 365| 
 366| #[tauri::command]
 367| async fn router_chat(messages: Vec<ChatMessage>, model: String) -> Result<ChatReply, String> {
 368|     let model = model.trim().to_string();
 369|     if model.is_empty() {
 370|         return Err("Не выбрана модель RouterAPI.".into());
 371|     }
 372|     let key = router_key()?;
 373|     let client = router_client()?;
 374|     let resp = client
 375|         .post(format!("{ROUTER_BASE}/chat/completions"))
 376|         .bearer_auth(key.trim())
 377|         .header("Accept", "application/json")
 378|         .json(&json!({ "model": model, "messages": messages }))
 379|         .send()
 380|         .await
 381|         .map_err(|e| describe_net(&e, "RouterAPI"))?;
 382| 
 383|     let status = resp.status();
 384|     let body = resp.text().await.map_err(|e| e.to_string())?;
 385|     if !status.is_success() {
 386|         return Err(router_error(status, &body));
 387|     }
 388|     let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
 389|     Ok(parse_reply(&v, &model))
 390| }
 391| 
 392| #[tauri::command]
 393| async fn router_models() -> Result<Vec<String>, String> {
 394|     let key = router_key()?;
 395|     let client = router_client()?;
 396|     let resp = client
 397|         .get(format!("{ROUTER_BASE}/models"))
 398|         .bearer_auth(key.trim())
 399|         .header("Accept", "application/json")
 400|         .send()
 401|         .await
 402|         .map_err(|e| describe_net(&e, "RouterAPI"))?;
 403| 
 404|     let status = resp.status();
 405|     let body = resp.text().await.map_err(|e| e.to_string())?;
 406|     if !status.is_success() {
 407|         return Err(router_error(status, &body));
 408|     }
 409|     let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
 410|     let arr = v["data"]
 411|         .as_array()
 412|         .or_else(|| v.as_array())
 413|         .ok_or("В ответе нет списка моделей.")?;
 414|     let mut ids: Vec<String> = arr
 415|         .iter()
 416|         .filter_map(|m| m["id"].as_str().map(|s| s.to_string()))
 417|         .collect();
 418|     ids.sort();
 419|     ids.dedup();
 420|     if ids.is_empty() {
 421|         return Err("Список моделей пуст.".into());
 422|     }
 423|     Ok(ids)
 424| }
 425| 
 426| #[derive(Serialize)]
 427| struct SearchHit {
 428|     title: String,
 429|     url: String,
 430|     snippet: String,
 431| }
 432| 
 433| fn clean_html(s: &str) -> String {
 434|     let tags = Regex::new(r"(?s)<[^>]*>").unwrap();
 435|     let text = tags.replace_all(s, "");
 436|     text.replace("&amp;", "&")
 437|         .replace("&quot;", "\"")
 438|         .replace("&#x27;", "'")
 439|         .replace("&#39;", "'")
 440|         .replace("&lt;", "<")
 441|         .replace("&gt;", ">")
 442|         .replace("&nbsp;", " ")
 443|         .split_whitespace()
 444|         .collect::<Vec<_>>()
 445|         .join(" ")
 446| }
 447| 
 448| fn real_url(href: &str) -> Option<String> {
 449|     if href.contains("duckduckgo.com/y.js") {
 450|         return None; // реклама
 451|     }
 452|     if let Some(caps) = Regex::new(r"uddg=([^&]+)").unwrap().captures(href) {
 453|         return urlencoding::decode(&caps[1]).ok().map(|c| c.into_owned());
 454|     }
 455|     if href.starts_with("http") {
 456|         return Some(href.to_string());
 457|     }
 458|     None
 459| }
 460| 
 461| #[tauri::command]
 462| async fn web_search(query: String) -> Result<Vec<SearchHit>, String> {
 463|     let q = query.trim();
 464|     if q.is_empty() {
 465|         return Err("Пустой поисковый запрос.".into());
 466|     }
 467|     let client = reqwest::Client::builder()
 468|         .timeout(Duration::from_secs(20))
 469|         .user_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")
 470|         .build()
 471|         .map_err(|e| e.to_string())?;
 472| 
 473|     let html = client
 474|         .post("https://html.duckduckgo.com/html/")
 475|         .form(&[("q", q)])
 476|         .send()
 477|         .await
 478|         .map_err(|e| format!("Поиск недоступен: {e}"))?
 479|         .text()
 480|         .await
 481|         .map_err(|e| e.to_string())?;
 482| 
 483|     let link_re = Regex::new(r#"(?s)<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>"#).unwrap();
 484|     let snip_re = Regex::new(r#"(?s)<a[^>]*class="result__snippet"[^>]*>(.*?)</a>"#).unwrap();
 485| 
 486|     let links: Vec<_> = link_re.captures_iter(&html).collect();
 487|     let mut hits = Vec::new();
 488|     for (i, caps) in links.iter().enumerate() {
 489|         let whole = caps.get(0).unwrap();
 490|         let end = whole.end();
 491|         let next = links
 492|             .get(i + 1)
 493|             .map(|c| c.get(0).unwrap().start())
 494|             .unwrap_or(html.len());
 495|         let snippet = snip_re
 496|             .captures(&html[end..next])
 497|             .map(|c| clean_html(&c[1]))
 498|             .unwrap_or_default();
 499|         if let Some(url) = real_url(&caps[1]) {
 500|             hits.push(SearchHit {
 501|                 title: clean_html(&caps[2]),
 502|                 url,
 503|                 snippet,
 504|             });
 505|         }
 506|         if hits.len() >= 6 {
 507|             break;
 508|         }
 509|     }
 510| 
 511|     if hits.is_empty() {
 512|         return Err("Поиск не вернул результатов (возможно, поисковик временно ограничил запросы).".into());
 513|     }
 514|     Ok(hits)
 515| }
 516| 
 517| 
 518| // ---------- журнал процесса СТРИМ ----------
 519| // Одна строка JSON на событие. Пишет только это приложение (один писатель).
 520| // Сюда попадает только отфильтрованный текст запроса, ключи и полные промпты не пишутся.
 521| 
 522| fn journal_path(app: &tauri::AppHandle) -> Result<std::path::PathBuf, String> {
 523|     if let Some(d) = data_dir_override() {
 524|         std::fs::create_dir_all(&d).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;
 525|         return Ok(d.join("journal.jsonl"));
 526|     }
 527|     let dir = app
 528|         .path()
 529|         .app_data_dir()
 530|         .map_err(|e| format!("Не найдена папка данных приложения: {e}"))?;
 531|     std::fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;
 532|     Ok(dir.join("journal.jsonl"))
 533| }
 534| 
 535| #[tauri::command]
 536| fn journal_append(app: tauri::AppHandle, event: Value) -> Result<(), String> {
 537|     use std::io::Write;
 538|     let path = journal_path(&app)?;
 539|     let line = serde_json::to_string(&event).map_err(|e| e.to_string())?;
 540|     let mut file = std::fs::OpenOptions::new()
 541|         .create(true)
 542|         .append(true)
 543|         .open(&path)
 544|         .map_err(|e| format!("Не удалось открыть журнал: {e}"))?;
 545|     writeln!(file, "{line}").map_err(|e| format!("Не удалось записать в журнал: {e}"))
 546| }
 547| 
 548| #[tauri::command]
 549| fn journal_read(app: tauri::AppHandle, limit: Option<usize>) -> Result<Vec<Value>, String> {
 550|     let path = journal_path(&app)?;
 551|     let text = match std::fs::read_to_string(&path) {
 552|         Ok(t) => t,
 553|         Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
 554|         Err(e) => return Err(format!("Не удалось прочитать журнал: {e}")),
 555|     };
 556|     let mut items: Vec<Value> = text
 557|         .lines()
 558|         .filter_map(|l| serde_json::from_str::<Value>(l).ok())
 559|         .collect();
 560|     let max = limit.unwrap_or(2000);
 561|     if items.len() > max {
 562|         items = items.split_off(items.len() - max);
 563|     }
 564|     Ok(items)
 565| }
 566| 
 567| #[tauri::command]
 568| fn journal_info(app: tauri::AppHandle) -> Result<String, String> {
 569|     Ok(journal_path(&app)?.to_string_lossy().to_string())
 570| }
 571| 
 572| // --- Обновление приложения ---
 573| 
 574| const RELEASE_DIR: &str = r"D:\XR\StreamXR\release";
 575| 
 576| // Группа 3: уровень Модели СТРИМ по оценкам в журнале опыта.
 577| #[derive(Serialize)]
 578| struct StreamLevel {
 579|     level: u8,
 580|     ok: usize,
 581|     fail: usize,
 582|     total: usize,
 583|     next_at: usize,
 584| }
 585| 
 586| #[tauri::command]
 587| fn journal_level(app: tauri::AppHandle) -> Result<StreamLevel, String> {
 588|     let path = journal_path(&app)?;
 589|     let text = std::fs::read_to_string(&path).unwrap_or_default();
 590|     let (mut ok, mut fail, mut total) = (0usize, 0usize, 0usize);
 591|     for line in text.lines() {
 592|         if line.trim().is_empty() {
 593|             continue;
 594|         }
 595|         let v: Value = match serde_json::from_str(line) {
 596|             Ok(x) => x,
 597|             Err(_) => continue,
 598|         };
 599|         if v.get("type").and_then(|t| t.as_str()) == Some("outcome") {
 600|             total += 1;
 601|             match v.get("outcome").and_then(|o| o.as_str()) {
 602|                 Some("ok") => ok += 1,
 603|                 Some("fail") => fail += 1,
 604|                 _ => {}
 605|             }
 606|         }
 607|     }
 608|     let (level, next_at) = if total >= 1000 {
 609|         (3u8, 1000usize)
 610|     } else if total >= 200 {
 611|         (2u8, 1000usize)
 612|     } else if total >= 20 {
 613|         (1u8, 200usize)
 614|     } else {
 615|         (0u8, 20usize)
 616|     };
 617|     Ok(StreamLevel { level, ok, fail, total, next_at })
 618| }
 619| 
 620| // B42: заметка релиза и самодиагностика инструментов и связей после установки.
 621| #[tauri::command]
 622| fn release_note() -> Result<String, String> {
 623|     let p = std::path::Path::new(RELEASE_DIR).join("LATEST.json");
 624|     std::fs::read_to_string(&p).map_err(|e| format!("Заметки релиза нет: {e}"))
 625| }
 626| 
 627| #[derive(Serialize)]
 628| #[serde(rename_all = "camelCase")]
 629| struct DiagItem {
 630|     id: String,
 631|     ok: bool,
 632|     detail: String,
 633|     hint: String,
 634| }
 635| 
 636| #[tauri::command]
 637| async fn diagnose(
 638|     app: tauri::AppHandle,
 639|     state: State<'_, mcp::McpState>,
 640| ) -> Result<Vec<DiagItem>, String> {
 641|     let mut out = Vec::new();
 642|     let gk = load_credentials().is_ok();
 643|     out.push(DiagItem {
 644|         id: "gigachat".into(),
 645|         ok: gk,
 646|         detail: if gk { "ключ задан".into() } else { "ключ не задан".into() },
 647|         hint: "Откройте «Подключение → GigaChat» и введите ключ авторизации.".into(),
 648|     });
 649|     let rk = router_key().is_ok();
 650|     out.push(DiagItem {
 651|         id: "router".into(),
 652|         ok: rk,
 653|         detail: if rk { "ключ задан".into() } else { "ключ не задан".into() },
 654|         hint: "Откройте «Подключение → RouterAPI» и введите ключ.".into(),
 655|     });
 656|     let ollama = reqwest::Client::builder()
 657|         .timeout(Duration::from_secs(2))
 658|         .build()
 659|         .map_err(|e| e.to_string())?
 660|         .get("http://127.0.0.1:11434/api/version")
 661|         .send()
 662|         .await
 663|         .is_ok();
 664|     out.push(DiagItem {
 665|         id: "ollama".into(),
 666|         ok: ollama,
 667|         detail: if ollama { "доступна".into() } else { "недоступна".into() },
 668|         hint: "Запустите Ollama: локальная модель СТРИМ ищет похожие случаи по опыту.".into(),
 669|     });
 670|     let roots = files::fs_roots_get(app).await.unwrap_or_default();
 671|     out.push(DiagItem {
 672|         id: "roots".into(),
 673|         ok: !roots.is_empty(),
 674|         detail: format!("папок с доступом: {}", roots.len()),
 675|         hint: "«Коннекторы → Доступ к файлам»: выдайте папку проекта.".into(),
 676|     });
 677|     let conns = mcp::mcp_status(state).await.unwrap_or_default();
 678|     out.push(DiagItem {
 679|         id: "mcp".into(),
 680|         ok: true,
 681|         detail: if conns.is_empty() { "программы не подключены".into() } else { format!("подключено: {}", conns.join(", ")) },
 682|         hint: "«Коннекторы»: подключайте Unreal, Blender, Figma по задаче.".into(),
 683|     });
 684|     let rel = std::fs::read_dir(RELEASE_DIR).is_ok();
 685|     out.push(DiagItem {
 686|         id: "release".into(),
 687|         ok: rel,
 688|         detail: if rel { "папка релизов доступна".into() } else { "папка релизов недоступна".into() },
 689|         hint: "Проверьте путь D:\\XR\\StreamXR\\release.".into(),
 690|     });
 691|     Ok(out)
 692| }
 693| 
 694| 
 695| #[derive(Serialize)]
 696| #[serde(rename_all = "camelCase")]
 697| struct UpdateInfo {
 698|     current: String,
 699|     available: Option<String>,
 700|     installer: Option<String>,
 701| }
 702| 
 703| fn version_key(v: &str) -> (u64, u64, u64) {
 704|     let mut it = v.trim().trim_start_matches('v').split('.');
 705|     let a = it.next().and_then(|s| s.parse().ok()).unwrap_or(0);
 706|     let b = it.next().and_then(|s| s.parse().ok()).unwrap_or(0);
 707|     let c = it
 708|         .next()
 709|         .and_then(|s| s.split(|ch: char| !ch.is_ascii_digit()).next()?.parse().ok())
 710|         .unwrap_or(0);
 711|     (a, b, c)
 712| }
 713| 
 714| #[tauri::command]
 715| fn app_version(app: tauri::AppHandle) -> String {
 716|     app.package_info().version.to_string()
 717| }
 718| 
 719| #[tauri::command]
 720| fn check_update(app: tauri::AppHandle) -> UpdateInfo {
 721|     let current = app.package_info().version.to_string();
 722|     let cur = version_key(&current);
 723|     let mut best: Option<(String, String)> = None;
 724|     if let Ok(entries) = std::fs::read_dir(RELEASE_DIR) {
 725|         for e in entries.flatten() {
 726|             let name = e.file_name().to_string_lossy().to_string();
 727|             if !name.starts_with("StreamXR_") || !name.to_lowercase().ends_with(".exe") {
 728|                 continue;
 729|             }
 730|             let ver = name
 731|                 .trim_start_matches("StreamXR_")
 732|                 .split('_')
 733|                 .next()
 734|                 .unwrap_or("")
 735|                 .to_string();
 736|             if ver.is_empty() {
 737|                 continue;
 738|             }
 739|             let key = version_key(&ver);
 740|             let better = key > cur
 741|                 && best.as_ref().map(|(v, _)| key > version_key(v)).unwrap_or(true);
 742|             if better {
 743|                 best = Some((ver, e.path().to_string_lossy().to_string()));
 744|             }
 745|         }
 746|     }
 747|     match best {
 748|         Some((ver, path)) => UpdateInfo { current, available: Some(ver), installer: Some(path) },
 749|         None => UpdateInfo { current, available: None, installer: None },
 750|     }
 751| }
 752| 
 753| #[tauri::command]
 754| fn run_installer(path: String) -> Result<(), String> {
 755|     let file = std::path::PathBuf::from(&path)
 756|         .canonicalize()
 757|         .map_err(|e| format!("Установщик не найден: {e}"))?;
 758|     let root = std::path::Path::new(RELEASE_DIR)
 759|         .canonicalize()
 760|         .map_err(|e| format!("Папка релизов недоступна: {e}"))?;
 761|     if !file.starts_with(&root) {
 762|         return Err("Установщик вне папки релизов.".into());
 763|     }
 764|     let is_exe = file
 765|         .extension()
 766|         .and_then(|e| e.to_str())
 767|         .map(|e| e.eq_ignore_ascii_case("exe"))
 768|         .unwrap_or(false);
 769|     if !is_exe {
 770|         return Err("Это не .exe.".into());
 771|     }
 772|     // B42: установка per-machine (C:\Program Files) требует прав администратора: окно UAC.
 773|     let shown = file.to_string_lossy().trim_start_matches(r"\\?\").replace("'", "''");
 774|     std::process::Command::new("powershell")
 775|         .args([
 776|             "-NoProfile",
 777|             "-WindowStyle",
 778|             "Hidden",
 779|             "-Command",
 780|             &format!("Start-Process -FilePath '{shown}' -Verb RunAs"),
 781|         ])
 782|         .spawn()
 783|         .map_err(|e| format!("Не удалось запустить установщик: {e}"))?;
 784|     Ok(())
 785| }
 786| 
 787| #[derive(Serialize)]
 788| #[serde(rename_all = "camelCase")]
 789| struct AgentStats {
 790|     steps: u64,
 791|     roles: u64,
 792|     last_role: String,
 793|     last_status: String,
 794|     last_ts: String,
 795| }
 796| 
 797| #[tauri::command]
 798| fn agent_stats() -> AgentStats {
 799|     let path = std::path::Path::new(r"D:\XR\StreamXR\logs\agent_log.jsonl");
 800|     let mut steps = 0u64;
 801|     let mut roles = std::collections::HashSet::new();
 802|     let mut last = (String::new(), String::new(), String::new());
 803|     if let Ok(text) = std::fs::read_to_string(path) {
 804|         for line in text.lines() {
 805|             if let Ok(v) = serde_json::from_str::<Value>(line) {
 806|                 steps += 1;
 807|                 let g = |k: &str| v.get(k).and_then(|x| x.as_str()).unwrap_or("").to_string();
 808|                 roles.insert(g("role"));
 809|                 last = (g("role"), g("status"), g("ts"));
 810|             }
 811|         }
 812|     }
 813|     AgentStats { steps, roles: roles.len() as u64, last_role: last.0, last_status: last.1, last_ts: last.2 }
 814| }
 815| 
 816| // --- Запуск команд из белого списка ---
 817| 
 818| 
 819| // B42: фоновый запуск релизного контура.
 820| fn start_release() -> Result<String, String> {
 821|     let root = std::path::Path::new(r"D:\XR\StreamXR");
 822|     let logs = root.join("logs");
 823|     let _ = std::fs::create_dir_all(&logs);
 824|     let log_path = logs.join("dev_release.log");
 825|     let out = std::fs::File::create(&log_path).map_err(|e| format!("Не создан лог: {e}"))?;
 826|     let err = out.try_clone().map_err(|e| e.to_string())?;
 827|     let mut cmd = std::process::Command::new("python");
 828|     cmd.arg("dev_release.py")
 829|         .current_dir(root)
 830|         .env("PYTHONUTF8", "1")
 831|         .stdin(std::process::Stdio::null())
 832|         .stdout(out)
 833|         .stderr(err);
 834|     #[cfg(windows)]
 835|     {
 836|         use std::os::windows::process::CommandExt;
 837|         cmd.creation_flags(0x0800_0000);
 838|     }
 839|     cmd.spawn().map_err(|e| format!("Не удалось запустить dev_release.py: {e}"))?;
 840|     Ok(format!(
 841|         "Релизный контур запущен в фоне (сборка идёт несколько минут). Ход: {}. По окончании здесь появится сообщение о релизе.",
 842|         log_path.display()
 843|     ))
 844| }
 845| 
 846| const SHELL_ALLOW: [&str; 10] = [
 847|     "python verify_python.py",
 848|     "python check_project.py",
 849|     "python backlog.py",
 850|     "python -m py_compile",
 851|     "git status",
 852|     "git log",
 853|     "git diff",
 854|     "cargo check",
 855|     "python dev_release.py",
 856|     "python repo_hygiene.py",
 857| ];
 858| 
 859| #[tauri::command]
 860| async fn shell_run(command: String) -> Result<String, String> {
 861|     let cmd = command.trim().to_string();
 862|     if cmd.is_empty() {
 863|         return Err("Пустая команда.".into());
 864|     }
 865|     if cmd.contains('|') || cmd.contains('>') || cmd.contains('&') || cmd.contains(';')
 866|         || cmd.contains('\n') || cmd.contains("--output")
 867|     {
 868|         return Err("Символы | > & ; , перевод строки и --output запрещены.".into());
 869|     }
 870|     let allowed = SHELL_ALLOW
 871|         .iter()
 872|         .any(|p| cmd == *p || cmd.starts_with(&format!("{p} ")));
 873|     if !allowed {
 874|         return Err(format!("Команда не в белом списке: {cmd}"));
 875|     }
 876|     // B42: релиз собирается долго, поэтому запускается отдельным процессом.
 877|     if cmd == "python dev_release.py" {
 878|         return start_release();
 879|     }
 880|     let mut it = cmd.split_whitespace();
 881|     let prog = match it.next() {
 882|         Some(p) => p.to_string(),
 883|         None => return Err("Не разобрать команду.".into()),
 884|     };
 885|     let args: Vec<String> = it.map(|s| s.to_string()).collect();
 886|     let mut proc = tokio::process::Command::new(&prog);
 887|     proc.args(&args)
 888|         .current_dir(r"D:\XR\StreamXR")
 889|         .stdin(std::process::Stdio::null());
 890|     let out = match tokio::time::timeout(Duration::from_secs(180), proc.output()).await {
 891|         Ok(Ok(o)) => o,
 892|         Ok(Err(e)) => return Err(format!("Не удалось запустить «{prog}»: {e}")),
 893|         Err(_) => return Err("Команда не завершилась за 180 секунд.".into()),
 894|     };
 895|     let mut text = String::from_utf8_lossy(&out.stdout).to_string();
 896|     let err = String::from_utf8_lossy(&out.stderr);
 897|     if !err.trim().is_empty() {
 898|         if !text.is_empty() {
 899|             text.push('\n');
 900|         }
 901|         text.push_str(&err);
 902|     }
 903|     let code = out.status.code().unwrap_or(-1);
 904|     if text.chars().count() > 4000 {
 905|         text = text.chars().take(4000).collect::<String>() + "\n... (обрезано)";
 906|     }
 907|     Ok(format!("[код {code}]\n{text}"))
 908| }
 909| 
 910| #[cfg_attr(mobile, tauri::mobile_entry_point)]
 911| pub fn run() {
 912|     tauri::Builder::default()
 913|         .manage(TokenCache::default())
 914|         .setup(|app| {
 915|             // В тестовом профиле окно подписано, чтобы не путать с установленным приложением.
 916|             if !profile_suffix().is_empty() {
 917|                 if let Some(w) = app.get_webview_window("main") {
 918|                     let _ = w.set_title("StreamXR (тест)");
 919|                 }
 920|             }
 921|             Ok(())
 922|         })
 923|         .manage(mcp::McpState::default())
 924|         .on_window_event(|window, event| {
 925|             if let tauri::WindowEvent::Destroyed = event {
 926|                 if let Some(state) = window.app_handle().try_state::<mcp::McpState>() {
 927|                     mcp::kill_all(&state);
 928|                 }
 929|             }
 930|         })
 931|         .invoke_handler(tauri::generate_handler![
 932|             diagnose,
 933|             release_note,
 934|         diagnose,
 935|         release_note,
 936|             agent_stats,
 937|             shell_run,
 938|             save_credentials,
 939|             connection_status,
 940|             clear_credentials,
 941|             gigachat_chat,
 942|             save_router_key,
 943|             router_status,
 944|             clear_router_key,
 945|             router_chat,
 946|             router_models,
 947|             web_search,
 948|             mcp::mcp_connect,
 949|             mcp::mcp_disconnect,
 950|             mcp::mcp_status,
 951|             mcp::mcp_tools,
 952|             mcp::mcp_call,
 953|             journal_append,
 954|             journal_level,
 955|             journal_read,
 956|             journal_info,
 957|             local::local_status,
 958|             local::local_embed,
 959|             local::local_chat,
 960|             files::fs_roots_get,
 961|             files::fs_root_add,
 962|             files::fs_root_remove,
 963|             files::fs_root_set_write,
 964|             files::fs_tools,
 965|             files::fs_call,
 966|             app_version,
 967|             check_update,
 968|             run_installer
 969|         ])
 970|         .run(tauri::generate_context!())
 971|         .expect("error while running StreamXR");
 972| }
```

### frontend/src/mistakes.js — ФАЙЛА НЕТ

### BACKLOG.md (74 строк, показано 74)

```
   1| # Бэклог StreamXR
   2| 
   3| Готово 6 из 55. Обновлено 2026-11-13 11:04.
   4| 
   5| ## P0: сейчас
   6| 
   7| - **B01** Бэклог и точка продолжения для ИИ. Зона: release. Статус: готово.
   8| - **B02** Подключить роли agents/*.md к промпту (buildSystem, agentChat). Зона: react-ui. (после B01) Статус: готово. Заметка: roleText в buildSystem есть, из agentChat не передаётся
   9| - **B03** shell_run: запуск команд из белого списка с подтверждением. Зона: rust-tauri. Статус: готово. Заметка: прочитать конец files.rs и riskOf
  10| - **B04** Правило непустого ответа внутри промпта агентов. Зона: providers. (после B02) Статус: готово.
  11| - **B05** Снять ложную ошибку R08 в redact.py:43. Зона: stream-model. Статус: готово.
  12| - **NB00** Скорость ответа ИИ: кэш инструментов, короткий промпт, стриминг. Зона: providers. Статус: в работе. Заметка: Патч применил кэш и лимиты. Настоящее ускорение ответа требует стриминга из Rust в React.
  13| 
  14| ## P1: основа
  15| 
  16| - **B06** Чистый коммит, .gitignore, проверка следов ИИ. Зона: release. Статус: готова к старту. Заметка: коммитит пользователь
  17| - **B07** Решение: оставить Tauri + React, графику PySide6 убрать. Зона: release. Статус: готова к старту. Заметка: рекомендация: Tauri
  18| - **B08** Убрать хлам старой линии (README, заглушки). Зона: release. (после B07) Статус: готово. Заметка: частично сделано
  19| - **B09** GigaChat: проверить 4 модели, изучить доступность по тарифам. Зона: providers. Статус: готова к старту.
  20| - **B10** RouterAPI: ключ, проверка моделей, каталог. Зона: providers. Статус: готова к старту. Заметка: формат GET /models не подтверждён
  21| - **B11** Unreal: группы редакторов, у каждой свои инструменты. Зона: unreal. (после B03) Статус: готова к старту. Заметка: 20 наборов уже получены
  22| - **B12** Правила записи в UE и обход блокировки экрана Windows. Зона: unreal. (после B11) Статус: ждёт B11.
  23| - **B13** Отбор инструментов под лимит 7000 символов, расчёт максимума. Зона: mcp-connectors. (после B11) Статус: ждёт B11.
  24| - **B14** Правила безопасности MCP и коннекторы для всех программ СТРИМ. Зона: mcp-connectors. (после B11) Статус: ждёт B11.
  25| - **B15** Проверить цикл ответ-вызов-результат на списке акторов. Зона: unreal. (после B02, B13) Статус: ждёт B13. Заметка: detectTargets уже исправлен
  26| - **B38** Панель проекта: описание, структура, бэклог, состояние, инструменты, модели, агенты. Зона: react-ui. Статус: в работе. Заметка: Вкладка Проект в App.jsx, чтение через fs_list/fs_read/mcp_status
  27| - **B42** Автоматический релизный контур: тест-запуск, per-machine, баннер релиза, самодиагностика. Зона: release. Статус: в работе. Заметка: dev_release.py, diagnose, release_note
  28| 
  29| ## P2: далее
  30| 
  31| - **B16** Навыки из kb/skills, формат SKILL.md. Зона: stream-model. (после B15) Статус: ждёт B15. Заметка: прочитать также BRIEF_STREAM_2.0, stream_chat.py, load_guard.py
  32| - **B17** Раздел Агенты в интерфейсе, роли оркестратора. Зона: react-ui. (после B16) Статус: ждёт B16.
  33| - **B18** Решение по приватности: моковые данные можно, данные завода нет. Зона: providers. Статус: готова к старту. Заметка: нужен ли локальный провайдер Ollama
  34| - **B19** Blender: uvx blender-mcp, проверить load_guard.py. Зона: mcp-connectors. (после B15) Статус: ждёт B15.
  35| - **B20** Figma: Dev Mode MCP. Зона: mcp-connectors. (после B19) Статус: ждёт B19.
  36| - **B22** Поиск в интернете через агента РОЙ: изучить и улучшить. Зона: providers. Статус: готова к старту. Заметка: web_search на регулярках хрупкий
  37| - **B23** Модель СТРИМ: перенос на Rust или Python-сервис рядом. Зона: stream-model. Статус: готова к старту. Заметка: нужны варианты и рекомендация
  38| - **B28** Потоковый вывод, видимое рассуждение, запуск, пауза, стоп. Зона: react-ui. (после B02) Статус: готова к старту.
  39| - **NB01** Создание бэклога и системы управления задачами. Зона: release. Статус: готова к старту. Заметка: Создание структуры документов для бэклога; Оформление текущих задач в формате карточек; Разделение задач по приоритетам (P0-P4)
  40| - **NB02** Анализ и реструктуризация проекта. Зона: release. Статус: готова к старту. Заметка: Анализ текущей структуры проекта; Предложение оптимальной структуры; Выявление проблем в текущей архитектуре
  41| - **NB03** Создание агентов для автономной разработки. Зона: release. Статус: готова к старту. Заметка: Проектирование агентов для каждой технологии; Создание агента-трекера задач; Разработка агента для понимания внутренней структуры StreamXR
  42| - **NB04** Обновление интерфейса. Зона: release. Статус: готова к старту. Заметка: Добавление панели состояния; Реализация индикатора прогресса; Улучшение дизайна и удобства использования
  43| - **NB05** Настройка процесса релизов. Зона: release. Статус: готова к старту. Заметка: Создание директории релизов; Автоматизация процесса сборки и упаковки; Настройка резервного копирования
  44| - **NB06** Решение технических вопросов. Зона: release. Статус: готова к старту. Заметка: Поиск и устранение проблемы с отсутствием build_and_run.ps1; Создание скриптов для автоматизации сборки и установки; Решение проблемы с путями и разрешениями
  45| - **NB07** Оптимизация взаимодействия. Зона: release. Статус: готова к старту. Заметка: Предложения по улучшению взаимодействия; Идеи по сокращению времени обработки запросов
  46| - **NB08** Запуск моделей через Ollama. Зона: release. Статус: готова к старту. Заметка: Команды для запуска моделей; Проверка доступности моделей
  47| - **NB09** Создание виртуальной файловой системы. Зона: release. Статус: готова к старту. Заметка: Реализация виртуальной модели файловой системы; Создание интерфейса для управления виртуальной ФС; Интеграция механизма виртуальных изменений
  48| - **NB10** Настройка разрешений. Зона: release. Статус: готова к старту. Заметка: Создание скриптов для настройки разрешений в Windows PowerShell; Исправление ошибок в скриптах
  49| - **NB11** Сборка и установка релиза. Зона: release. Статус: готова к старту. Заметка: Создание артефактов релиза; Автоматизация процесса сборки; Установка релиза на целевое оборудование
  50| - **NB12** Другие технические задачи. Зона: release. Статус: готова к старту. Заметка: Создание папок и файлов; Запуск скриптов и команд; Решение проблем с путями и разрешениями
  51| - **B39** Боковая панель проекта рядом с чатом: дерево файлов, автозаполнение паспорта. Зона: react-ui. Статус: в работе. Заметка: Панель как в VS Code: aside справа от чата, дерево как в проводнике
  52| - **B40** Роли ux-ui и инструментов: blender, figma, office. Зона: ux-ui. Статус: в работе. Заметка: файлы ролей добавлены скриптом роя
  53| - **B41** Рой: ядро roy.md и реплики зон, репликация знаний. Зона: stream-model. Статус: в работе. Заметка: рой ускоряет разработку и проверку
  54| 
  55| ## P3: позже
  56| 
  57| - **B21** PowerPoint, Word, Excel. Зона: mcp-connectors. (после B20) Статус: ждёт B20. Заметка: PowerPoint строго последним
  58| - **B24** Уровень 1: поиск похожих случаев, bge-m3. Зона: stream-model. (после B23) Статус: ждёт B23.
  59| - **B25** Уровень 2: выгрузка датасета. Зона: stream-model. (после B24) Статус: ждёт B24.
  60| - **B26** Уровень 3: дообучение LoRA, сначала условия и лицензии. Зона: stream-model. (после B25) Статус: ждёт B25.
  61| - **B27** Живой уровень обучения в интерфейсе. Зона: react-ui. (после B24) Статус: ждёт B24.
  62| - **B29** Стиль как в старом СТРИМе по реальному CSS. Зона: react-ui. Статус: готова к старту.
  63| - **B30** Проекты с привязкой к папке, история чатов. Зона: react-ui. Статус: готова к старту.
  64| - **B31** Релиз: иконка, тесты, подпись, автообновление, диагностика. Зона: release. Статус: готова к старту.
  65| 
  66| ## P4: в конце
  67| 
  68| - **B32** Токены: всего, потрачено, осталось, сброс. Зона: providers. Статус: готова к старту. Заметка: отложено вами
  69| - **B33** Монтаж: свой упрощённый видеоредактор. Зона: release. Статус: готова к старту. Заметка: на потом
  70| - **B34** Импульс (часть B): среда, ЦДС, установки, UI-кит и остальное. Зона: unreal. Статус: готова к старту. Заметка: после всего
  71| - **B35** STREAM: сверить версию, убрать облачные связи, чистка, реестр проектов. Зона: release. Статус: готова к старту. Заметка: выбрать нужное
  72| - **B36** Изучить KY_Agent и ImpulseDigitalTwin, взять полезное. Зона: release. Статус: готова к старту.
  73| - **B37** Напомнить: изучить D:\XR\AI_NPZ_Qwen. Зона: release. Статус: готова к старту. Заметка: напомнить в конце
  74| 
```

### HANDOFF.md (124 строк, показано 124)

```
   1| # HANDOFF — StreamXR
   2| 
   3| Положить в `D:\XR\StreamXR\HANDOFF.md` (файл в .gitignore). Прикладывать в начале новой сессии и писать «продолжай».
   4| Скрипт `auto_builder.py` при каждом запуске пересобирает этот файл, но раздел «Заметки сессии» в конце сохраняет.
   5| 
   6| ## Цель проекта
   7| Настольное приложение StreamXR: ИИ-помощник для разработки продуктов, презентаций, отчётов и видео-проморолика. Работает через MCP в Unreal Engine, Blender, Figma, Word, Excel, PowerPoint.
   8| - Выбор ИИ-провайдера и облачной модели через API. Показывать по модели: всего токенов, потрачено, осталось, когда сброс (отложено).
   9| - Локальная модель СТРИМ работает без интернета. Обучается на запросах пользователя и ответах облачных ИИ, помнит что сработало и что нет, как исправить, найти, восстановить.
  10| - Разработка только в `D:\XR\StreamXR` (инструменты, релизы, установщик .exe), подключено к git: https://github.com/KYDezign/StreamXR.git (логин KYDezign).
  11| - Установка .exe на диск C как обычное приложение (как Claude, Cursor).
  12| - Основа: `D:\XR\STREAM` (Python, большая архитектура; интерфейс в стиле старого СТРИМа) и `D:\XR\StreamWeb` (React, чат с GigaChat).
  13| - Прежний проект со всеми системами и UE-плагином: `D:\XR\ImpulsDigitalXR`.
  14| 
  15| ## Интерфейс
  16| - Сверху три режима: Разработка, Презентация, Монтаж («Монтаж» в самом конце, пока заглушка).
  17| - Вверху справа выбор ИИ-провайдера и модели, индикатор «ключ задан».
  18| - Боковая панель: логотип; «Проекты»; «Персонализация» (модель СТРИМ и уровень обучения, агенты, скиллы, коннекторы, плагины, редакторы, справочники); «Подключение» (GigaChat (Сбер), RouterAPI).
  19| - Только тёмная тема. Светлую не трогать.
  20| - Стиль как в старом СТРИМе: сейчас приближение по скриншоту (чёрно-серый, белая основная кнопка, пилюли, моно-заголовки капсом). Точный CSS из `D:\XR\STREAM\code` не изучался: попросить файл стилей или палитру.
  21| 
  22| ## Правила
  23| - Порядок этапов: I (локальная модель СТРИМ, учится сразу), A, C, E, F, D, затем B, G, H, J. «Монтаж» в самом конце.
  24| - Приоритет коннекторов: Unreal Engine, Blender, Figma, PowerPoint (PowerPoint строго последним).
  25| - В проекте (код, коммиты, docs, установщик) не должно быть упоминаний, что он разработан ИИ.
  26| - Каждый скрипт в конце обновляет handoff.
  27| - Правила работы с кодом: AGENT_RULES.md (в корне, в .gitignore). Читать до первой правки: границы записи, безопасность, архитектура, порядок завершения работы.
  28| - Среда: Windows, PowerShell 5.1. У ассистента есть доступ к файлам разрешённых папок через инструмент files (блок tool). Запускать команды (cargo, npm, python) он не может: сборку запускает пользователь.
  29| - Бюджет: у пользователя закончились деньги на платные планы. Работаем в бесплатных рамках: без управления браузером и компьютером, без расписаний.
  30| 
  31| ## Стек и решения
  32| - Оболочка: Tauri v2 (Rust) + React на Vite. Идентификатор `com.streamxr.desktop`. Установщик NSIS в `D:\XR\StreamXR\release`.
  33| - Python-часть из STREAM планируется как локальный сервис рядом с окном (MCP, поиск, учёт токенов, обучение СТРИМ). Не начата.
  34| - Стек StreamXR: Tauri v2 + React. Возврат графической оболочки на PySide6 не планируется. Python-модули опыта и Ollama сохраняются; QML не удаляется без проверки ссылок.
  35| - ИИ-провайдеры (Rust, `frontend/src-tauri/src/lib.rs`, ключи в хранилище Windows через keyring, не в проекте):
  36|   - GigaChat: OAuth `https://ngw.devices.sberbank.ru:9443/api/v2/oauth`, чат `https://api.giga.chat/v1/chat/completions`, scope `GIGACHAT_API_PERS` (B2B, CORP тоже поддержаны), галочка «Не проверять сертификаты». Модели (идентификаторы по документации Сбера): `GigaChat-3-Ultra` (физлицам в freemium), `GigaChat-2-Max`, `GigaChat-2-Pro`, `GigaChat-2` (это «GigaChat 2 Lite»; в документации явно не подписан Lite, проверяется кнопкой). Доступность моделей по тарифам в документации не найдена.
  37|   - RouterAPI: база `https://routerapi.ru/api/v1`, авторизация `Authorization: Bearer <ключ>`, формат OpenAI (`POST /chat/completions`, поля `model`, `messages`, ответ `choices[0].message.content`). Идентификаторы вида `разработчик/модель` из каталога routerapi.ru/models (в списке по умолчанию: `anthropic/claude-sonnet-5.5`, `deepseek/deepseek-v4-pro`, `openai/gpt-6.1-sol`, `google/gemini-2.5-flash`). Список моделей пользователя хранится в localStorage (`streamxr.routerModels`) и редактируется в форме. Эндпоинт `GET /models` (кнопка «Загрузить каталог») упомянут только на странице ошибок RouterAPI, формат не подтверждён. Коды: 401 ключ, 402 баланс, 403 модель недоступна, 429 лимит, 5xx сбой. GigaChat-моделей в видимом каталоге RouterAPI не найдено.
  38|   - Команды Tauri: `save_credentials`, `connection_status`, `clear_credentials`, `gigachat_chat`; `save_router_key`, `router_status`, `clear_router_key`, `router_chat`, `router_models`; `web_search`; MCP: `mcp_connect`, `mcp_disconnect`, `mcp_status`, `mcp_tools`, `mcp_call`.
  39|   - Ответ чата содержит `model` из ответа API, под сообщением показывается «провайдер · модель». По этому полю проверять, какая модель реально отвечает (слова самой модели о себе ненадёжны).
  40| - Форма «Подключение»: у каждого провайдера панель с ключом, а ниже таблица моделей с кнопкой «Проверить» (тест-запрос, статус и текст ошибки).
  41| - Поиск в интернете: команда `web_search` (DuckDuckGo HTML), переключатель под полем ввода. Разбор выдачи не проверен вживую.
  42| - Коннекторы: MCP-клиент в `src-tauri/src/mcp.rs` (stdio через `cmd /C` и HTTP). Карточки в `Персонализация → Коннекторы`: Blender `uvx blender-mcp` (нужны uv и аддон BlenderMCP, Connect), Figma HTTP `http://127.0.0.1:3845/mcp` (десктопная Figma, сервер Dev Mode MCP), Unreal Engine и PowerPoint: строка запуска пустая.
  43| - Ответы модели отображаются с разметкой (заголовки, списки, жирный, код).
  44| 
  45| ## Структура
  46| - `streamxr/streamxr.db` — SQLite (memory_stream, skills), `streamxr/kb`
  47| - `frontend/src/App.jsx`, `App.css` — интерфейс (источник правды, скрипт их не перезаписывает)
  48| - `frontend/src-tauri/` — Tauri v2: `Cargo.toml` (генерирует скрипт), `src/lib.rs`, `src/mcp.rs` (скрипт их не перезаписывает), `tauri.conf.json`, `capabilities`
  49| - `release/` — установщики; `BUILD_LOG.txt` — лог последнего запуска
  50| 
  51| ## Как обновлять
  52| 1. Ассистент присылает `update.zip` (пути относительно `frontend`: `src/App.jsx`, `src/App.css`, `src-tauri/src/lib.rs`, `src-tauri/src/mcp.rs`) и `auto_builder.py`.
  53| 2. Распаковать архив в `D:\XR\StreamXR\frontend` с заменой, заменить `auto_builder.py`.
  54| 3. `cd D:\XR\StreamXR` и `python auto_builder.py`. Rust-код ассистент скомпилировать у себя не может (нет сети), поэтому при ошибке сборки пользователь присылает текст ошибки. JSX ассистент проверяет esbuild.
  55| 4. Ассистент читает исходники сам через инструмент files; bundle_StreamXR.md нужен только как запасной вариант (ключи в нём заменены на ***).
  56| 5. Версия: auto_builder.py сам поднимает patch-версию в tauri.conf.json, package.json и Cargo.toml (bump_version, вызов внутри setup_tauri) и перед сборкой Rust спрашивает «Собрать? (да/нет)».
  57| 6. Обновление на диске C: раздел «Персонализация → Обновление» (команды app_version, check_update, run_installer): ищет новый StreamXR_*_x64-setup.exe в папке release и запускает его. Запускается только .exe внутри release.
  58| 
  59| ## Проект ImpulsDigitalXR (по отчёту разведки 2026-11-08)
  60| - `D:\XR\ImpulsDigitalXR`: 11513 файлов, 9.1 ГБ. Корневой README описывает состав. Старые пути `D:\XR\AI_NPZ`, `ImpulseAgents`, `Assets`, `Blender` оставлены junction-ссылками. Рядом, но не внутри: `D:\XR\ImpulseDigitalTwin` (старый проект с git и CLAUDE.md).
  61| - Unreal Engine 5.8. Проекты: `AI_NPZ` (основной, цифровой двойник МНПЗ, карта `L2_MNPZ`), мастерские `Workshops\UIKit_Dev`, `UIKit_Build_B`, `UIKit_Build_C` (разработка плагина `Kits\ImpulseUIKit`, v0.4.0-dev). В проектах включены плагины ModelContextProtocol, EditorToolset, PythonScriptPlugin, EditorScriptingUtilities (у AI_NPZ ещё Terminal, VaRest, PixelStreaming2, OpenXR).
  62| - MCP для Unreal встроенный (плагин ModelContextProtocol), транспорт HTTP: AI_NPZ порт 8000, мастерские 8010 и выше. В `Workshops\UIKit_Dev\.mcp.json` сервер `unreal`, type http, url `http://localhost:8010/mcp`. Для AI_NPZ путь `/mcp` предположен по аналогии, не подтверждён. Отдельный MCP-сервер ставить не нужно, нужно открыть проект в редакторе. Клиент StreamXR (`mcp.rs`) HTTP поддерживает.
  63| - Правила работы с редактором UE (из README и TODO проекта): редактор один; записи через MCP строго по одной; перед записью остановить PIE; большие `write_graph_dsl` вешают редактор (HUD собирать по модулям); редактор не стартует при заблокированном экране Windows; перед удалением или переименованием ассетов копировать карту в `Saved/MapBackups`.
  64| - Инструменты проекта: Python для редактора в `AI_NPZ\Scripts\UE` (`uepy.py`, `ue.py`, `bpq.py`, `umg.py`, `build.py` и др.), Blender-скрипты в `AI_NPZ\Blender\scripts` (Blender 5.2), данные в `AI_NPZ\Data` (AutomationML).
  65| - `ImpulseAgents` — плагин Claude Code: агенты orchestrator, knowledge-curator, ui-architect, ue-ui-builder, ue-blueprint-engineer, mnemo-builder, data-modeler, ue-scene-builder, qa-verifier и база знаний `kb\` с навыками `ue-dsl`, `ui-kit`, `ue-scene`, `ue-qa`, `data-model`. Это прежний оркестратор, он работал через платный сервис.
  66| - СТРИМ (ImpulseDesk) уже существует: `ImpulseAgents\desk` (PySide6/QML, порт 8765, `backend.py`, `app\stream_chat.py`, `load_guard.py`, `BRIEF_STREAM_2.0.md`, запуск `start_stream.ps1` в корне). Ollama там уже используется. Дизайн-система Figma «СПЕКТР» (ссылки встречаются в файлах).
  67| - Предложение ассистента: StreamXR заменяет прежний оркестратор: навыки из `kb\skills` подаются выбранной модели (GigaChat или RouterAPI) как инструкции, а инструменты UE, Blender, Figma приходят по MCP.
  68| 
  69| ## Процесс СТРИМ: чат с инструментами
  70| Пользователь пишет обычный запрос выбранной модели и получает ответ. Если нужны файлы или программы, модель сама вызывает инструменты блоком с меткой tool и JSON-списком calls (текстовый протокол, не function calling); приложение выполняет вызовы и возвращает результаты, цикл до 10 раундов.
  71| Разрешения как у ассистента: чтение внутри разрешённых папок идёт сразу; обращение к новой папке вызывает вопрос в чате («Только читать / Читать и править / Отказать»); любое изменение или удаление подтверждается кнопкой (подтверждение открывает запись в папке). Для программ по MCP безопасными считаются инструменты с именами get/list/read/describe/find/search/query/inspect/view/show/fetch/count/check, остальное спрашивает.
  72| Фильтр: из запроса убираются ключи, пароли, имя пользователя Windows. Наружу данные не уходят, кроме выбранной облачной модели: она видит то, что прочитала через инструменты.
  73| Обучение: каждый обмен (запрос, вызовы, решения, исходы) пишется в `journal.jsonl`; под ответом кнопки 👍/👎. Похожие прошлые случаи (3 удачных, 2 неудачных) подмешиваются в системный промпт автоматически. Случай без оценки считается удачным, если все вызовы прошли и ничего не отклонено.
  74| Файлы: `frontend/src/pipeline.js` (логика, тесты в Node пройдены), `agentChat.js` (цикл, проверен на имитации Tauri), `AskCard.jsx`, `FilesPanel.jsx`, `lib.rs` (журнал), `files.rs`. Старые `TaskCard.jsx` и `streamFlow.js` (карточки планов) убраны, их можно удалить из папки.
  75| Роли StreamXR находятся в agents/*.md и подмешиваются в системный промпт по запросу через pipeline.js. Это инструкции модели, а не самостоятельные фоновые процессы. Подключение прежних навыков и интерфейс управления агентами — отдельные задачи.
  76| При отказе модели от инструментов приложение использует напоминание. Подтверждено пользователем: сборка 0.1.4; проверки Python и связок Rust/React; сборка Vite после B04; B04 отмечена пользователем проверенной в окне. Доступность каждой модели и поведение отдельных MCP-серверов проверяются отдельно.
  77| 
  78| ## Файловый коннектор
  79| Облачная модель получает инструменты `fs_roots`, `fs_list`, `fs_stat`, `fs_read`, `fs_search` (чтение), `fs_edit`, `fs_write`, `fs_mkdir` (изменение), `fs_delete` (в корзину приложения). Работает внутри приложения, без сервера и порта: `frontend/src-tauri/src/files.rs`, панель `frontend/src/FilesPanel.jsx` в `Персонализация → Коннекторы → Доступ к файлам`.
  80| Правила: только папки, которые пользователь добавил (у каждой режим «только чтение» или «запись»); путь проверяется после canonicalize, `..` и ссылки наружу запрещены; файлы с секретами (.env, ключи, сертификаты) не читаются и не пишутся; перед правкой копия в `fs_backups` папки данных приложения; аудит в `fs_audit.log`; риск шага (read/write/destructive) выставляет приложение, а не модель; содержимое прочитанных файлов уходит модели только по кнопке «Отправить результат модели».
  81| Чужая заготовка с Python-сервером FastAPI (порт 8765, `mcp_call_fs`) не используется: открытый порт без авторизации, заглушка в Rust, структура не совпадает с проектом.
  82| 
  83| ## Состояние сборки
  84| - Последний запуск: 2026-11-13 09:36:41
  85| - Статус: УСПЕХ
  86| - Этап: завершено
  87| - Установщик: D:\XR\StreamXR\release\StreamXR_0.1.37_x64-setup.exe
  88| - Лог: D:\XR\StreamXR\BUILD_LOG.txt
  89| 
  90| ## История сборок
  91| - 2026-11-12 09:49:53: УСПЕХ (этап: завершено)
  92| - 2026-11-12 10:27:21: УСПЕХ (этап: завершено)
  93| - 2026-11-12 16:36:14: УСПЕХ (этап: завершено)
  94| - 2026-11-12 16:47:32: УСПЕХ (этап: завершено)
  95| - 2026-11-12 17:02:27: УСПЕХ (этап: завершено)
  96| - 2026-11-12 17:13:30: УСПЕХ (этап: завершено)
  97| - 2026-11-12 17:17:56: УСПЕХ (этап: завершено)
  98| - 2026-11-12 17:37:18: УСПЕХ (этап: завершено)
  99| - 2026-11-13 09:26:58: УСПЕХ (этап: завершено)
 100| - 2026-11-13 09:36:41: УСПЕХ (этап: завершено)
 101| 
 102| ## Что дальше (по порядку)
 103| 1. Актуальную задачу выбирать по backlog.json и python backlog.py resume. Старая точка закрытой задачи не является указанием к повторной разработке.
 104| 2. B08: отдельно проверить оставшиеся QML-файлы и ссылки на старую графическую оболочку. Без проверки ничего не удалять.
 105| 3. B06: проверить изменения и подготовить коммит; B09/B10: проверить доступность моделей у провайдеров.
 106| 4. B11: группы редакторов с собственными инструментами; затем безопасность и отбор инструментов MCP.
 107| 5. Навыки прежнего проекта изучать по мере задач. Blender и Figma проверять отдельно; PowerPoint подключать последним среди основных коннекторов.
 108| 6. Python-модули опыта и Ollama сохранять. Токены и монтаж отложены.
 109| 
 110| ## Заметки сессии
 111| - B44: после принятия релиза (кнопка «Обновить» или «Установить») приложение само запускает python repo_hygiene.py apply --yes: уверенные находки уходят в карантин D:\XR\_StreamXR_quarantine, сомнительные остаются в logs\hygiene_report.md.
 112| - B43: агент repo-hygiene: python repo_hygiene.py ищет лишнее в репозитории, apply --yes переносит в карантин рядом с репозиторием (restore возвращает), удаления нет.
 113| - B42: релизный контур: python dev_release.py собирает и тестирует target/release, основной образ ставится per-machine в C:\Program Files\StreamXR, баннер показывает номер релиза и предлагает обновить (можно отложить), после запуска СТРИМ проверяет ключи, Ollama, папки и папку релизов.
 114| - Подтверждено пользователем: сборка и запуск окна, чат с GigaChat отвечает (ключ задан), тёмный интерфейс. Сборка с MCP-клиентом прошла (15:37); исходники в присланном bundle_StreamXR.md совпадают с отправленными ассистентом.
 115| - Разведка `D:\XR\ImpulsDigitalXR` получена (`scan_ImpulsDigitalXR.md`), выводы в разделе выше. В карточку Unreal Engine подставлен HTTP-адрес `http://localhost:8000/mcp`.
 116| - Не подтверждено: работа карточек коннекторов, поиск в интернете, новая форма RouterAPI и таблица четырёх моделей GigaChat (только что написаны; Rust ассистент не компилировал, JSX проверен esbuild).
 117| - Пользователь сомневался, что в чате отвечает именно Ultra: сама модель отвечала уклончиво. Теперь под ответом выводится модель из ответа API.
 118| - Пользователь хочет через RouterAPI подключать модели разных разработчиков (ключ вводит сам) и использовать четыре модели GigaChat: 3 Ultra, 2 Max, 2 Pro, 2 Lite.
 119| - Прежний оркестратор (плагин `ImpulseAgents` для Claude Code) работал через платный сервис, оплата закончилась. StreamXR должен его заменить на моделях GigaChat и RouterAPI.
 120| - слой СТРИМ: `frontend/src/streamLayer.js` и `frontend/src-tauri/src/local.rs`. Перед облачной моделью запрос проходит локальный слой: похожие случаи из журнала ищутся эмбеддингами (bge-m3 в Ollama), роль из `agents/*.md` при необходимости подбирает локальная модель (qwen3.5, иначе stream-1). Настройки в localStorage `streamxr.stream`: enabled, embedModel, routeModel. Ollama не запущена: чат работает как раньше. Rust не компилировался, поведение с запущенной Ollama не проверено. Копии: `logs\stream_layer_backup_20261111_120630`.
 121| - разбор XML-вызовов: `pipeline.js` понимает вызовы в XML (`<invoke name=...><parameter ...>`, `<tool_call>{json}</tool_call>`) и определяет программу по имени инструмента. `agentChat.js`: при нераспознанной разметке один раз просит блок tool; если модель пишет «создано», а инструменты не вызывались, выводится предупреждение. Причина: GigaChat не следовал формату блока tool, файл не создавался. Не проверено в окне. Копии: `logs\tool_parse_backup_20261111_125354`.
 122| - разбор вызовов v2: `pipeline.js` понимает вызовы в XML (`<invoke name=...><parameter ...>`, `<tool_call>`, `<function_call>`) и в JSON без поля calls, приводит аргументы к типам по схеме инструмента (содержимое файла остаётся строкой), определяет программу по имени инструмента. `agentChat.js`: при нераспознанной разметке один раз просит блок tool, затем пишет понятный итог; если модель пишет «создано», а изменение не выполнено, выводится предупреждение; запись в новую папку спрашивает разрешение на запись. Причина: модель не следовала формату блока tool, файл не создавался. Не проверено в окне. Копии: `logs\tool_parse_backup_20261111_150748`.
 123| 
 124| <!-- SNAPSHOT:BEGIN -->
```

