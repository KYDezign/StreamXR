# -*- coding: utf-8 -*-
# Инвентаризация стилей: реальные классы JSX vs реальные селекторы CSS. Ничего не меняет.
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "frontend" / "src"
CSS = SRC / "App.css"
JSX = [p for p in SRC.glob("*.jsx")] + [p for p in SRC.glob("*.js")]

cls_used = Counter()
where = defaultdict(set)
snippets = []

def take(expr, fname, lineno, raw):
    lits = re.findall(r"'([^']*)'|\"([^\"]*)\"|`([^`]*)`", expr)
    for a, b, c in lits:
        s = a or b or c
        for tok in s.split():
            tok = tok.strip()
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_\-]*", tok):
                cls_used[tok] += 1
                where[tok].add(fname)
    snippets.append((fname, lineno, raw.strip()[:190]))

for p in JSX:
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.split("\n")
    for i, line in enumerate(lines):
        for m in re.finditer(r'className="([^"]*)"', line):
            take("'" + m.group(1) + "'", p.name, i + 1, line)
        for m in re.finditer(r"className=\{([\s\S]*?)\}", line):
            take(m.group(1), p.name, i + 1, line)
        for m in re.finditer(r'class="([^"]*)"', line):
            take("'" + m.group(1) + "'", p.name, i + 1, line)

css = CSS.read_text(encoding="utf-8-sig", errors="replace")
layers = []
for m in re.finditer(r"/\* === (.+?) === \*/", css):
    layers.append((m.group(1), m.start()))
sel_classes = Counter()
selectors = []
for m in re.finditer(r"([^{}@/][^{}]*?)\{", css):
    sel = m.group(1).strip().replace("\n", " ")
    if not sel or sel.startswith("/*"):
        continue
    selectors.append(sel)
    for c in re.findall(r"\.([A-Za-z][A-Za-z0-9_\-]*)", sel):
        sel_classes[c] += 1

used = set(cls_used)
defined = set(sel_classes)
dead = sorted(c for c in defined if c not in used)
naked = sorted(c for c in used if c not in defined)

report = []
report.append("# Инвентаризация стилей StreamXR\n")
report.append("## Слои в App.css (порядок = приоритет при равной специфичности)\n")
for name, pos in layers:
    report.append("- " + name + "  (символ " + str(pos) + ")")
report.append("\n## Классы, которые реально ставит JSX (топ-120)\n")
for c, n in cls_used.most_common(120):
    report.append("- `" + c + "` ×" + str(n) + "  [" + ", ".join(sorted(where[c])) + "]  styles:" + str(sel_classes.get(c, 0)))
report.append("\n## Классы JSX БЕЗ правил в CSS (голые — причина плоского вида)\n")
report.append(", ".join("`" + c + "`" for c in naked) or "—")
report.append("\n## Селекторы CSS, которых НЕТ в JSX (мёртвые правила, в т.ч. прошлые темы)\n")
report.append(", ".join("`" + c + "`" for c in dead) or "—")
report.append("\n## Все селекторы App.css\n")
for s in selectors:
    report.append("- " + s)
report.append("\n## Строки JSX с className\n")
for f, n, s in snippets:
    report.append("- " + f + ":" + str(n) + "  " + s)
(ROOT / "style_audit.md").write_text("\n".join(report), encoding="utf-8")

print("=" * 78)
print("СЛОИ App.css (последний выигрывает при равной специфичности)")
print("=" * 78)
for name, pos in layers:
    print("  " + name)

print("\n" + "=" * 78)
print("ТОП-60 РЕАЛЬНЫХ КЛАССОВ JSX  (класс ×кол-во | правил в CSS)")
print("=" * 78)
for c, n in cls_used.most_common(60):
    print("  %-26s ×%-4d правил:%d" % (c, n, sel_classes.get(c, 0)))

print("\n" + "=" * 78)
print("КЛАССЫ JSX БЕЗ СТИЛЕЙ (голые)")
print("=" * 78)
print("  " + (", ".join(naked[:70]) or "нет"))

print("\n" + "=" * 78)
print("МЁРТВЫЕ СЕЛЕКТОРЫ CSS (нет такого класса в JSX) — сюда попали прошлые темы")
print("=" * 78)
print("  " + (", ".join(dead[:90]) or "нет"))

KEY = ["Разработка", "Презентация", "Монтаж", "Ядро и среда", "Вкладки ядра",
       "sc-card", "sc-tab", "sc-tags", "sc-switch", "sx-chip", "pp-tab",
       "className=\"msg", "cat-head", "active", "on'", "sw "]
print("\n" + "=" * 78)
print("КЛЮЧЕВЫЕ СТРОКИ JSX (шапка / сайдбар / ядро / вкладки / чат)")
print("=" * 78)
shown = 0
for f, n, s in snippets:
    if any(k in s for k in KEY):
        print("  " + f + ":" + str(n) + "  " + s)
        shown += 1
        if shown >= 55:
            print("  … остальное в style_audit.md")
            break

print("\nПолный отчёт: " + str(ROOT / "style_audit.md"))
print("Пришлите: этот вывод + скриншот открытого «Ядра СТРИМ» в приложении.")