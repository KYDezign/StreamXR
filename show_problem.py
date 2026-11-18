# -*- coding: utf-8 -*-
# Read-only диагностика: ПОЧЕМУ кожа не видна в приложении. Ничего не меняет.
# Проверяет: (1) попал ли мой CSS в СОБРАННЫЙ dist, (2) какие css вообще импортируются,
# (3) где и какие правила для ключевых классов (конфликты/порядок), (4) точный JSX с тегами.
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "frontend" / "src"
DIST = ROOT / "frontend" / "dist"
out = []
def P(s=""):
    out.append(s)
    print(s)

P("=" * 84)
P("ПРОВЕРКА 1: ПОПАЛ ЛИ CSS В СОБРАННОЕ ПРИЛОЖЕНИЕ (dist/assets/*.css)")
P("=" * 84)
MARKERS = ["SX STREAM SKIN v2", "--sx-grad", "sxSkinRise", ".sc-switch:has", ".sc-tags em:nth-child(1)"]
dist_css = sorted(DIST.rglob("*.css")) if DIST.exists() else []
if not dist_css:
    P("  ✗ ПРОБЛЕМА: папка dist пуста или нет css — приложение собрано из другого места.")
else:
    for f in dist_css:
        txt = f.read_text(encoding="utf-8", errors="replace")
        P("  файл: " + f.name + "  (" + str(len(txt)) + " симв.)")
        for m in MARKERS:
            P("    " + ("✓" if m in txt else "✗ НЕТ В СБОРКЕ") + "  " + m)
        if "SX STREAM SKIN v2" not in txt:
            P("  ⇒ ПРОБЛЕМА №1: свежая кожа НЕ попала в собранный css.")
            P("    Значит приложение, которое ты открываешь, собрано НЕ из этого App.css,")
            P("    либо dist устарел, либо css бандлится из другого файла.")

P()
P("=" * 84)
P("ПРОВЕРКА 2: КАКИЕ CSS ФАЙЛЫ ЕСТЬ И КТО ИХ ИМПОРТИРУЕТ")
P("=" * 84)
css_files = sorted(SRC.rglob("*.css"))
for f in css_files:
    P("  css: " + str(f.relative_to(ROOT)))
importers = {}
for p in sorted(set(list(SRC.rglob("*.jsx")) + list(SRC.rglob("*.js")))):
    txt = p.read_text(encoding="utf-8-sig", errors="replace")
    for m in re.finditer(r"""import\s+['"]([^'"]+\.css)['"]""", txt):
        importers.setdefault(m.group(1), []).append(p.name)
for css_rel, who in sorted(importers.items()):
    P("  импорт '" + css_rel + "' ← " + ", ".join(who))
if not importers:
    P("  ✗ ПРОБЛЕМА №2: ни один css не импортируется из jsx/js!")
app_css_imported = any("App.css" in k for k in importers)
P("  App.css импортируется: " + ("ДА" if app_css_imported else "НЕТ ← ПРОБЛЕМА №2"))

P()
P("=" * 84)
P("ПРОВЕРКА 3: ГДЕ КАКИЕ ПРАВИЛА ДЛЯ КЛЮЧЕВЫХ КЛАССОВ (файл:строка + селектор)")
P("=" * 84)
KEY = [".msg", ".item", ".cat-head", ".sc-card", ".sc-switch", ".sc-tags", ".sx-chips",
       ".active", ".sc-tab", ".pp-tab", ".sx-badge", ".note", ".section", ".row"]
for f in css_files:
    lines = f.read_text(encoding="utf-8-sig", errors="replace").split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("/*") or "{" not in s:
            continue
        sel = s.split("{")[0].strip()
        for k in KEY:
            if re.search(re.escape(k) + r"(\b|[.:,\s])", sel) or sel.startswith(k):
                P("  " + f.name + ":" + str(i + 1) + "  " + sel[:110])
                break

P()
P("=" * 84)
P("ПРОВЕРКА 4: ТОЧНЫЙ JSX С ТЕГАМИ (шапка, сайдбар, чат, композер)")
P("=" * 84)
app = (SRC / "App.jsx").read_text(encoding="utf-8-sig", errors="replace")
lines = app.split("\n")
def show(anchor_rx, before, after, label):
    for i, l in enumerate(lines):
        if re.search(anchor_rx, l):
            P("--- " + label + " (строка " + str(i + 1) + ") ---")
            for k in range(max(0, i - before), min(len(lines), i + after)):
                P("  " + str(k + 1) + ": " + lines[k])
            P()
            return True
    P("--- " + label + ": НЕ НАЙДЕНО ---\n")
    return False

show(r"modeId === |modeId===", 4, 6, "КНОПКИ РЕЖИМОВ (какой тег и класс)")
show(r"cat-head", 2, 6, "ЗАГОЛОВОК КАТЕГОРИИ САЙДБАРА")
show(r"className=\{`item ", 3, 5, "ПУНКТ САЙДБАРА (тег и класс)")
show(r"role === 'user'|role==='user'|m\.role|t\.role", 6, 14, "РЕНДЕР СООБЩЕНИЯ ЧАТА (тег и класс)")
show(r"Опишите задачу", 6, 6, "КОМПОЗЕР ЧАТА")
show(r"className=\"msg|className=\{'msg|className=\{`msg", 3, 5, "КЛАСС СООБЩЕНИЯ")

P()
P("=" * 84)
P("ПРОВЕРКА 5: НЕ ПЕРЕЗАПИСЫВАЕТ ЛИ СБОРКА МОИ ФАЙЛЫ")
P("=" * 84)
ab = (ROOT / "auto_builder.py").read_text(encoding="utf-8-sig", errors="replace")
for pat in ["App.css", "App.jsx", "write_text", "shutil.copy", "template", "TEMPLATE"]:
    hits = [i + 1 for i, l in enumerate(ab.split("\n")) if pat in l]
    if hits:
        P("  auto_builder.py упоминает '" + pat + "' на строках: " + ", ".join(map(str, hits[:8])))
tpl = list(ROOT.rglob("*template*")) + list(ROOT.rglob("*baseline*"))
if tpl:
    P("  ✗ ВОЗМОЖНАЯ ПРОБЛЕМА №3: найдены шаблоны/базлайны: " + ", ".join(str(t.relative_to(ROOT)) for t in tpl[:10]))
    P("    Если сборщик копирует их поверх src — мои правки стираются при каждой сборке.")

(ROOT / "style_problem.md").write_text("\n".join(out), encoding="utf-8")
P()
P("Полный отчёт: " + str(ROOT / "style_problem.md"))
P("Пришли ВЕСЬ вывод этого скрипта — по нему я назову точную причину и дам одну правку.")