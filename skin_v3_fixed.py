# -*- coding: utf-8 -*-
# Кожа v3: самодостаточные токены --sk-* (литеральные hex), градиенты не зависят от чужих слоёв.
# Убирает штамп skin2 и битый слой v2, пересобирает, ставит с UAC, проверяет.
import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ARGS = argparse.ArgumentParser()
ARGS.add_argument("--css-only", action="store_true", help="записать стили и проверить vite build, без установщика")
ARGS = ARGS.parse_args()
ROOT = Path(__file__).resolve().parent
CSS = ROOT / "frontend" / "src" / "App.css"
DIST = ROOT / "frontend" / "dist"
REL = ROOT / "release"

SK = {
 "teal": "#14b8a6", "cyan": "#22d3ee", "blue": "#3b82f6", "amber": "#f59e0b",
 "magenta": "#d946ef", "acid": "#a3e635", "ok": "#34d399", "warn": "#fbbf24",
 "danger": "#f87171", "info": "#60a5fa",
 "ink": "#080b10", "bg": "#0b1016", "surface": "#111a24", "surface2": "#16212f",
 "overlay": "#1a2635", "line": "#223144", "line2": "#2d4059",
 "text": "#e9eff6", "muted": "#94a3b8", "dim": "#61708a",
 "r": "15px", "rs": "10px",
}
SK["grad"] = "linear-gradient(118deg,%s,%s 46%%,%s)" % (SK["teal"], SK["cyan"], SK["blue"])
SK["hot"] = "linear-gradient(118deg,%s,%s)" % (SK["magenta"], SK["amber"])
SK["shadow"] = "0 22px 60px -22px rgba(0,0,0,.85)"

SKIN = """
/* === SX STREAM SKIN v3 === */
:root{
__TOK__
}
html,body{background:var(--sk-bg);color:var(--sk-text)}
body::before{content:"";position:fixed;inset:-25%;z-index:0;pointer-events:none;
  background:
   radial-gradient(36% 30% at 16% 10%,rgba(20,184,166,.20),transparent 70%),
   radial-gradient(32% 26% at 84% 6%,rgba(59,130,246,.17),transparent 70%),
   radial-gradient(28% 24% at 70% 90%,rgba(217,70,239,.13),transparent 70%),
   radial-gradient(22% 20% at 6% 84%,rgba(163,230,53,.09),transparent 70%);
  animation:skDrift 30s ease-in-out infinite alternate}
body::after{content:"";position:fixed;inset:0;z-index:0;pointer-events:none;opacity:.05;mix-blend-mode:overlay;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E")}
#root{position:relative;z-index:1;background:transparent}
@keyframes skDrift{from{transform:translate3d(-2%,-1%,0) scale(1)}to{transform:translate3d(2%,2%,0) scale(1.07)}}
@keyframes skRise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
@keyframes skPulse{0%,100%{transform:scale(1)}50%{transform:scale(1.35)}}
::-webkit-scrollbar,.sx-scroll::-webkit-scrollbar,.sc-scroll::-webkit-scrollbar{width:11px;height:11px}
::-webkit-scrollbar-track,.sx-scroll::-webkit-scrollbar-track,.sc-scroll::-webkit-scrollbar-track{background:var(--sk-surface)}
::-webkit-scrollbar-thumb,.sx-scroll::-webkit-scrollbar-thumb,.sc-scroll::-webkit-scrollbar-thumb{background:linear-gradient(var(--sk-teal),var(--sk-blue));border-radius:9px;border:2px solid var(--sk-surface)}
*{scrollbar-width:thin;scrollbar-color:var(--sk-teal) var(--sk-surface)}
:focus-visible{outline:2px solid var(--sk-cyan);outline-offset:2px;border-radius:7px}

.sx-wrap{position:relative;color:var(--sk-text)}
.sx-chips{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.pp{position:relative}
.pp-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:2px}
.pulse-dot{width:10px;height:10px;border-radius:50%;flex:none;background:var(--sk-grad);box-shadow:0 0 15px var(--sk-cyan);animation:skPulse 2.4s infinite}
.sx-orb{width:9px;height:9px;border-radius:50%;flex:none;background:var(--sk-dim);display:inline-block}
.sx-orb.on{background:var(--sk-ok);box-shadow:0 0 10px var(--sk-ok)}

.section,.sc-card,.sx-card,.sx-panel{background:linear-gradient(158deg,var(--sk-surface2),var(--sk-surface))!important;border:1px solid var(--sk-line)!important;border-radius:var(--sk-r)!important}
.sc-card,.sx-card{box-shadow:0 12px 34px -26px rgba(0,0,0,.85);animation:skRise .4s backwards;transition:transform .2s,border-color .2s,box-shadow .2s}
.sc-card:hover,.sx-card:hover{border-color:var(--sk-line2)!important;transform:translateY(-3px);box-shadow:var(--sk-shadow)}
.sc-card.off{opacity:.5}
.sx-card.active{border-color:rgba(34,211,238,.5)!important;box-shadow:0 0 0 1px rgba(34,211,238,.25),var(--sk-shadow)}
.sc-card-top{display:flex;align-items:center;gap:8px}
.sc-card-top b{font-size:14.5px;font-weight:800;color:var(--sk-text);flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sc-card-actions{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin-top:auto;padding-top:4px}
.sc-card p,.sc-hint,.muted,.hint{color:var(--sk-muted)}
.sc-card ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--sk-muted)}
.sc-card ul li::before{content:"▸ ";color:var(--sk-teal)}
.sc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(292px,1fr));gap:14px}
.sc-bar{display:flex;gap:9px;align-items:center;flex-wrap:wrap;margin-bottom:14px}
.section h2{font-size:17px;font-weight:800;color:var(--sk-text)}
h2.sub,.sub{font:800 11px/1 inherit;letter-spacing:.13em;text-transform:uppercase;color:var(--sk-dim)}

.sc-btn,.sx-btn{display:inline-flex;align-items:center;gap:7px;padding:7px 13px;border-radius:11px;border:1px solid var(--sk-line2);background:var(--sk-surface2);color:var(--sk-text);font-size:13px;font-weight:700;transition:.18s;white-space:nowrap}
.sc-btn:hover,.sx-btn:hover{border-color:var(--sk-teal);color:var(--sk-cyan);transform:translateY(-1px)}
.sc-btn.tiny,.sx-btn.tiny{padding:4px 10px;font-size:12px;border-radius:9px}
.sc-btn.ghost,.sx-btn.ghost,button.ghost{background:transparent;border-color:var(--sk-line);color:var(--sk-muted)}
.sc-btn.ghost:hover,.sx-btn.ghost:hover,button.ghost:hover{color:var(--sk-cyan);border-color:var(--sk-teal)}
.sc-btn.accent,.sx-btn.accent{background:var(--sk-grad)!important;border:none!important;color:#04121a!important;box-shadow:0 5px 20px rgba(20,184,166,.38)}
.sc-btn.danger,.sx-btn.danger{border-color:rgba(248,113,113,.5);color:var(--sk-danger)}
.sc-btn:disabled,.sx-btn:disabled{opacity:.45;cursor:not-allowed;transform:none}
button.active:not(.item):not(.sc-tab):not(.pp-tab):not(.sx-chip):not(.sc-btn):not(.sx-btn){background:var(--sk-grad)!important;border:none!important;color:#04121a!important;font-weight:800;border-radius:999px;box-shadow:0 2px 16px rgba(20,184,166,.45)}
.sc-input,.sx-sel,input[type=text],input[type=search],select,textarea{background:var(--sk-surface)!important;border:1px solid var(--sk-line)!important;border-radius:var(--sk-rs)!important;color:var(--sk-text)!important;padding:6px 10px}
.sc-input:focus,.sx-sel:focus,select:focus,input:focus,textarea:focus{border-color:var(--sk-teal)!important;box-shadow:0 0 0 3px rgba(20,184,166,.2)!important;outline:none}

.cat{margin-bottom:6px}
.cat-head{font:800 10.5px/1 inherit;letter-spacing:.15em;text-transform:uppercase;color:var(--sk-dim);margin:15px 8px 6px;display:flex;align-items:center;gap:8px}
.item{display:flex;align-items:center;gap:9px;width:100%;text-align:left;padding:8px 10px;border-radius:11px;color:var(--sk-muted);font-size:13.5px;border:1px solid transparent;transition:.16s}
.item:hover{background:var(--sk-surface);color:var(--sk-text)}
.item.active{background:linear-gradient(90deg,rgba(20,184,166,.24),rgba(59,130,246,.12))!important;border-color:rgba(20,184,166,.5)!important;color:var(--sk-text)!important;font-weight:700}
.sx-navsub{padding-left:26px;font-size:12.5px}

.sx-badge,.agent-badge{display:inline-flex;align-items:center;gap:7px;border-radius:999px;border:1px solid var(--sk-line);background:var(--sk-surface);color:var(--sk-muted);font-size:12px;padding:5px 12px}
.sx-badge b,.agent-badge b{color:var(--sk-cyan);font-weight:700}
.sc-pill{border-radius:999px;border:1px solid var(--sk-line2);background:var(--sk-surface);color:var(--sk-muted);font:700 10.5px/1 ui-monospace,Consolas,monospace;padding:4px 8px}
.sc-pill.local{color:var(--sk-amber);border-color:rgba(245,158,11,.42);background:rgba(245,158,11,.1)}
.sc-pill.cloud{color:var(--sk-info);border-color:rgba(96,165,250,.42);background:rgba(96,165,250,.1)}
.sc-pill.work{background:var(--sk-grad)!important;border-color:transparent!important;color:#04121a!important}
.sc-pill.pull{color:var(--sk-amber)!important;border-color:rgba(245,158,11,.4)!important;background:rgba(245,158,11,.1)!important}

.sc-tabs,.pp-tabs{display:flex;gap:4px;border-bottom:1px solid var(--sk-line);margin-bottom:14px;overflow-x:auto}
.sc-tab,.pp-tab{display:inline-flex;align-items:center;gap:7px;padding:9px 15px;color:var(--sk-muted);font-size:13.5px;font-weight:700;position:relative;white-space:nowrap;background:none;border:none;transition:.16s}
.sc-tab:hover,.pp-tab:hover{color:var(--sk-text)}
.sc-tab.on,.pp-tab.on{color:var(--sk-cyan)}
.sc-tab.on::after,.pp-tab.on::after{content:"";position:absolute;left:9px;right:9px;bottom:-1px;height:2.5px;border-radius:2px;background:var(--sk-grad);box-shadow:0 0 11px var(--sk-teal)}
.sc-tab-n{font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--sk-dim);background:var(--sk-surface2);border-radius:6px;padding:3px 6px}
.sc-tab.on .sc-tab-n{color:var(--sk-teal)}
.sc-tab-new{font:800 10px/1 ui-monospace,Consolas,monospace;color:#04121a;background:var(--sk-acid);border-radius:999px;padding:3px 6px;box-shadow:0 0 10px rgba(163,230,53,.5)}
.pp-src{border-radius:999px;border:1px solid rgba(163,230,53,.4);color:var(--sk-acid);background:rgba(163,230,53,.08);font:700 10.5px/1 ui-monospace,Consolas,monospace;padding:4px 9px}
.pp-sec{display:flex;flex-direction:column;gap:9px}

.sx-chip{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;border:1px solid var(--sk-line);background:var(--sk-surface);font-size:12px;color:var(--sk-muted);transition:.16s}
.sx-chip:hover{color:var(--sk-text);border-color:var(--sk-line2)}
.sx-chip.on{background:rgba(34,211,238,.16)!important;border-color:var(--sk-cyan)!important;color:var(--sk-cyan)!important;font-weight:700}
.sx-chip.have{border-color:rgba(52,211,153,.45);color:var(--sk-ok)}
.sx-chip-name{font-weight:700}
.sx-chip-tag{font:700 9.5px/1 ui-monospace,Consolas,monospace;color:var(--sk-dim)}
.sx-chip.have .sx-chip-tag{color:var(--sk-ok)}
.sx-chip-note{font-size:11px;color:var(--sk-dim)}
.sx-chip:disabled{opacity:.45}

.sc-tags{display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.sc-tags em{font:700 10.5px/1 ui-monospace,Consolas,monospace;font-style:normal;padding:3.5px 7px;border-radius:7px;border:1px solid var(--sk-line2);color:var(--sk-muted);background:var(--sk-surface)}
.sc-tags em:nth-child(1){color:var(--sk-cyan);border-color:rgba(34,211,238,.42);background:rgba(34,211,238,.09)}
.sc-tags em:nth-child(2){color:var(--sk-acid);border-color:rgba(163,230,53,.38);background:rgba(163,230,53,.08)}
.sc-tags em:nth-child(3){color:var(--sk-info);border-color:rgba(96,165,250,.42);background:rgba(96,165,250,.09)}
.sc-tags em:nth-child(n+4){color:var(--sk-magenta);border-color:rgba(217,70,239,.42);background:rgba(217,70,239,.09)}
.sc-tags em.conn{color:var(--sk-magenta)!important;border-color:rgba(217,70,239,.42)!important;background:rgba(217,70,239,.09)!important}
.tag{font:700 10.5px/1 ui-monospace,Consolas,monospace;font-style:normal;padding:3.5px 7px;border-radius:7px;border:1px solid var(--sk-line2);color:var(--sk-muted);background:var(--sk-surface)}
.tag.t-id{color:var(--sk-cyan)!important;border-color:rgba(34,211,238,.42)!important;background:rgba(34,211,238,.09)!important}
.tag.t-zone{color:var(--sk-acid)!important;border-color:rgba(163,230,53,.38)!important;background:rgba(163,230,53,.08)!important}
.tag.t-cloud{color:var(--sk-info)!important;border-color:rgba(96,165,250,.42)!important;background:rgba(96,165,250,.09)!important}
.tag.t-local{color:var(--sk-amber)!important;border-color:rgba(245,158,11,.42)!important;background:rgba(245,158,11,.09)!important}
.tag.t-conn{color:var(--sk-magenta)!important;border-color:rgba(217,70,239,.42)!important;background:rgba(217,70,239,.09)!important}

.sc-switch{position:relative;display:inline-block;width:38px;height:21px;flex:none;border-radius:999px;background:var(--sk-line);border:1px solid var(--sk-line2);cursor:pointer;transition:.22s}
.sc-switch input{position:absolute;opacity:0;width:0;height:0;margin:0}
.sc-switch span{position:absolute;top:2px;left:2px;width:15px;height:15px;border-radius:50%;background:var(--sk-dim);transition:.22s cubic-bezier(.5,1.6,.4,1)}
.sc-switch:has(input:checked){background:linear-gradient(90deg,var(--sk-teal),var(--sk-cyan));border-color:transparent;box-shadow:0 0 13px rgba(20,184,166,.5)}
.sc-switch:has(input:checked) span{left:19px;background:#04121a}
.toggle{border-radius:999px;border:1px solid var(--sk-line2);background:var(--sk-surface);color:var(--sk-muted);font-weight:700;transition:.2s}
.toggle.on{background:linear-gradient(90deg,var(--sk-teal),var(--sk-cyan))!important;border-color:transparent!important;color:#04121a!important;box-shadow:0 0 13px rgba(20,184,166,.45)}

.sx-stat{display:flex;flex-direction:column;gap:3px;padding:11px 13px;border-radius:13px;border:1px solid var(--sk-line);border-left:3px solid var(--sk-line2);background:var(--sk-surface)}
.sx-stat b{font-size:20px;font-weight:800;color:var(--sk-text);line-height:1.1}
.sx-stat span{font-size:11.5px;color:var(--sk-muted)}
.sx-stat.ok{border-left-color:var(--sk-ok)} .sx-stat.ok b{color:var(--sk-ok)}
.sx-stat.bad{border-left-color:var(--sk-danger)} .sx-stat.bad b{color:var(--sk-danger)}
.sx-stat.amb{border-left-color:var(--sk-amber)} .sx-stat.amb b{color:var(--sk-amber)}
.sx-panel{padding:16px}
.sx-panel h4{font-size:13px;font-weight:800;margin-bottom:10px;color:var(--sk-text)}
.sx-lvl{font:900 34px/1 inherit;background:var(--sk-grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.sx-meter,.bl-meter{height:10px;border-radius:999px;background:var(--sk-surface2);border:1px solid var(--sk-line);overflow:hidden}
.sx-meter i,.bl-meter i{display:block;height:100%;background:var(--sk-grad);box-shadow:0 0 13px var(--sk-teal);transition:width .6s}
.sx-pre{font:12px/1.6 ui-monospace,Consolas,monospace;background:var(--sk-ink);border:1px solid var(--sk-line);border-radius:10px;color:var(--sk-cyan);padding:10px 12px;overflow-x:auto}

.bl-panel{display:flex;flex-direction:column;gap:9px}
.bl-sync{display:flex;align-items:center;gap:7px;font-size:11.5px;color:var(--sk-muted)}
.bl-dot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--sk-dim)}
.bl-dot.ok{background:var(--sk-ok);box-shadow:0 0 9px var(--sk-ok)}
.bl-sync-text{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:700 10.5px/1.4 ui-monospace,Consolas,monospace}
.bl-sum{font-size:12px;color:var(--sk-muted)}
.bl-sum b{color:var(--sk-text)} .bl-sum b.ok{color:var(--sk-ok)} .bl-sum b.w{color:var(--sk-warn)} .bl-sum b.t{color:var(--sk-dim)}
.bl-group{border:1px solid var(--sk-line);border-radius:13px;background:var(--sk-surface);overflow:hidden}
.bl-group.doing{border-left:3px solid var(--sk-warn)}
.bl-group.todo{border-left:3px solid var(--sk-line2)}
.bl-group.done{border-left:3px solid var(--sk-ok)}
.bl-ghead{display:flex;align-items:center;gap:8px;width:100%;padding:9px 12px;font-size:13px;font-weight:800;color:var(--sk-text);text-align:left;background:none;border:none}
.bl-ghead:hover{background:var(--sk-surface2)}
.bl-ghead b{margin-left:auto;font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--sk-dim);background:var(--sk-surface2);border-radius:6px;padding:3px 7px}
.bl-list{list-style:none;margin:0;padding:2px 10px 10px;display:flex;flex-direction:column;gap:4px}
.bl-row{display:flex;align-items:baseline;gap:8px;padding:6px 3px;border-top:1px dashed var(--sk-line);font-size:12.5px;color:var(--sk-muted)}
.bl-pri{font:800 9.5px/1 ui-monospace,Consolas,monospace;font-style:normal;border-radius:6px;padding:3px 6px;flex:none;color:var(--sk-dim);background:var(--sk-surface2)}
.pri-p0 .bl-pri{color:var(--sk-magenta);background:rgba(217,70,239,.15)}
.pri-p1 .bl-pri{color:var(--sk-danger);background:rgba(248,113,113,.14)}
.pri-p2 .bl-pri{color:var(--sk-warn);background:rgba(251,191,36,.14)}
.pri-p3 .bl-pri{color:var(--sk-info);background:rgba(96,165,250,.14)}
.bl-id{font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--sk-cyan);flex:none}
.bl-title{flex:1;min-width:0}
.bl-empty{padding:6px 3px;font-size:11.5px;color:var(--sk-dim)}
.bl-create{align-self:flex-start;padding:8px 14px;border-radius:11px;border:1px solid var(--sk-teal);background:rgba(20,184,166,.12);color:var(--sk-cyan);font-weight:700}
.bl-create:hover{background:rgba(20,184,166,.2)}

.conn-head{display:flex;align-items:center;gap:10px;margin:16px 0 8px;font-size:13px;font-weight:800;color:var(--sk-text)}
.conn-row{display:flex;align-items:center;gap:12px;background:var(--sk-surface);border:1px solid var(--sk-line);border-radius:13px;padding:11px 14px;transition:.16s}
.conn-row:hover{border-color:var(--sk-line2)}
.conn{font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--sk-magenta);border:1px solid rgba(217,70,239,.42);background:rgba(217,70,239,.09);border-radius:7px;padding:3.5px 7px}

.note{border-radius:12px;border:1px solid var(--sk-line);border-left:3px solid var(--sk-teal);background:var(--sk-surface);color:var(--sk-muted);padding:9px 13px;font-size:12.5px}
.note.ok{border-left-color:var(--sk-ok)} .note.warn{border-left-color:var(--sk-warn)} .note.bad,.note.danger{border-left-color:var(--sk-danger)}
.rate{background:none;border:none;color:var(--sk-dim);padding:2px 5px;border-radius:6px;transition:.15s}
.rate:hover{color:var(--sk-warn);background:var(--sk-surface)}
.empty{padding:38px 20px;text-align:center;border:1px dashed var(--sk-line2);border-radius:var(--sk-r);color:var(--sk-dim);font-size:13.5px}
.row{display:flex;gap:9px;align-items:center;flex-wrap:wrap}

.msg{border-radius:var(--sk-r)!important;border:1px solid var(--sk-line)!important;background:linear-gradient(158deg,var(--sk-surface2),var(--sk-surface))!important;color:var(--sk-text)!important;box-shadow:0 12px 34px -26px rgba(0,0,0,.85);opacity:1!important}
.msg.system{background:rgba(20,184,166,.07)!important;border:1px solid rgba(20,184,166,.28)!important;border-left:3px solid var(--sk-teal)!important;color:var(--sk-muted)!important}
.msg.danger{border-left:3px solid var(--sk-danger)!important}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
/* === /SX STREAM SKIN v3 === */
""".replace("__TOK__", "\n".join("  --sk-%s:%s;" % (k, v) for k, v in SK.items()))

SKIN = re.sub(r"font:(\d+) ([\d.]+)px/1 inherit", r"font-weight:\1;font-size:\2px;line-height:1", SKIN)

css = CSS.read_text(encoding="utf-8-sig")
bak = ROOT / "logs" / ("skin_v3_backup_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
bak.mkdir(parents=True, exist_ok=True)
shutil.copy2(CSS, bak / CSS.name)
for layer in ["SX BUILD STAMP v2", "SX STREAM SKIN v2"]:
    css = re.sub(r"\n/\* === " + re.escape(layer) + r" === \*/.*?/\* === /" + re.escape(layer) + r" === \*/\n", "\n", css, flags=re.S)
css = re.sub(r"\n/\* === SX STREAM SKIN v3 === \*/.*?/\* === /SX STREAM SKIN v3 === \*/\n", "\n", css, flags=re.S)
css = css.rstrip() + "\n" + SKIN
CSS.write_text(css, encoding="utf-8")
print("Кожа v3 записана (самодостаточные --sk-*, штамп skin2 убран).")

npm = shutil.which("npm")
if not npm:
    shutil.copy2(bak / CSS.name, CSS)
    print("npm не найден в PATH. Стили возвращены.")
    sys.exit(1)
b = subprocess.run([npm, "run", "build"], cwd=str(ROOT / "frontend"), capture_output=True, encoding="utf-8", errors="replace")
print("npm run build: код " + str(b.returncode))
if b.returncode != 0:
    print((b.stdout or "") + (b.stderr or ""))
    shutil.copy2(bak / CSS.name, CSS)
    print("Сборка не прошла, App.css возвращён из " + str(bak))
    sys.exit(1)
dist_css = sorted(DIST.rglob("*.css"))
okmark = any("--sk-grad" in f.read_text(encoding="utf-8", errors="replace") for f in dist_css)
print("Токен --sk-grad в dist css: " + ("ДА" if okmark else "НЕТ"))

if ARGS.css_only:
    print("Готово: стили записаны, vite build прошёл. Копия App.css: " + str(bak))
    sys.exit(0)

subprocess.run(["taskkill", "/IM", "streamxr.exe", "/F"], capture_output=True)
time.sleep(1)
env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"; env["PYTHONUTF8"] = "1"
p = subprocess.Popen([sys.executable, "auto_builder.py"], cwd=str(ROOT), stdin=subprocess.PIPE,
                     text=True, encoding="utf-8", errors="replace", env=env)
p.communicate(input="да\ny\nyes\n\n\n")
if p.returncode != 0:
    sys.exit(p.returncode)

setups = sorted(REL.glob("*setup.exe"), key=lambda f: f.stat().st_mtime)
if not setups:
    print("Установщик в release не найден.")
    sys.exit(1)
setup = setups[-1]
print("\nУстановщик: " + str(setup))
import ctypes
ctypes.windll.shell32.ShellExecuteW(None, "runas", str(setup), "", str(setup.parent), 1)
input("\n>>> Пройди установку и нажми Enter <<<")

def mt(x):
    return x.stat().st_mtime if x.exists() else 0
css_t = max((mt(f) for f in dist_css), default=0)
for c in [Path("C:/Program Files/StreamXR/streamxr.exe"), Path(os.environ.get("LOCALAPPDATA", "") or ".") / "StreamXR" / "streamxr.exe"]:
    t = mt(c)
    if t:
        print("  " + str(c) + "  exe=" + datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S") + " css=" + datetime.datetime.fromtimestamp(css_t).strftime("%H:%M:%S") + ("  СВЕЖИЙ" if t >= css_t - 10 else "  СТАРЫЙ"))
print("\nОткрой StreamXR: активный режим и пункт сайдбара — градиентные пилюли с читаемым тёмным текстом,")
print("свитчи и вкладки светятся, теги цветные, штампа skin2 больше нет.")