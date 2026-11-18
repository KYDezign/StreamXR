# -*- coding: utf-8 -*-
"""
apply_selfpath_fix.py — короткие вопросы о себе отвечаются из реестра ядра.
НЕ собирает, НЕ запускает auto_builder, НЕ убивает streamxr.exe.
"""
import datetime, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHAT = ROOT / "frontend" / "src" / "agentChat.js"
APP = ROOT / "frontend" / "src" / "App.jsx"
LOGS = ROOT / "logs"
DIAG = LOGS / "selfpath_diag.txt"
REG_PATH = str((ROOT / "stream_registry.md")).replace("\\", "/")

ASKS = r"""[
    /^(а )?что (ты )?умеешь$/,
    /^что ты можешь$/,
    /^кто ты$/,
    /^расскажи о себе$/,
    /^из чего (ты )?состоишь$/,
    /^какие (у тебя )?(есть )?агенты$/,
    /^какие (у тебя )?(есть )?модели$/,
    /^какие (у тебя )?(есть )?навыки$/,
    /^какие (у тебя )?(есть )?инструменты$/,
    /^какая (у тебя )?версия$/,
    /^(покажи|дай) (реестр|статус|состояние)( ядра| стрим)?$/
  ]"""

CHAT_BLOCK = r"""
  // === SELF-PATH v2: короткие вопросы о себе — из реестра, без модели и веб-поиска ===
  const SELF_REGISTRY = '__REG__';
  const selfNorm = (s) => String(s || '').toLowerCase().replace(/ё/g, 'е')
    .replace(/\s+/g, ' ').replace(/[?!.\s]+$/, '').trim();
  const SELF_ASKS = __ASKS__;
  if (SELF_ASKS.some((re) => re.test(selfNorm(clean)))) {
    const strip = (raw) => String(raw || '').split('\n')
      .filter((l) => !l.startsWith('— строки'))
      .map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
    let body = '';
    let err = '';
    try {
      body = strip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_REGISTRY, max_lines: 400 } }));
    } catch (e) { err = String(e); }
    if (!body) {
      const rootsNow = await invoke('fs_roots_get').catch(() => []);
      for (const r of (rootsNow || [])) {
        if (body) break;
        try {
          const p = String(r.path).replace(/[\\/]+$/, '') + '/stream_registry.md';
          body = strip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: p, max_lines: 400 } }));
        } catch (e) { err = String(e); }
      }
    }
    if (!body) {
      const groups = Object.entries(toolsBy || {}).map(([id, list]) => '- ' + id + ': ' + ((list || []).length) + ' инстр.');
      const oll = await invoke('sx_ollama_tags').catch(() => null);
      const loc = ((oll && oll.models) || []).map((m) => m.name || m);
      const cs = foldJournal(events);
      body = [
        'Реестр ядра не прочитан: ' + SELF_REGISTRY + (err ? ' — ' + err : ''),
        'Обновите его командой: python stream_status.py',
        '',
        'Что известно сейчас:',
        'Инструменты:',
        (groups.join('\n') || '- нет подключённых'),
        'Локальные модели: ' + (loc.join(', ') || 'Ollama недоступна'),
        'Журнал опыта: случаев ' + cs.length
          + ', успешно ' + cs.filter((c) => c.outcome === 'ok').length
          + ', неудачно ' + cs.filter((c) => c.outcome === 'fail').length
      ].join('\n');
    }
    await log(turnId, 'request', { text: clean, project: projectName || '' });
    append({ role: 'assistant', content: body, meta: providerLabel + ' · реестр ядра', turnId });
    return;
  }
"""

APP_HELPER = r"""
// SELF-PATH v2: короткие вопросы о себе — без веб-поиска. Список совпадает с agentChat.js.
const SELF_ASK_RE = __ASKS__;
function isSelfAsk(s) {
  const n = String(s || '').toLowerCase().replace(/ё/g, 'е')
    .replace(/\s+/g, ' ').replace(/[?!.\s]+$/, '').trim();
  return SELF_ASK_RE.some((re) => re.test(n));
}
"""


def match_brace(t, start):
    i, depth, n = start, 0, len(t)
    while i < n:
        c = t[i]
        if c == '/' and i + 1 < n and t[i + 1] == '/':
            j = t.find('\n', i); i = n if j < 0 else j + 1; continue
        if c == '/' and i + 1 < n and t[i + 1] == '*':
            j = t.find('*/', i + 2); i = n if j < 0 else j + 2; continue
        if c in '"\'`':
            q = c; i += 1
            while i < n:
                if t[i] == '\\': i += 2; continue
                if t[i] == q: i += 1; break
                i += 1
            continue
        if c == '/':
            k = i - 1
            while k >= 0 and t[k] in ' \t\r\n': k -= 1
            prev = t[k] if k >= 0 else ''
            if prev == '' or prev in '(,=:[!&|?{};':
                i += 1; cls = False
                while i < n:
                    if t[i] == '\\': i += 2; continue
                    if t[i] == '[': cls = True
                    elif t[i] == ']': cls = False
                    elif t[i] == '/' and not cls:
                        i += 1
                        while i < n and t[i].isalpha(): i += 1
                        break
                    elif t[i] == '\n': break
                    i += 1
                continue
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: return i + 1
        i += 1
    return -1


def cut_block(t, marker):
    p = t.find(marker)
    if p < 0: return t, None
    m = re.compile(r'\bif\s*\(').search(t, p)
    if not m: return t, 'после маркера нет if'
    ob = t.find('{', m.end())
    if ob < 0: return t, 'нет открывающей скобки'
    end = match_brace(t, ob)
    if end < 0: return t, 'скобки не сошлись'
    return t[:p] + t[end:], 'удалено строк: ' + str(t[p:end].count('\n') + 1)


def grep(t, pats):
    out = []
    for n, line in enumerate(t.splitlines(), 1):
        for p in pats:
            if re.search(p, line):
                out.append(str(n) + ': ' + line.strip()[:160]); break
    return out


def ver(p):
    try:
        if p.suffix == '.json':
            return json.loads(p.read_text(encoding='utf-8-sig')).get('version', '')
        for line in p.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('version'):
                return line.split('=', 1)[1].strip().strip('"')
    except Exception:
        pass
    return ''


COND_RE = r'if\s*\(\s*searchOn\s*&&\s*!\s*(isSystemCommand|isSelfQ)\s*\(\s*content\s*\)\s*\)'
TOOLS_RE = r'\bconst\s+toolsBy\s*=\s*await\s+loadTools(?:Cached)?\(\s*\)\s*;'


def main():
    rep = ['=== apply_selfpath_fix.py ===', 'Реестр: ' + REG_PATH, '']
    for p in (CHAT, APP):
        if not p.exists():
            print('Не найден: ' + str(p)); return 1
    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    app = APP.read_text(encoding='utf-8-sig', errors='replace')

    need_chat = [
        ('toolsBy', r'\bconst\s+toolsBy\s*=\s*await\s+loadTools'),
        ('clean', r'\bconst\s+clean\s*='),
        ('turnId', r'\bconst\s+turnId\s*='),
        ('run/append', r'async\s+function\s+run\s*\(\s*\{[^}]*append'),
        ('log()', r'async\s+function\s+log\s*\('),
        ('invoke', r"import\s*\{\s*invoke\s*\}\s*from\s*'@tauri-apps/api/core'"),
        ('projectName', r'\bprojectName\b'),
        ('providerLabel', r'\bproviderLabel\b'),
        ('foldJournal', r'\bfoldJournal\b'),
        ('events', r'\bconst\s*\[\s*events\s*,'),
    ]
    need_app = [
        ('send(content)', r'async\s+function\s+send\s*\(\s*content\s*\)'),
        ('searchOn', r'\bconst\s*\[\s*searchOn\s*,'),
        ('web_search', r"invoke\(\s*'web_search'"),
    ]
    miss = []
    rep.append('--- Якоря agentChat.js ---')
    for name, pat in need_chat:
        ok = re.search(pat, chat) is not None
        rep.append(('  есть  ' if ok else '  НЕТ   ') + name)
        if not ok: miss.append('agentChat.js: ' + name)
    rep.append('--- Якоря App.jsx ---')
    for name, pat in need_app:
        ok = re.search(pat, app) is not None
        rep.append(('  есть  ' if ok else '  НЕТ   ') + name)
        if not ok: miss.append('App.jsx: ' + name)
    if not re.search(TOOLS_RE, chat): miss.append('agentChat.js: const toolsBy = await loadTools...')
    if not re.search(COND_RE, app): miss.append('App.jsx: if (searchOn && !isSystemCommand(content))')

    if miss:
        rep += ['', 'ПРАВКИ НЕ ПРИМЕНЕНЫ. Не найдено:', '  ' + '\n  '.join(miss), '',
                '--- Фактические строки agentChat.js ---']
        rep += grep(chat, [r'\bconst\s+toolsBy\b', r'\bconst\s+clean\b', r'\bconst\s+turnId\b',
                           r'async\s+function\s+run', r'async\s+function\s+log', r'foldJournal',
                           r'SELF_FP_RE', r'CAP_FASTPATH', r'ЖЕЛЕЗОБЕТОННЫЙ'])
        rep += ['', '--- Фактические строки App.jsx ---']
        rep += grep(app, [r'async\s+function\s+send', r'searchOn', r'isSystemCommand', r'isSelfQ', r'web_search'])
        LOGS.mkdir(parents=True, exist_ok=True)
        DIAG.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        print('\nДиагностика: ' + str(DIAG))
        return 1

    todo = []
    for marker in ('// ----- SELF FAST-PATH', '// ЖЕЛЕЗОБЕТОННЫЙ FAST-PATH', '// === CAP_FASTPATH'):
        for _ in range(4):
            chat, info = cut_block(chat, marker)
            if info is None: break
            todo.append(marker.strip('/ =') + ': ' + info)
            if not info.startswith('удалено'): break
    chat = re.sub(r'[ \t]*// ----- CORE FAST-PATH:[^\n]*\n', '', chat)
    if 'text: finalText, changed, error: null' in chat:
        chat = chat.replace('text: finalText, changed, error: null',
                            "text: 'повтор одного провала: ' + failKey, changed, error: failKey", 1)
        todo.append('устранён ReferenceError: finalText')
    if 'SELF-PATH v2' not in chat:
        a = re.search(TOOLS_RE, chat)
        block = CHAT_BLOCK.replace('__REG__', REG_PATH).replace('__ASKS__', ASKS)
        chat = chat[:a.end()] + '\n' + block + chat[a.end():]
        todo.append('agentChat.js: перехват v2 по полному совпадению фразы')

    if 'function isSelfAsk(' not in app:
        helper = APP_HELPER.replace('__ASKS__', ASKS)
        h = re.search(r'function\s+isSystemCommand\s*\([^)]*\)\s*\{', app)
        e = match_brace(app, app.find('{', h.end() - 1)) if h else -1
        if e > 0:
            app = app[:e] + '\n' + helper + app[e:]
        else:
            k = "const CHATS_KEY = 'streamxr.chats';"
            app = app.replace(k, k + '\n' + helper, 1)
        todo.append('App.jsx: добавлен isSelfAsk')
    c = re.search(COND_RE, app)
    if c and 'isSelfAsk(content)' not in c.group(0):
        new_cond = 'if (searchOn && !' + c.group(1) + '(content) && !isSelfAsk(content))'
        app = app[:c.start()] + new_cond + app[c.end():]
        todo.append('App.jsx: веб-поиск не запускается на короткие вопросы о себе')

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('selfpath_v2_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CHAT, bdir / CHAT.name)
    shutil.copy2(APP, bdir / APP.name)
    CHAT.write_text(chat, encoding='utf-8')
    APP.write_text(app, encoding='utf-8')
    rep += ['', '--- Применено ---'] + ['  + ' + x for x in todo] + ['Копии: ' + str(bdir)]

    node = shutil.which('node')
    if node:
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / 'agentChat.mjs'
            shutil.copyfile(CHAT, cp)
            r = subprocess.run([node, '--check', str(cp)], capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
        if r.returncode != 0:
            shutil.copy2(bdir / CHAT.name, CHAT); shutil.copy2(bdir / APP.name, APP)
            rep += ['', 'Синтаксис agentChat.js сломан — ОТКАТ:', ((r.stdout or '') + (r.stderr or ''))[-1200:]]
            DIAG.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep)); return 1
        rep.append('node --check agentChat.js: ок (проверка синтаксиса, не сборка)')

    rep += ['', '--- Версии: файлы против установленного ---',
            '  tauri.conf.json: ' + ver(ROOT / 'frontend' / 'src-tauri' / 'tauri.conf.json'),
            '  frontend/package.json: ' + ver(ROOT / 'frontend' / 'package.json'),
            '  Cargo.toml: ' + ver(ROOT / 'frontend' / 'src-tauri' / 'Cargo.toml')]
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('  последний установщик: ' + (setups[-1].name if setups else 'нет'))
    try:
        for line in (ROOT / 'HANDOFF.md').read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('- Статус:'):
                rep.append('  HANDOFF ' + line.strip()); break
    except Exception:
        pass

    rep += ['', '--- verify_python.py: что блокирует установку ---']
    bad_files = []
    vp = ROOT / 'verify_python.py'
    if vp.exists():
        r = subprocess.run([sys.executable, 'verify_python.py'], cwd=str(ROOT), capture_output=True,
                           text=True, encoding='utf-8', errors='replace', timeout=600)
        e_lines, verdict = [], ''
        for line in ((r.stdout or '') + (r.stderr or '')).splitlines():
            s = line.strip()
            if s.startswith('E '):
                e_lines.append('  ' + s)
                m = re.match(r'E\s+([^\s:]+)', s)
                if m and m.group(1) not in bad_files: bad_files.append(m.group(1))
            if 'ВЕРДИКТ' in s: verdict = '  ' + s
        rep += (e_lines or ['  ошибок E нет']) + ([verdict] if verdict else [])
    else:
        rep.append('  verify_python.py не найден')

    rep += ['', '--- Дальше делаете вы ---',
            '  1) снять ошибки E выше;',
            '  2) git add -A; git commit -m "self-path v2";',
            '  3) python auto_builder.py — сборка и установка вручную;',
            '  4) сверить номер версии в окне с tauri.conf.json.',
            '', 'Проверка после установки:',
            '  «что ты умеешь?» / «кто ты» / «какая версия» — из реестра, без «Источники»;',
            '  «что ты умеешь делать в Unreal Engine для сцены?» — обычный ход модели.']
    if bad_files:
        rep += ['', 'Временные скрипты с ошибками E (в карантин, не удаляя):',
                '  New-Item -ItemType Directory -Force logs\quarantine | Out-Null',
                '  Move-Item ' + ', '.join(bad_files) + ' logs\quarantine\ -Force']
    DIAG.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(DIAG))
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)