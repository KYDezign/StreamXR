# REPO_RULES

1. Сборка только python auto_builder.py --yes; он вызывает контролёры и падает при любой ошибке.
2. Любой новый .py в репозитории обязан проходить verify_python.py: без неиспользуемых импортов,
3. без молчаливых except, с переводом строки в конце, без слов-подозрений на секреты в коде.
4. release/build.py — легаси PyInstaller/QML, не трогать.
5. App.jsx, App.css, lib.rs, mcp.rs, figma_bridge.rs сборщик не перезаписывает.
6. Cargo.toml, tauri.conf.json, package.json генерируются сборщиком.
7. Figma: нативный HTTP-мост figma_bridge.rs на 127.0.0.1:8765.
8. Протокол моста: выдача команды {id, cmd:{tool, args}}, приём результата {id, data}.
9. Плагин Figma и figma_bridge.rs наугад не патчить: сначала читать протокол.
10. MCP-карточка figma игнорируется агентом (PATCH_FIGMA_MCP_SKIP).
11. JSX проверять сборкой vite: пакетов esbuild и @babel/parser в node_modules нет.
12. re.sub: замена через lambda, иначе обратные слэши Windows ломают шаблон.
13. npm и npx на Windows запускать через shell=True.
14. subprocess: encoding utf-8, errors replace.
15. Удаление только в .quarantine с манифестом и возможностью возврата.
16. Перед карантином проверять ссылки в живом коде.
17. Хотфиксы в корень не плодить: всё через repo_warden.py.
