# -*- coding: utf-8 -*-
# Пишет, проверяет синтаксис (node --check) и открывает концепт StreamXR «Ядро СТРИМ».
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "StreamXR_concept.html"

HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>StreamXR — Ядро СТРИМ · концепт</title>
<style>
:root{
  --ink:#080b10; --bg:#0b1016; --surface:#111a24; --surface2:#16212f; --overlay:#1a2635; --scrim:rgba(5,8,12,.72);
  --line:#223144; --line2:#2d4059;
  --teal:#14b8a6; --cyan:#22d3ee; --blue:#3b82f6; --amber:#f59e0b; --magenta:#d946ef; --acid:#a3e635;
  --ok:#34d399; --warn:#fbbf24; --danger:#f87171; --info:#60a5fa;
  --text:#e9eff6; --muted:#94a3b8; --dim:#61708a;
  --r:15px; --rs:10px; --shadow:0 22px 60px -22px rgba(0,0,0,.85);
  --grad:linear-gradient(118deg,var(--teal),var(--cyan) 46%,var(--blue));
  --hot:linear-gradient(118deg,var(--magenta),var(--amber));
  font-size:15px;
}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%}
body{background:var(--bg);color:var(--text);font:400 15px/1.55 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif;overflow:hidden}
body::before{content:"";position:fixed;inset:-25%;z-index:0;pointer-events:none;
  background:
   radial-gradient(36% 30% at 16% 10%,rgba(20,184,166,.20),transparent 70%),
   radial-gradient(32% 26% at 84% 6%,rgba(59,130,246,.17),transparent 70%),
   radial-gradient(28% 24% at 70% 90%,rgba(217,70,239,.13),transparent 70%),
   radial-gradient(22% 20% at 6% 84%,rgba(163,230,53,.09),transparent 70%);
  animation:drift 30s ease-in-out infinite alternate}
body::after{content:"";position:fixed;inset:0;z-index:0;pointer-events:none;opacity:.055;mix-blend-mode:overlay;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E")}
@keyframes drift{from{transform:translate3d(-2%,-1%,0) scale(1)}to{transform:translate3d(2%,2%,0) scale(1.07)}}
::-webkit-scrollbar{width:11px;height:11px}
::-webkit-scrollbar-track{background:var(--surface)}
::-webkit-scrollbar-thumb{background:linear-gradient(var(--teal),var(--blue));border-radius:9px;border:2px solid var(--surface)}
::-webkit-scrollbar-thumb:hover{background:linear-gradient(var(--cyan),var(--magenta))}
*{scrollbar-width:thin;scrollbar-color:var(--teal) var(--surface)}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer;background:none;border:none}
:focus-visible{outline:2px solid var(--cyan);outline-offset:2px;border-radius:7px}
.app{position:relative;z-index:1;display:grid;grid-template-columns:256px 1fr;grid-template-rows:60px 1fr;height:100vh}
.top{grid-column:1/3;display:flex;align-items:center;gap:13px;padding:0 16px;background:linear-gradient(180deg,rgba(22,33,47,.94),rgba(17,26,36,.9));border-bottom:1px solid var(--line);backdrop-filter:blur(12px);z-index:30}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;letter-spacing:.02em;white-space:nowrap}
.brand .logo{width:31px;height:31px;border-radius:10px;background:var(--grad);display:grid;place-items:center;color:#04121a;font-weight:900;box-shadow:0 0 20px rgba(34,211,238,.5)}
.modes{display:flex;background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:3px;gap:2px}
.modes button{padding:5px 14px;border-radius:999px;color:var(--muted);font-size:13px;transition:.18s}
.modes button:hover{color:var(--text)}
.modes button.on{background:var(--grad);color:#04121a;font-weight:800;box-shadow:0 2px 16px rgba(20,184,166,.45)}
.grp{display:flex;align-items:center;gap:7px;font-size:12.5px;color:var(--muted);white-space:nowrap}
select,input[type=text],input[type=search],textarea{background:var(--surface);border:1px solid var(--line);border-radius:var(--rs);padding:6px 10px;color:var(--text)}
select:hover,input:hover,textarea:hover{border-color:var(--line2)}
select:focus,input:focus,textarea:focus{border-color:var(--teal);outline:none;box-shadow:0 0 0 3px rgba(20,184,166,.2)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--ok);box-shadow:0 0 9px var(--ok);flex:none}
.dot.off{background:var(--dim);box-shadow:none}
.badge{display:flex;align-items:center;gap:8px;background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:5px 12px;font-size:12px;color:var(--muted)}
.badge b{color:var(--cyan);font-weight:700}
.badge.concept{border-color:rgba(217,70,239,.45);color:var(--magenta);font:700 10.5px/1 ui-monospace,Consolas,monospace;letter-spacing:.08em}
.spacer{flex:1}
.iconbtn{width:34px;height:34px;border-radius:11px;border:1px solid var(--line);background:var(--surface);display:grid;place-items:center;color:var(--muted);transition:.18s}
.iconbtn:hover{color:var(--cyan);border-color:var(--teal);transform:translateY(-1px)}
.kbd{font:700 10.5px/1 ui-monospace,Consolas,monospace;border:1px solid var(--line2);border-bottom-width:2px;border-radius:5px;padding:2px 5px;color:var(--muted)}
.side{background:rgba(9,14,20,.88);border-right:1px solid var(--line);overflow-y:auto;padding:14px 10px 22px;display:flex;flex-direction:column;gap:3px}
.side h6{font:800 10.5px/1 inherit;letter-spacing:.15em;color:var(--dim);text-transform:uppercase;margin:15px 8px 6px}
.nav{display:flex;align-items:center;gap:9px;width:100%;text-align:left;padding:8px 10px;border-radius:11px;color:var(--muted);font-size:13.5px;transition:.16s;border:1px solid transparent}
.nav:hover{background:var(--surface);color:var(--text)}
.nav.on{background:linear-gradient(90deg,rgba(20,184,166,.2),rgba(59,130,246,.1));border-color:rgba(20,184,166,.42);color:var(--text);font-weight:700}
.nav .ic{width:18px;text-align:center;flex:none}
.nav.sub{padding-left:32px;font-size:12.5px}
.nav.sub .ic{color:var(--teal);font-size:10px}
.nav .cnt{margin-left:auto;font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--dim);background:var(--surface2);border-radius:6px;padding:3px 6px}
.nav.on .cnt{color:var(--cyan)}
.proj .pd{width:7px;height:7px;border-radius:2px;background:var(--blue);flex:none}
.proj.on .pd{background:var(--acid);box-shadow:0 0 9px var(--acid)}
.sidefoot{margin-top:auto;padding:11px 10px 0;border-top:1px solid var(--line);font-size:11.5px;color:var(--dim);display:flex;flex-direction:column;gap:6px}
.main{overflow-y:auto;padding:22px 26px 64px}
.pagehead{display:flex;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:16px}
.pagehead h1{font-size:22px;font-weight:800;display:flex;align-items:center;gap:11px;letter-spacing:.01em}
.pulse{width:11px;height:11px;border-radius:50%;background:var(--grad);box-shadow:0 0 16px var(--cyan);animation:pulse 2.4s infinite}
@keyframes pulse{0%,100%{transform:scale(1)}50%{transform:scale(1.35)}}
.pagehead p{color:var(--muted);font-size:13px;max-width:680px;margin-top:5px}
.headmeta{margin-left:auto;display:flex;align-items:center;gap:10px;font-size:12px;color:var(--muted)}
.btn{display:inline-flex;align-items:center;gap:7px;padding:7px 14px;border-radius:11px;border:1px solid var(--line2);background:var(--surface2);font-size:13px;font-weight:700;transition:.18s;white-space:nowrap}
.btn:hover{border-color:var(--teal);color:var(--cyan);transform:translateY(-1px)}
.btn.pri{background:var(--grad);border:none;color:#04121a;box-shadow:0 5px 20px rgba(20,184,166,.38)}
.btn.pri:hover{color:#04121a;filter:brightness(1.1)}
.btn.danger{border-color:rgba(248,113,113,.5);color:var(--danger)}
.btn.danger:hover{background:rgba(248,113,113,.13);border-color:var(--danger);color:var(--danger)}
.btn.sm{padding:4px 10px;font-size:12px;border-radius:9px}
.btn:disabled{opacity:.45;cursor:not-allowed;transform:none}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:15px;overflow-x:auto}
.tabs button{padding:9px 16px;color:var(--muted);font-size:13.5px;font-weight:700;position:relative;white-space:nowrap;transition:.16s}
.tabs button:hover{color:var(--text)}
.tabs button.on{color:var(--cyan)}
.tabs button.on::after{content:"";position:absolute;left:10px;right:10px;bottom:-1px;height:2.5px;border-radius:2px;background:var(--grad);box-shadow:0 0 11px var(--teal)}
.tabs .n{font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--dim);margin-left:7px}
.tabs button.on .n{color:var(--teal)}
.toolbar{display:flex;gap:9px;align-items:center;flex-wrap:wrap;margin-bottom:15px}
.search{flex:1;min-width:210px;position:relative}
.search input{width:100%;padding-left:32px}
.search::before{content:"⌕";position:absolute;left:10px;top:50%;transform:translateY(-53%);color:var(--dim);font-size:17px}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{padding:5px 11px;border-radius:999px;border:1px solid var(--line);background:var(--surface);font-size:12px;color:var(--muted);transition:.16s}
.chip:hover{color:var(--text);border-color:var(--line2)}
.chip.on{background:rgba(34,211,238,.15);border-color:var(--cyan);color:var(--cyan);font-weight:700}
.chip.pull{border-color:rgba(245,158,11,.45);color:var(--amber)}
.bulkbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;background:linear-gradient(90deg,rgba(217,70,239,.16),rgba(59,130,246,.13));border:1px solid rgba(217,70,239,.48);border-radius:13px;padding:9px 14px;margin-bottom:14px;font-size:13px;animation:rise .25s}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(292px,1fr));gap:14px}
.grid.list{grid-template-columns:1fr}
.card{background:linear-gradient(158deg,var(--surface2),var(--surface));border:1px solid var(--line);border-radius:var(--r);padding:15px 16px;display:flex;flex-direction:column;gap:9px;position:relative;transition:transform .2s,border-color .2s,box-shadow .2s;animation:rise .42s backwards;animation-delay:calc(var(--i)*32ms)}
@keyframes rise{from{opacity:0;transform:translateY(13px)}to{opacity:1;transform:none}}
.card:hover{border-color:var(--line2);transform:translateY(-3px);box-shadow:var(--shadow)}
.card.dragover{border-color:var(--cyan);box-shadow:0 0 0 2px rgba(34,211,238,.38)}
.card.off{opacity:.52}
.card .hd{display:flex;align-items:center;gap:8px}
.card h3{font-size:14.5px;font-weight:800;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.card .desc{font-size:12.5px;color:var(--muted)}
.card ul{list-style:none;display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}
.card ul li::before{content:"▸ ";color:var(--teal)}
.card .ft{display:flex;gap:8px;align-items:center;margin-top:auto;padding-top:4px}
.grip{cursor:grab;color:var(--dim);font-size:14px;padding:2px 4px;border-radius:6px}
.grip:hover{color:var(--cyan);background:var(--surface)}
.star{color:var(--acid);font-size:13px}
.ord{margin-left:auto;font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--dim)}
.tags{display:flex;flex-wrap:wrap;gap:5px}
.tag{font:700 10.5px/1 ui-monospace,Consolas,monospace;padding:3.5px 7px;border-radius:7px;border:1px solid}
.t-id{color:var(--cyan);border-color:rgba(34,211,238,.42);background:rgba(34,211,238,.09)}
.t-zone{color:var(--acid);border-color:rgba(163,230,53,.38);background:rgba(163,230,53,.08)}
.t-cloud{color:var(--info);border-color:rgba(96,165,250,.42);background:rgba(96,165,250,.09)}
.t-local{color:var(--amber);border-color:rgba(245,158,11,.42);background:rgba(245,158,11,.09)}
.t-any{color:var(--muted);border-color:var(--line2);background:var(--surface)}
.t-conn{color:var(--magenta);border-color:rgba(217,70,239,.42);background:rgba(217,70,239,.09)}
.t-ok{color:var(--ok);border-color:rgba(52,211,153,.42);background:rgba(52,211,153,.1)}
.sw{width:38px;height:21px;border-radius:999px;background:var(--line);position:relative;transition:.22s;flex:none;border:1px solid var(--line2)}
.sw::after{content:"";position:absolute;top:2px;left:2px;width:15px;height:15px;border-radius:50%;background:var(--dim);transition:.22s cubic-bezier(.5,1.6,.4,1)}
.sw.on{background:linear-gradient(90deg,var(--teal),var(--cyan));border-color:transparent;box-shadow:0 0 13px rgba(20,184,166,.5)}
.sw.on::after{left:19px;background:#04121a}
.rows{display:flex;flex-direction:column;gap:8px}
.row{display:flex;align-items:center;gap:12px;background:var(--surface);border:1px solid var(--line);border-radius:13px;padding:11px 14px;transition:.16s;animation:rise .34s backwards;animation-delay:calc(var(--i)*22ms)}
.row:hover{border-color:var(--line2)}
.row .nm{font-weight:700;font-size:13.5px;min-width:158px}
.row .meta{color:var(--muted);font-size:12px;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.risk{font:800 10px/1 ui-monospace,Consolas,monospace;padding:4px 7px;border-radius:6px}
.r-read{color:var(--ok);background:rgba(52,211,153,.14)}
.r-write{color:var(--warn);background:rgba(251,191,36,.14)}
.r-exec{color:var(--danger);background:rgba(248,113,113,.14)}
.grouphead{display:flex;align-items:center;gap:10px;margin:18px 0 9px;font-size:13px;font-weight:800}
.grouphead .ln{flex:1;height:1px;background:var(--line)}
.learn{display:grid;grid-template-columns:330px 1fr;gap:15px}
.panel{background:linear-gradient(158deg,var(--surface2),var(--surface));border:1px solid var(--line);border-radius:var(--r);padding:16px}
.panel h4{font-size:13px;font-weight:800;margin-bottom:10px;display:flex;align-items:center;gap:8px}
.meter{height:10px;border-radius:999px;background:var(--surface2);overflow:hidden;border:1px solid var(--line)}
.meter i{display:block;height:100%;background:var(--grad);box-shadow:0 0 13px var(--teal);transition:width .6s}
.lvl{font:900 34px/1 inherit;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.stat{display:flex;justify-content:space-between;font-size:12.5px;color:var(--muted);padding:6px 0;border-bottom:1px dashed var(--line)}
.stat b{color:var(--text)}
.bl-group{border:1px solid var(--line);border-radius:13px;overflow:hidden;background:var(--surface);margin-bottom:9px}
.bl-group.doing{border-left:3px solid var(--warn)}
.bl-group.todo{border-left:3px solid var(--line2)}
.bl-group.done{border-left:3px solid var(--ok)}
.bl-head{display:flex;align-items:center;gap:9px;width:100%;padding:9px 12px;font-size:13px;font-weight:800;text-align:left}
.bl-head:hover{background:var(--surface2)}
.bl-head b{margin-left:auto;font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--dim);background:var(--surface2);border-radius:6px;padding:3px 7px}
.bl-list{padding:2px 10px 10px;display:flex;flex-direction:column;gap:5px}
.bl-row{display:flex;align-items:center;gap:9px;padding:6px 4px;border-top:1px dashed var(--line);font-size:12.5px}
.bl-row .ti{flex:1;min-width:0}
.pri{font:800 9.5px/1 ui-monospace,Consolas,monospace;border-radius:6px;padding:3px 6px;flex:none}
.p-P0{color:var(--magenta);background:rgba(217,70,239,.15)}
.p-P1{color:var(--danger);background:rgba(248,113,113,.14)}
.p-P2{color:var(--warn);background:rgba(251,191,36,.14)}
.p-P3{color:var(--info);background:rgba(96,165,250,.14)}
.st{font:800 9.5px/1 ui-monospace,Consolas,monospace;border-radius:6px;padding:3px 7px;border:1px solid var(--line2);color:var(--muted)}
.st.done{color:var(--ok);border-color:rgba(52,211,153,.45)}
.st.doing{color:var(--warn);border-color:rgba(251,191,36,.45)}
.scrim{position:fixed;inset:0;background:var(--scrim);backdrop-filter:blur(4px);z-index:60;animation:fade .2s}
@keyframes fade{from{opacity:0}to{opacity:1}}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(492px,100vw);background:var(--overlay);border-left:1px solid var(--line2);z-index:61;overflow-y:auto;padding:20px 22px 40px;animation:slide .3s cubic-bezier(.3,1,.4,1);box-shadow:-34px 0 70px rgba(0,0,0,.55)}
@keyframes slide{from{transform:translateX(44px);opacity:0}to{transform:none;opacity:1}}
.drawer h2{font-size:17px;font-weight:800;margin-bottom:4px}
.drawer .sub{color:var(--muted);font-size:12.5px;margin-bottom:16px}
.field{margin-bottom:13px}
.field label{display:block;font:800 11px/1 inherit;letter-spacing:.08em;text-transform:uppercase;color:var(--dim);margin-bottom:6px}
.field input,.field select,.field textarea{width:100%}
.field textarea{min-height:98px;resize:vertical;font:12.5px/1.6 ui-monospace,Consolas,monospace}
.dfoot{display:flex;gap:8px;flex-wrap:wrap;margin-top:18px;padding-top:14px;border-top:1px solid var(--line)}
.palette{position:fixed;top:11vh;left:50%;transform:translateX(-50%);width:min(640px,93vw);background:var(--overlay);border:1px solid var(--line2);border-radius:17px;z-index:71;overflow:hidden;box-shadow:var(--shadow);animation:rise .2s}
.palette input{width:100%;border:none;border-bottom:1px solid var(--line);border-radius:0;background:transparent;padding:15px 18px;font-size:15px}
.palette .res{max-height:47vh;overflow-y:auto;padding:6px}
.pres{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:11px;font-size:13.5px;color:var(--muted);cursor:pointer}
.pres.sel,.pres:hover{background:rgba(20,184,166,.16);color:var(--text)}
.pres .k{margin-left:auto;font:700 10px/1 ui-monospace,Consolas,monospace;color:var(--dim)}
.toasts{position:fixed;right:18px;bottom:18px;z-index:80;display:flex;flex-direction:column;gap:8px;max-width:392px}
.toast{display:flex;align-items:center;gap:10px;background:var(--overlay);border:1px solid var(--line2);border-left:3px solid var(--teal);border-radius:13px;padding:11px 14px;font-size:13px;box-shadow:var(--shadow);animation:slide .25s}
.toast.warn{border-left-color:var(--warn)}
.toast.danger{border-left-color:var(--danger)}
.toast button{color:var(--cyan);font-weight:800;font-size:12.5px;white-space:nowrap}
.toast button:hover{text-decoration:underline}
.modal{position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:min(430px,92vw);background:var(--overlay);border:1px solid var(--line2);border-radius:17px;padding:20px;z-index:71;box-shadow:var(--shadow);animation:rise .2s}
.modal h3{font-size:15px;margin-bottom:8px}
.modal p{color:var(--muted);font-size:13px;margin-bottom:16px}
.empty{padding:42px 20px;text-align:center;color:var(--dim);font-size:13.5px;border:1px dashed var(--line2);border-radius:var(--r)}
.empty b{display:block;color:var(--muted);font-size:15px;margin-bottom:6px}
.progress{height:7px;border-radius:999px;background:var(--surface2);overflow:hidden;margin:10px 0;border:1px solid var(--line)}
.progress i{display:block;height:100%;background:var(--hot);transition:width .3s}
.mini{font:700 10.5px/1 ui-monospace,Consolas,monospace;color:var(--dim)}
#fatal{position:fixed;inset:auto 18px 18px 18px;z-index:99;display:none;background:#2a1420;border:1px solid var(--danger);border-left:4px solid var(--danger);border-radius:13px;padding:14px 16px;color:#ffd9d9;font:12.5px/1.6 ui-monospace,Consolas,monospace;white-space:pre-wrap;max-height:40vh;overflow:auto}
@media (max-width:1180px){.learn{grid-template-columns:1fr}.hide-m{display:none}}
@media (max-width:980px){.app{grid-template-columns:66px 1fr}.side .lbl,.side h6,.side .cnt,.sidefoot{display:none}.nav{justify-content:center;padding:11px 0}.nav.sub{display:none}.brand span{display:none}}
@media (max-width:720px){.app{grid-template-columns:1fr;grid-template-rows:auto 1fr}.side{display:none}.top{flex-wrap:wrap;height:auto;padding:9px 12px;gap:8px}.main{padding:16px 13px 60px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<div class="app"><header class="top" id="top"></header><nav class="side" id="side"></nav><main class="main" id="main"></main></div>
<div id="layer"></div><div class="toasts" id="toasts"></div><div id="fatal"></div>
<input type="file" id="mdfile" accept=".md,.markdown,text/markdown" hidden>
<script>
"use strict";
window.addEventListener("error",function(ev){var f=document.getElementById("fatal");if(f){f.style.display="block";f.textContent="Ошибка интерфейса: "+(ev.message||ev.error)+"\n"+(ev.filename||"")+":"+(ev.lineno||"");}});
const AGENTS=[
["stream","СТРИМ — ядро","оркестрация","any",[],"Единая точка входа: разбирает задачу, выбирает агентов и модель, выдаёт правила и доступы, проверяет итог и учится.",["Пользователь общается только с ядром.","Рабочая модель отвечает через ядро.","Не выдумывать результаты и доступы.","Каждое решение — в журнал."]],
["architect","Архитектор","разработка","cloud",[],"Проектирует изменения до кода: границы, связи, риски.",["Сначала читать текущий код.","Одно изменение — одна цель.","Не ломать публичные интерфейсы."]],
["coder","Кодер","разработка","any",["files"],"Вносит точечные правки по плану архитектора.",["Читать файл перед правкой.","Править точным якорем, не переписывать целиком.","Не оставлять заглушек."]],
["reviewer","Ревьюер","качество","cloud",["files"],"Ищет дефекты, риски и нарушения правил.",["Проверять факты по коду, а не по названиям.","Отделять блокирующее от желательного."]],
["verifier","Верификатор","качество","local",["files","shell"],"Запускает проверки и отделяет новый дефект от старого долга.",["Сравнивать ошибки до и после правки.","Не заявлять о сборке без запуска."]],
["builder","Сборщик","сборка","local",["shell"],"Собирает фронтенд и установщик, читает лог ошибок.",["Ошибки читать из лога сборки.","Версию поднимает скрипт сборки."]],
["release","Релиз-инженер","выпуск","local",["files","shell"],"Готовит релиз, установку и откат.",["Установка только с подтверждения.","Сохранять копию перед изменением."]],
["providers","Провайдеры","модели","any",[],"Ведёт облачные и локальные модели, ключи и лимиты.",["Ключи только в хранилище системы.","Не переключать провайдера молча."]],
["react-ui","Интерфейс","интерфейс","any",["files"],"Правит React-часть: компоненты, состояния, разметку.",["Проверять якоря перед вставкой.","Не ломать прокрутку и раскладку."]],
["rust-tauri","Системный слой","система","cloud",["files","shell"],"Правит Rust: команды, сеть, файлы, процессы.",["Новая команда требует регистрации.","Никаких unwrap на внешних данных."]],
["mcp","Коннекторы","интеграции","any",["unreal","blender","figma"],"Подключает редакторы по MCP и следит за инструментами.",["Сначала список инструментов, потом вызов.","Вызывать только существующий инструмент."]],
["stream-model","Модель СТРИМ","обучение","local",["files"],"Ведёт журнал опыта, поиск похожих случаев и навыки.",["Секреты вырезать до записи.","Оценка пользователя важнее догадки."]],
["unreal","Unreal Engine","редактор","cloud",["unreal"],"Работает со сценой и ассетами через MCP.",["Остановить PIE перед записью.","Записи по одной.","Копия карты перед удалением."]],
["blender","Blender","редактор","any",["blender"],"Работает со сценой Blender через MCP.",["Проверить загрузку аддона.","Записи по одной с проверкой результата."]],
["figma","Figma","дизайн","any",["figma"],"Читает макеты, переменные и компоненты.",["Чтение свободно, запись с разрешения.","Не выдумывать имена компонентов."]],
["office","Документы","офис","any",["office"],"Готовит документы и презентации.",["PowerPoint подключается последним.","Двоичные форматы — профильным инструментом."]],
["backlog","Бэклог","план","local",["files"],"Ведёт задачи, приоритеты и точку продолжения.",["Одна группа задач за раз.","Не начинать новое до подтверждения."]],
["hygiene","Чистота","гигиена","local",["files","shell"],"Убирает мусор в карантин, ничего не удаляет навсегда.",["Сомнительное не трогать.","Всегда оставлять манифест."]],
["ux","UX","интерфейс","any",[],"Отвечает за понятность и обратную связь.",["Каждое действие показывает результат.","Пустые состояния объясняют следующий шаг."]],
["researcher","Исследователь","поиск","cloud",["web"],"Ищет и проверяет информацию, отделяет факт от оценки.",["Указывать источник.","Не выдавать предположение за факт."]],
["analyst","Аналитик","анализ","any",["files"],"Разбирает проект и данные, даёт сухие выводы.",["Выводы только по прочитанным файлам.","Не судить по названиям папок."]],
["montage","Монтаж","медиа","any",["files"],"Собирает проморолики и раскадровки.",["Сначала сценарий, потом сборка."]],
["data-modeler","Дата-моделлер","анализ","local",["files"],"Проектирует схемы данных и контракты обмена.",["Схема до кода.","Миграции обратимы."]],
["scene-opt","Оптимизатор сцен","редактор","local",["unreal","blender"],"Считает полигоны, вызовы отрисовки и память.",["Сначала замер, потом правка.","Отчёт без записей."]]
].map(function(a,i){return{id:a[0],name:a[1],zone:a[2],runtime:a[3],conns:a[4],desc:a[5],rules:a[6],enabled:true,order:i};});
const MODELS={
 gigachat:{label:"GigaChat (Сбер)",key:true,models:[["GigaChat-3-Ultra","256k · флагман",true],["GigaChat-2-Max","128k · баланс",true],["GigaChat-2-Pro","128k · код",true],["GigaChat-Lite","32k · быстро",true]]},
 router:{label:"RouterAPI",key:true,models:[["anthropic/claude-sonnet-5.5","200k · рассуждения",true],["qwen3.5-32b","128k · код",true],["deepseek-v3","128k · анализ",true],["llama-4-scout","256k · длинный контекст",true]]},
 local:{label:"Локально · Ollama",key:null,models:[["qwen3.5:9b","9B · рабочая роль",true],["bge-m3:latest","эмбеддинги опыта",true],["llama3.1:8b","8B · черновики",false],["gemma3:12b","12B · тексты",false],["qwen2.5-coder:7b","7B · код",false],["mistral-nemo:12b","12B · анализ",false],["phi4:14b","14B · рассуждения",false]]}
};
const SKILLS=[
["unreal-spawn","Unreal: спавн актора","unreal, spawn, актор","Остановить PIE → describe_toolset → SpawnActor по одному → прочитать результат → журнал.",true,14],
["ue-map-backup","Unreal: копия карты","карта, map, backup","Скопировать .umap в Saved/BackupMaps, сообщить путь, только затем удалять.",true,6],
["blender-audit","Blender: аудит сцены","blender, сцена, аудит","uvx blender-mcp → get_objects → полигоны и материалы → отчёт без записей.",true,9],
["figma-tokens","Figma: синк токенов","figma, токены, переменные","get_variables → сверить с темой → предложить правки CSS, запись с разрешения.",true,4],
["hygiene-gate","Релиз: шлюз чистоты","релиз, чистота, карантин","repo_hygiene apply → уверенное в карантин → сомнительное в отчёт → строка результата.",true,11],
["sanitize","Запрос: фильтр секретов","секреты, ключи, фильтр","Вырезать ключи и карты до журнала и до облака; пользователю показать его текст целиком.",true,22],
["anchor-patch","Правка точным якорем","якорь, патч, сборка","Проверить уникальность якоря → заменить → дельта-баланс → npm build → откат при ошибке.",true,31],
["ollama-pull","Ollama: загрузка модели","ollama, pull, модель","Проверить /api/tags → pull с прогрессом → обновить список → назначить рабочей.",true,7],
["backlog-sync","Бэклог: синхронизация","бэклог, задачи, синк","Читать backlog.json проекта → сверить статусы по фактам → записать → показать время сверки.",true,12],
["journal-learn","Обучение из журнала","журнал, опыт, навык","Взять оценённые успехи → выделить триггеры → создать навык → проверить на похожей задаче.",true,5],
["report-facts","Отчёт по фактам","отчёт, факты, инструменты","Считать изменения и ошибки из результатов инструментов, не из слов модели.",true,18]
].map(function(s){return{id:s[0],name:s[1],trigger:s[2],body:s[3],enabled:s[4],uses:s[5]};});
const TOOLS=[
["files","Файлы",[["fs_list","read","Список папки с глубиной"],["fs_stat","read","Метаданные файла"],["fs_read","read","Чтение текста частями"],["fs_search","read","Поиск по имени и содержимому"],["fs_edit","write","Точечная правка якорем"],["fs_write","write","Создание и перезапись"],["fs_mkdir","write","Новая папка"],["fs_delete","write","Удаление в корзину"],["fs_roots","write","Разрешённые папки"]]],
["shell","Команды",[["shell_run","exec","Белый список с подтверждением"]]],
["unreal","Unreal MCP",[["list_toolsets","read","Наборы инструментов"],["describe_toolset","read","Схема набора"],["call_tool","write","Вызов инструмента сцены"]]],
["blender","Blender MCP",[["get_scene","read","Состояние сцены"],["get_objects","read","Объекты и материалы"],["execute_code","exec","Код в аддоне"],["set_material","write","Назначение материала"]]],
["figma","Figma MCP",[["get_variables","read","Переменные и токены"],["get_components","read","Компоненты"],["get_frame","read","Макет фрейма"]]],
["office","Документы",[["doc_read","read","Текст документа"],["doc_write","write","Правка документа"],["slides_build","write","Сборка слайдов"]]],
["web","Сеть",[["web_search","read","Поиск с источниками"]]]
];
const JOURNAL=[
["StreamXR","ok","stream-model","Фильтр секретов в журнале","Ключ и email скрыты до записи; пользователю текст виден целиком."],
["StreamXR","ok","coder","Правка точным якорем","Одна цель — один якорь, сборка зелёная с первого раза."],
["StreamXR","fail","coder","Замена целого return","Сломан баланс JSX; откат из копии, правка переделана точечно."],
["StreamXR","ok","verifier","Дверца новые-против-базовых","Старый долг не блокирует, новые ошибки откатывают."],
["StreamXR","ok","release","Агент чистоты при релизе","Карантин с манифестом, ничего не удалено навсегда."],
["StreamXR","ok","ux","Дедупликация навигации","Ядро — одна точка входа, сайдбар — ярлыки вкладок."],
["StreamXR","fail","builder","await вне async","Дубль loadAll ломал контекст; функция заменена целиком."],
["StreamXR","ok","providers","Уважение выбора провайдера","Выбран Ollama — оркестратор не уводит в облако."],
["StreamXR",null,"react-ui","Карточки по концепту","Градиент, анимация, теги зон, grip и номер порядка."],
["StreamXR",null,"backlog","Свой бэклог проекта","Файл в папке проекта, общее не подмешивается."],
["ImpulsDigitalXR","ok","analyst","Чтение .uproject","UE 5.8, модули ImpulsDigitalXR и MyPlugin."],
["ImpulsDigitalXR","fail","analyst","Выводы по названиям папок","Запрещено: только факты из прочитанных файлов."],
["ImpulsDigitalXR","ok","unreal","Копия карты перед правкой","Saved/BackupMaps создан до изменения."],
["ImpulsDigitalXR","ok","scene-opt","Замер полигонов сцены","1.24M tris, 38 материалов, отчёт без записей."],
["ImpulsDigitalXR",null,"figma","Синк токенов темы","Переменные прочитаны, правки предложены."],
["ImpulsDigitalXR","ok","office","Сборка презентации","12 слайдов, шаблон бренда, без двоичных правок."]
].map(function(j,i){return{id:"j"+i,project:j[0],outcome:j[1],role:j[2],task:j[3],note:j[4],t:Date.now()-(i+1)*36e5};});
const BACKLOGS={
 StreamXR:[
  ["B01","Ядро: единая точка входа","P0","done","Агенты, модели, навыки и доступы в одном месте"],
  ["B02","Журнал решений и обучение","P0","done","Оценка пользователя двигает уровень"],
  ["B03","Фильтр секретов до облака","P0","done","Маска только в журнале, не в чате"],
  ["B04","Свой бэклог у каждого проекта","P1","done","backlog.json в папке проекта"],
  ["B05","Вкладки панели проекта","P1","done","Паспорт · Состояние · Бэклог · Агенты · Структура"],
  ["B06","Карточки агентов по концепту","P2","done","Градиент, анимация, теги, grip, #N"],
  ["B07","Тулбар: чипсы, зона, сорт, вид","P2","done","Все фильтры живые"],
  ["B08","Массовые действия и виды","P2","done","Выбор, включение, сохранённые виды"],
  ["B09","Экспорт агента в .md","P3","done","Скачивание карточки одним файлом"],
  ["B10","Загрузка локальных моделей","P1","doing","pull с прогрессом и каталогом"],
  ["B11","Уважение выбора провайдера","P0","doing","Ollama не подменяется облаком"],
  ["B12","Формат вызовов инструментов","P0","doing","Распознавать bare-JSON и json-блок"],
  ["B13","Продолжение цикла до итога","P0","doing","Не останавливаться после первого ответа"],
  ["B14","Отчёт по фактам инструментов","P1","doing","Изменения и ошибки из результатов"],
  ["B15","Перетаскивание порядка агентов","P2","todo","Порядок сохраняется в хранилище"],
  ["B16","Обучение: график по зонам","P2","todo","SVG с прямыми подписями"],
  ["B17","Датасет из успешных решений","P3","todo","Выгрузка .jsonl"],
  ["B18","Шлюз чистоты перед релизом","P1","todo","Карантин с манифестом"],
  ["B19","Палитра команд Ctrl+K","P2","todo","Агенты, навыки, вкладки, действия"],
  ["B20","Пустые состояния с шагом","P3","todo","Каждое пустое место объясняет действие"],
  ["B21","Отмена разрушающих действий","P1","todo","Тост «Отменить» после удаления"],
  ["B22","Проверка Ollama из интерфейса","P2","todo","Пинг и наблюдаемая ошибка"],
  ["B23","Мобильная раскладка","P3","todo","Сайдбар в иконки, шапка переносится"],
  ["B24","Справочники правил","P3","todo","Правила агентов и контролёра"]
 ],
 ImpulsDigitalXR:[
  ["I01","Инвентаризация сцены UE","P1","done","Считаны акторы и материалы"],
  ["I02","Копии карт перед правками","P0","done","Saved/BackupMaps"],
  ["I03","Аудит полигонов Blender","P2","done","Отчёт без записей"],
  ["I04","Токены темы из Figma","P2","doing","Сверка с CSS интерфейса"],
  ["I05","UI Kit: сборка компонентов","P1","doing","Единый набор элементов"],
  ["I06","Презентация продукта","P2","doing","12 слайдов по бренду"],
  ["I07","Оптимизация освещения","P1","todo","Замер до и после"],
  ["I08","Спавн акторов пачками","P2","todo","По одному с проверкой"],
  ["I09","Экспорт отчёта в документ","P3","todo","Без двоичных правок"],
  ["I10","Сценарий проморолика","P2","todo","Сначала сценарий, потом сборка"],
  ["I11","Проверка модулей .uproject","P1","todo","Факты из файла"],
  ["I12","Бэклог воркшопов","P3","todo","Задачи по мастерским"]
 ]
};
const DOCS=[
["AGENT_RULES.md","Правила агентов","Читать файл перед правкой. Править точным якорем, проверив его уникальность. Новая Rust-команда: функция, регистрация, шаблон, invoke. Не обходить подтверждения. Не заявлять о сборке без запуска. Одноразовые скрипты удаляются после применения. Пустой ответ запрещён: наблюдаемая ошибка, остаток работы и следующий шаг."],
["VERIFY_RULES.md","Правила контролёра","R01 синтаксис · R02 кодировка и BOM · R03 артефакты чата · R04 дубли определений · R05 неопределённые имена · R06 лишние импорты · R07 проглоченные ошибки · R08 секреты · R09 следы генерации · R10 encoding · R11 хвост файла · R12 заглушки. E блокирует установку, W смотрит человек. Дельта-баланс скобок проверяется до записи, реальный gate — сборка с откатом."],
["PRINCIPLES.md","Принципы","Секреты только в хранилище системы. Данные завода не уходят в облако без решения пользователя. Установка с подтверждения. Выбор провайдера и модели принадлежит пользователю: ядро не подменяет его молча. Бэклог живёт в папке проекта. Журнал опыта не удаляется никогда."]
];
const MODES={dev:{label:"Разработка",hint:"Зоны разработки, качества и сборки в приоритете; запись через подтверждение.",zones:["разработка","качество","сборка","система"]},pres:{label:"Презентация",hint:"Документы, дизайн и медиа; облако для длинных текстов.",zones:["офис","дизайн","медиа","поиск"]},mont:{label:"Монтаж",hint:"Медиа и файлы; локальная модель для черновиков.",zones:["медиа","интерфейс","анализ"]}};
const TABS=[["agents","Агенты"],["models","Модели"],["skills","Навыки"],["tools","Инструменты"],["learn","Обучение"]];
const HUES={"оркестрация":"var(--cyan)","разработка":"var(--blue)","качество":"var(--acid)","сборка":"var(--amber)","выпуск":"var(--magenta)","модели":"var(--info)","интерфейс":"var(--teal)","система":"var(--warn)","интеграции":"var(--magenta)","обучение":"var(--acid)","редактор":"var(--cyan)","дизайн":"var(--magenta)","офис":"var(--amber)","план":"var(--info)","гигиена":"var(--ok)","поиск":"var(--blue)","анализ":"var(--teal)","медиа":"var(--magenta)"};
const CHART=["#14b8a6","#22d3ee","#3b82f6","#a3e635","#f59e0b","#d946ef","#60a5fa","#34d399"];
const KEY="streamxr-concept-v3";
const PROJECTS=["StreamXR","ImpulsDigitalXR"];
function seed(){
  const bl={};
  Object.keys(BACKLOGS).forEach(function(k){bl[k]=BACKLOGS[k].map(function(t,i){return{id:t[0],title:t[1],pri:t[2],status:t[3],note:t[4],order:i};});});
  return{project:"StreamXR",mode:"dev",provider:"local",model:{gigachat:"GigaChat-3-Ultra",router:"anthropic/claude-sonnet-5.5",local:"qwen3.5:9b"},autonomy:"work",page:"hub",tab:"agents",search:"",zone:"all",runtime:"all",sort:"order",view:"grid",sel:[],selMode:false,blPri:"all",blOpen:{doing:true,todo:true,done:false},agents:JSON.parse(JSON.stringify(AGENTS)),skills:JSON.parse(JSON.stringify(SKILLS)),journal:JSON.parse(JSON.stringify(JOURNAL)),models:JSON.parse(JSON.stringify(MODELS)),backlogs:bl,views:[],conn:{unreal:true,blender:false,figma:true,office:false},roots:[{path:"D:/XR/StreamXR",write:true},{path:"D:/XR/ImpulsDigitalXR",write:false}],localUp:true,update:{cur:"0.1.71",avail:"0.1.72",progress:0},syncAt:new Date().toLocaleTimeString("ru-RU"),pulls:{},drawer:null,palette:false,confirm:null};
}
let S=(function(){try{const r=localStorage.getItem(KEY);if(r){const p=JSON.parse(r);if(p&&p.agents&&p.backlogs){const b=seed();Object.keys(b).forEach(function(k){if(p[k]!==undefined)b[k]=p[k];});b.pulls={};b.drawer=null;b.palette=false;b.confirm=null;return b;}}}catch(e){}return seed();})();
const $=function(s){return document.querySelector(s);};
const esc=function(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});};
function save(){try{localStorage.setItem(KEY,JSON.stringify(S));}catch(e){}}
let toasts=[],tid=0,palQ="",palSel=0,timers={};
const snap=function(){return JSON.stringify({agents:S.agents,skills:S.skills,journal:S.journal,backlogs:S.backlogs,conn:S.conn,roots:S.roots,views:S.views,models:S.models});};
function mutate(label,fn,kind){const before=snap();fn();save();render();toasts.push({id:++tid,msg:label,kind:kind||"",undo:before});renderToasts();const my=tid;setTimeout(function(){toasts=toasts.filter(function(t){return t.id!==my;});renderToasts();},8000);}
function toast(msg,kind){toasts.push({id:++tid,msg:msg,kind:kind||"",undo:null});renderToasts();const my=tid;setTimeout(function(){toasts=toasts.filter(function(t){return t.id!==my;});renderToasts();},4200);}
function undo(){const t=toasts.filter(function(x){return x.undo;}).pop();if(!t)return;Object.assign(S,JSON.parse(t.undo));toasts=toasts.filter(function(x){return x.id!==t.id;});save();render();toast("Отменено: "+t.msg,"warn");}
const enabled=function(){return S.agents.filter(function(a){return a.enabled;});};
const js=function(){return S.journal.filter(function(j){return j.project===S.project;});};
const rated=function(){return S.journal.filter(function(j){return j.outcome;});};
const okN=function(){return rated().filter(function(j){return j.outcome==="ok";}).length;};
const failN=function(){return rated().filter(function(j){return j.outcome==="fail";}).length;};
const level=function(){const n=rated().length;return n<8?0:n<16?1:n<28?2:3;};
const LVL=["сбор опыта","поиск по опыту","датасет готов","дообучение"];
const tasks=function(){return S.backlogs[S.project]||[];};
const modelCount=function(){return Object.keys(S.models).reduce(function(n,k){return n+S.models[k].models.length;},0);};
const toolCount=function(){return TOOLS.reduce(function(n,g){return n+g[2].length;},0);};
function download(name,text,mime){const b=new Blob([text],{type:mime||"text/plain;charset=utf-8"});const u=URL.createObjectURL(b);const a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(function(){URL.revokeObjectURL(u);},800);}
const agentMd=function(a){return "# "+a.name+"\n\nid: "+a.id+"\nзона: "+a.zone+"\nрантайм: "+a.runtime+"\nконнекторы: "+(a.conns.join(", ")||"—")+"\n\n"+a.desc+"\n\n"+a.rules.map(function(r){return "- "+r;}).join("\n")+"\n";};
function filtered(){let l=S.agents.slice();const q=S.search.trim().toLowerCase();
 if(q)l=l.filter(function(a){return (a.name+" "+a.id+" "+a.zone+" "+a.desc+" "+a.rules.join(" ")).toLowerCase().indexOf(q)>=0;});
 if(S.zone!=="all")l=l.filter(function(a){return a.zone===S.zone;});
 if(S.runtime!=="all")l=l.filter(function(a){return a.runtime===S.runtime;});
 if(S.sort==="name")l.sort(function(a,b){return a.name.localeCompare(b.name,"ru");});
 else if(S.sort==="zone")l.sort(function(a,b){return a.zone.localeCompare(b.zone,"ru")||a.order-b.order;});
 else if(S.sort==="status")l.sort(function(a,b){return (b.enabled-a.enabled)||a.order-b.order;});
 else l.sort(function(a,b){return a.order-b.order;});
 return l;}
function renderTop(){const p=S.models[S.provider];
 const statusTxt=S.provider==="local"?(S.localUp?"локально · 11434":"Ollama не запущена"):(p.key?"ключ в хранилище":"ключ не задан");
 const dotCls=S.provider==="local"?(S.localUp?"":"off"):(p.key?"":"off");
 $("#top").innerHTML='<div class="brand"><div class="logo">X</div><span>StreamXR</span></div>'
 +'<div class="modes" role="tablist">'+Object.keys(MODES).map(function(k){return '<button role="tab" aria-selected="'+(S.mode===k)+'" class="'+(S.mode===k?"on":"")+'" data-a="mode" data-v="'+k+'">'+MODES[k].label+'</button>';}).join("")+'</div>'
 +'<div class="grp hide-m">ИИ<select data-i="provider">'+Object.keys(S.models).map(function(k){return '<option value="'+k+'" '+(S.provider===k?"selected":"")+'>'+esc(S.models[k].label)+'</option>';}).join("")+'</select></div>'
 +'<div class="grp hide-m">Модель<select data-i="model">'+p.models.map(function(m){return '<option value="'+esc(m[0])+'" '+(S.model[S.provider]===m[0]?"selected":"")+'>'+esc(m[0])+(S.provider==="local"&&!m[2]?" · не загружена":"")+'</option>';}).join("")+'</select></div>'
 +'<div class="grp"><span class="dot '+dotCls+'"></span><span class="hide-m">'+statusTxt+'</span></div>'
 +'<div class="spacer"></div>'
 +'<div class="badge hide-m">агентов <b>'+enabled().length+'</b> · задач <b>'+tasks().length+'</b> · '+esc(S.model[S.provider])+'</div>'
 +'<div class="grp hide-m">Автономность<select data-i="autonomy"><option value="careful" '+(S.autonomy==="careful"?"selected":"")+'>Осторожный</option><option value="work" '+(S.autonomy==="work"?"selected":"")+'>Рабочий</option><option value="full" '+(S.autonomy==="full"?"selected":"")+'>Полный</option></select></div>'
 +'<div class="badge">СТРИМ ур. <b>'+level()+'</b> · '+LVL[level()]+' · 👍'+okN()+' 👎'+failN()+'</div>'
 +'<div class="badge concept hide-m">КОНЦЕПТ · ДЕМО-КОНТУР</div>'
 +'<button class="iconbtn" data-a="palette" title="Палитра команд (Ctrl+K)">⌘</button>';}
function renderSide(){const hub=S.page==="hub";const c={agents:S.agents.length,models:modelCount(),skills:S.skills.length,tools:toolCount(),learn:js().length};
 $("#side").innerHTML='<h6>Проекты</h6>'+PROJECTS.map(function(p){return '<button class="nav proj '+(S.project===p?"on":"")+'" data-a="project" data-v="'+p+'"><span class="pd"></span><span class="lbl">'+p+'</span><span class="cnt">'+(S.backlogs[p]||[]).length+'</span></button>';}).join("")
 +'<h6>Ядро</h6><button class="nav '+(hub?"on":"")+'" data-a="page" data-v="hub"><span class="ic">◉</span><span class="lbl">Ядро СТРИМ</span><span class="cnt">'+S.agents.length+'</span></button>'
 +TABS.map(function(t){return '<button class="nav sub '+(hub&&S.tab===t[0]?"on":"")+'" data-a="tab" data-v="'+t[0]+'"><span class="ic">└</span><span class="lbl">'+t[1]+'</span><span class="cnt">'+c[t[0]]+'</span></button>';}).join("")
 +'<h6>Среда</h6>'
 +'<button class="nav '+(S.page==="backlog"?"on":"")+'" data-a="page" data-v="backlog"><span class="ic">▤</span><span class="lbl">Бэклог проекта</span><span class="cnt">'+tasks().filter(function(t){return t.status!=="done";}).length+'</span></button>'
 +'<button class="nav '+(S.page==="conn"?"on":"")+'" data-a="page" data-v="conn"><span class="ic">⇄</span><span class="lbl">Подключения</span></button>'
 +'<button class="nav '+(S.page==="upd"?"on":"")+'" data-a="page" data-v="upd"><span class="ic">↑</span><span class="lbl">Обновление</span>'+(S.update.avail?'<span class="cnt" style="color:var(--amber)">new</span>':"")+'</button>'
 +'<button class="nav '+(S.page==="docs"?"on":"")+'" data-a="page" data-v="docs"><span class="ic">≡</span><span class="lbl">Справочники</span></button>'
 +'<div class="sidefoot"><div>Ядро — одна точка входа.</div><div>«└» — ярлыки вкладок, не страницы.</div><div><span class="kbd">Ctrl K</span> палитра · <span class="kbd">/</span> поиск · <span class="kbd">Alt 1–5</span> вкладки</div><button class="btn sm" data-a="reset-all">Сбросить концепт</button></div>';}
function renderMain(){const m=$("#main");const ae=document.activeElement;const fid=ae&&ae.id;const pos=ae&&ae.selectionStart;const sc=m.scrollTop;
 m.innerHTML=S.page==="hub"?hub():S.page==="backlog"?backlogPage():S.page==="conn"?connPage():S.page==="upd"?updPage():docsPage();
 m.scrollTop=sc;if(fid){const el=document.getElementById(fid);if(el){el.focus();try{el.setSelectionRange(pos,pos);}catch(e){}}}}
function hub(){const m=MODES[S.mode];const c={agents:S.agents.length,models:modelCount(),skills:S.skills.length,tools:toolCount(),learn:js().length};
 return '<div class="pagehead"><div><h1><span class="pulse"></span>ЯДРО СТРИМ</h1><p>Агенты, модели, навыки и доступы живут здесь, а не в папках проектов. Режим «'+m.label+'»: '+m.hint+'</p></div>'
 +'<div class="headmeta"><span>'+enabled().length+'/'+S.agents.length+' агентов · '+S.skills.filter(function(s){return s.enabled;}).length+' навыков · '+rated().length+' оценок</span><button class="btn sm" data-a="refresh">Обновить</button></div></div>'
 +'<div class="tabs" role="tablist">'+TABS.map(function(t){return '<button role="tab" aria-selected="'+(S.tab===t[0])+'" class="'+(S.tab===t[0]?"on":"")+'" data-a="tab" data-v="'+t[0]+'">'+t[1]+'<span class="n">'+c[t[0]]+'</span></button>';}).join("")+'</div>'
 +(S.tab==="agents"?agentsTab():S.tab==="models"?modelsTab():S.tab==="skills"?skillsTab():S.tab==="tools"?toolsTab():learnTab());}
function agentsTab(){const zones=Array.from(new Set(S.agents.map(function(a){return a.zone;}))).sort(function(a,b){return a.localeCompare(b,"ru");});const l=filtered();
 return '<div class="toolbar">'
 +'<div class="search"><input type="search" id="q" data-i="search" placeholder="Поиск: имя, зона, правило…" value="'+esc(S.search)+'"></div>'
 +'<div class="chips">'+["all","any","cloud","local"].map(function(r){return '<button class="chip '+(S.runtime===r?"on":"")+'" data-a="runtime" data-v="'+r+'">'+(r==="all"?"все":r)+'</button>';}).join("")+'</div>'
 +'<select data-i="zone"><option value="all">все зоны</option>'+zones.map(function(z){return '<option '+(S.zone===z?"selected":"")+'>'+esc(z)+'</option>';}).join("")+'</select>'
 +'<select data-i="sort"><option value="order" '+(S.sort==="order"?"selected":"")+'>по порядку</option><option value="name" '+(S.sort==="name"?"selected":"")+'>по имени</option><option value="zone" '+(S.sort==="zone"?"selected":"")+'>по зоне</option><option value="status" '+(S.sort==="status"?"selected":"")+'>по статусу</option></select>'
 +'<button class="iconbtn" data-a="view" title="Сетка / список">'+(S.view==="grid"?"▦":"☰")+'</button>'
 +'<button class="btn sm '+(S.selMode?"pri":"")+'" data-a="selmode">'+(S.selMode?"Готово":"Выбрать")+'</button>'
 +'<select data-i="views"><option value="">Виды…</option>'+S.views.map(function(v,i){return '<option value="'+i+'">'+esc(v.name)+'</option>';}).join("")+'<option value="__save">＋ Сохранить вид</option>'+(S.views.length?'<option value="__del">－ Удалить вид</option>':"")+'</select>'
 +'<button class="btn sm" data-a="import">Импорт .md</button><button class="btn pri sm" data-a="new-agent">Новый агент</button><button class="btn sm" data-a="reset-agents">Штатные</button></div>'
 +(S.selMode&&S.sel.length?'<div class="bulkbar"><b>'+S.sel.length+'</b> выбрано<button class="btn sm" data-a="bulk-on">Включить</button><button class="btn sm" data-a="bulk-off">Выключить</button><button class="btn danger sm" data-a="bulk-del">Удалить</button><button class="btn sm" data-a="sel-clear">Снять</button></div>':"")
 +(l.length?'<div class="grid '+(S.view==="list"?"list":"")+'">'+l.map(agentCard).join("")+'</div>':'<div class="empty"><b>Ничего не найдено</b>Сбросьте фильтры или создайте агента под задачу.<br><br><button class="btn sm" data-a="clear-filters">Сбросить фильтры</button> <button class="btn pri sm" data-a="new-agent">Новый агент</button></div>');}
function agentCard(a,i){const rec=MODES[S.mode].zones.indexOf(a.zone)>=0;
 return '<article class="card '+(a.enabled?"":"off")+'" style="--i:'+i+'" draggable="true" data-drag="'+a.id+'" data-card="'+a.id+'">'
 +'<div class="hd">'+(S.selMode?'<input type="checkbox" data-i="sel" data-v="'+a.id+'" '+(S.sel.indexOf(a.id)>=0?"checked":"")+'>':'<span class="grip" title="Перетащите: порядок сохранится">⠿</span>')
 +'<h3>'+esc(a.name)+'</h3>'+(rec?'<span class="star" title="Рекомендован для режима">★</span>':"")
 +'<button class="sw '+(a.enabled?"on":"")+'" data-a="toggle" data-v="'+a.id+'" role="switch" aria-checked="'+a.enabled+'" title="'+(a.enabled?"Выключить":"Включить")+'"></button></div>'
 +'<div class="tags"><span class="tag t-id">'+esc(a.id)+'</span><span class="tag t-zone" style="color:'+(HUES[a.zone]||"var(--acid)")+';border-color:currentColor">'+esc(a.zone)+'</span><span class="tag t-'+a.runtime+'">'+a.runtime+'</span>'+a.conns.map(function(c){return '<span class="tag t-conn">'+esc(c)+'</span>';}).join("")+'</div>'
 +'<p class="desc">'+esc(a.desc)+'</p>'
 +'<ul>'+a.rules.slice(0,S.view==="list"?2:3).map(function(r){return '<li>'+esc(r)+'</li>';}).join("")+'</ul>'
 +'<div class="ft"><button class="btn sm" data-a="edit-agent" data-v="'+a.id+'">Править</button><button class="btn sm" data-a="export-agent" data-v="'+a.id+'">.md</button><span class="ord">#'+(a.order+1)+'</span></div></article>';}
function modelsTab(){const q=S.search.trim().toLowerCase();
 return '<div class="toolbar"><div class="search"><input type="search" id="q" data-i="search" placeholder="Поиск модели…" value="'+esc(S.search)+'"></div>'
 +'<button class="btn sm" data-a="ping">Проверить Ollama</button>'
 +'<div class="chips">'+S.models.local.models.filter(function(m){return !m[2];}).slice(0,4).map(function(m){const busy=S.pulls[m[0]]!==undefined;return '<button class="chip pull" data-a="pull" data-v="'+esc(m[0])+'" '+(busy?"disabled":"")+'>'+(busy?"↓ "+S.pulls[m[0]]+"%":"↓ "+esc(m[0]))+'</button>';}).join("")+'</div></div>'
 +Object.keys(S.models).map(function(k){const p=S.models[k];const ms=p.models.filter(function(m){return !q||(m[0]+" "+m[1]).toLowerCase().indexOf(q)>=0;});if(!ms.length)return "";
 const dotCls=k==="local"?(S.localUp?"":"off"):(p.key?"":"off");
 return '<div class="grouphead"><span class="dot '+dotCls+'"></span>'+esc(p.label)+'<span class="ln"></span><span class="mini">'+(k==="local"?"127.0.0.1:11434 · без ключа":(p.key?"ключ в хранилище системы":"ключ не задан"))+'</span></div>'
 +'<div class="rows">'+ms.map(function(m,i){const busy=S.pulls[m[0]]!==undefined;
 return '<div class="row" style="--i:'+i+'">'
 +'<input type="radio" name="wm" '+(S.model[k]===m[0]?"checked":"")+' data-i="workmodel" data-v="'+k+'|'+esc(m[0])+'" title="Сделать рабочей">'
 +'<span class="nm">'+esc(m[0])+'</span><span class="meta">'+esc(m[1])+'</span>'
 +(k==="local"?'<span class="risk '+(m[2]?"r-read":"r-write")+'">'+(m[2]?"загружена":"не загружена")+'</span>':'<span class="risk r-read">облако</span>')
 +(S.model[k]===m[0]?'<span class="tag t-ok">рабочая</span>':"")
 +(k==="local"&&!m[2]?'<button class="btn sm" data-a="pull" data-v="'+esc(m[0])+'" '+(busy?"disabled":"")+'>'+(busy?"Загрузка "+S.pulls[m[0]]+"%":"Загрузить")+'</button>':"")
 +(k==="local"&&busy?'<div class="progress" style="width:110px;margin:0"><i style="width:'+S.pulls[m[0]]+'%"></i></div>':"")
 +'</div>';}).join("")+'</div>';}).join("")
 +'<p class="mini" style="margin-top:14px">Рабочая модель подставляется в шапку и в журнал решений. Эмбеддинги опыта всегда идут через bge-m3.</p>';}
function skillsTab(){const q=S.search.trim().toLowerCase();const l=S.skills.filter(function(s){return !q||(s.name+" "+s.trigger+" "+s.body).toLowerCase().indexOf(q)>=0;});
 return '<div class="toolbar"><div class="search"><input type="search" id="q" data-i="search" placeholder="Поиск навыка…" value="'+esc(S.search)+'"></div>'
 +'<button class="btn sm" data-a="learn-skills">Создать из опыта</button><button class="btn pri sm" data-a="new-skill">Новый навык</button></div>'
 +(l.length?'<div class="grid">'+l.map(function(s,i){return '<article class="card '+(s.enabled?"":"off")+'" style="--i:'+i+'">'
 +'<div class="hd"><h3>'+esc(s.name)+'</h3><button class="sw '+(s.enabled?"on":"")+'" data-a="toggle-skill" data-v="'+s.id+'" role="switch" aria-checked="'+s.enabled+'"></button></div>'
 +'<div class="tags"><span class="tag t-id">'+esc(s.id)+'</span>'+s.trigger.split(",").map(function(t){return '<span class="tag t-zone">'+esc(t.trim())+'</span>';}).join("")+'</div>'
 +'<p class="desc" style="font-family:ui-monospace,Consolas,monospace;font-size:12px">'+esc(s.body)+'</p>'
 +'<div class="ft"><button class="btn sm" data-a="edit-skill" data-v="'+s.id+'">Править</button><button class="btn danger sm" data-a="del-skill" data-v="'+s.id+'">Удалить</button><span class="ord">применён '+s.uses+'×</span></div></article>';}).join("")+'</div>':'<div class="empty"><b>Навыков нет</b>Создайте навык: триггер и короткие шаги проверки.<br><br><button class="btn pri sm" data-a="new-skill">Новый навык</button></div>');}
function toolsTab(){const q=S.search.trim().toLowerCase();
 return '<div class="toolbar"><div class="search"><input type="search" id="q" data-i="search" placeholder="Поиск инструмента…" value="'+esc(S.search)+'"></div>'
 +'<span class="mini">Риск: <span class="risk r-read">read</span> без подтверждения · <span class="risk r-write">write</span> и <span class="risk r-exec">exec</span> через карточку разрешения</span></div>'
 +TOOLS.map(function(g){const id=g[0],label=g[1];const f=g[2].filter(function(t){return !q||(t[0]+" "+t[2]).toLowerCase().indexOf(q)>=0;});if(!f.length)return "";
 const built=["files","shell","web"].indexOf(id)>=0;const on=built||!!S.conn[id];
 return '<div class="grouphead"><span class="dot '+(on?"":"off")+'"></span>'+label+'<span class="ln"></span>'+(built?'<span class="mini">встроено</span>':'<button class="btn sm" data-a="conn" data-v="'+id+'">'+(on?"Отключить":"Подключить")+'</button>')+'</div>'
 +'<div class="rows">'+f.map(function(t,i){return '<div class="row" style="--i:'+i+'"><span class="nm" style="font-family:ui-monospace,Consolas,monospace">'+esc(t[0])+'</span><span class="meta">'+esc(t[2])+'</span><span class="risk r-'+t[1]+'">'+t[1]+'</span></div>';}).join("")+'</div>';}).join("");}
function learnTab(){const j=js();const ok=j.filter(function(x){return x.outcome==="ok";}).length,fail=j.filter(function(x){return x.outcome==="fail";}).length;
 const z={};j.forEach(function(x){const a=S.agents.find(function(y){return y.id===x.role;});const k=a?a.zone:"ядро";z[k]=(z[k]||0)+1;});
 const ks=Object.keys(z),mx=Math.max.apply(null,[1].concat(ks.map(function(k){return z[k];})));const pct=Math.min(100,Math.round(rated().length/8*100));
 const chart=ks.length?'<svg viewBox="0 0 '+(ks.length*66+16)+' 152" width="100%" height="152" role="img" aria-label="Опыт по зонам"><defs>'
 +[0,1,2].map(function(i){return '<pattern id="p'+i+'" width="6" height="6" patternUnits="userSpaceOnUse">'+(i===0?'<path d="M0 6L6 0" stroke="#080b10" stroke-width="1.4"/>':i===1?'<circle cx="3" cy="3" r="1.1" fill="#080b10"/>':'<path d="M0 3H6" stroke="#080b10" stroke-width="1.2"/>')+'</pattern>';}).join("")+'</defs>'
 +ks.map(function(k,i){const h=Math.round(z[k]/mx*100);return '<g><rect x="'+(i*66+10)+'" y="'+(120-h)+'" width="42" height="'+h+'" rx="6" fill="'+CHART[i%8]+'" opacity=".9"/><rect x="'+(i*66+10)+'" y="'+(120-h)+'" width="42" height="'+h+'" rx="6" fill="url(#p'+(i%3)+')" opacity=".28"/><text x="'+(i*66+31)+'" y="'+(112-h)+'" text-anchor="middle" font-size="11" fill="#e9eff6">'+z[k]+'</text><text x="'+(i*66+31)+'" y="140" text-anchor="middle" font-size="9.5" fill="#94a3b8">'+esc(k.slice(0,9))+'</text></g>';}).join("")+'</svg>':'<div class="empty">По проекту пока нет записей.</div>';
 return '<div class="learn"><div class="panel"><h4>Уровень обучения</h4><div class="lvl">'+level()+'</div>'
 +'<p class="mini" style="margin:5px 0 10px">'+LVL[level()]+' · проект '+esc(S.project)+'</p>'
 +'<div class="meter"><i style="width:'+pct+'%"></i></div><p class="mini" style="margin-top:6px">'+rated().length+'/8 оценок до уровня 1</p>'
 +'<div style="margin-top:14px"><div class="stat"><span>Успешных в проекте</span><b style="color:var(--ok)">'+ok+'</b></div><div class="stat"><span>Неудачных в проекте</span><b style="color:var(--danger)">'+fail+'</b></div><div class="stat"><span>Recall</span><b>bge-m3:latest</b></div><div class="stat"><span>Рабочая модель</span><b>'+esc(S.model[S.provider])+'</b></div></div>'
 +'<div class="dfoot"><button class="btn sm" data-a="export-ds">Датасет .jsonl</button><button class="btn sm" data-a="learn-skills">Навыки из успехов</button></div></div>'
 +'<div class="panel"><h4>Опыт по зонам</h4>'+chart
 +'<h4 style="margin-top:15px">Журнал решений · '+esc(S.project)+'</h4>'
 +'<div class="rows">'+(j.slice(0,9).map(function(x,i){return '<div class="row" style="--i:'+i+'"><span class="risk '+(x.outcome==="ok"?"r-read":x.outcome==="fail"?"r-exec":"r-write")+'">'+(x.outcome==="ok"?"ok":x.outcome==="fail"?"fail":"—")+'</span><span class="nm" style="min-width:0;flex:1">'+esc(x.task)+'</span><span class="meta">'+esc(x.note)+'</span><span class="tag t-id">'+esc(x.role)+'</span><button class="btn sm" data-a="rate" data-v="'+x.id+'|ok" title="Успех">👍</button><button class="btn sm" data-a="rate" data-v="'+x.id+'|fail" title="Провал">👎</button></div>';}).join("")||'<div class="empty">Записей нет.</div>')+'</div></div></div>';}
function backlogPage(){const all=tasks();const q=S.search.trim().toLowerCase();
 const l=all.filter(function(t){return (S.blPri==="all"||t.pri===S.blPri)&&(!q||(t.id+" "+t.title+" "+t.note).toLowerCase().indexOf(q)>=0);});
 const done=all.filter(function(t){return t.status==="done";}),doing=all.filter(function(t){return t.status==="doing";}),todo=all.filter(function(t){return t.status==="todo";});
 const pct=all.length?Math.round(done.length/all.length*100):0;
 const label=function(s){return s==="done"?"готово":s==="doing"?"в работе":"осталось";};
 const grp=function(k,name,list){return '<div class="bl-group '+k+'"><button class="bl-head" data-a="bl-toggle" data-v="'+k+'"><span style="color:var(--teal);font-size:10px">'+(S.blOpen[k]?"▾":"▸")+'</span><span>'+name+'</span><b>'+list.length+'</b></button>'
 +(S.blOpen[k]?'<div class="bl-list">'+(list.map(function(t){return '<div class="bl-row"><span class="pri p-'+t.pri+'">'+t.pri+'</span><span class="tag t-id">'+esc(t.id)+'</span><span class="ti">'+esc(t.title)+'<div class="mini" style="margin-top:3px">'+esc(t.note)+'</div></span><button class="st '+t.status+'" data-a="bl-cycle" data-v="'+t.id+'" title="Сменить статус">'+label(t.status)+'</button><button class="btn danger sm" data-a="bl-del" data-v="'+t.id+'">✕</button></div>';}).join("")||'<div class="mini" style="padding:6px 4px">пусто</div>')+'</div>':"")+'</div>';};
 return '<div class="pagehead"><div><h1><span class="pulse"></span>Бэклог · '+esc(S.project)+'</h1><p>Свой файл задач у каждого проекта. Общий список не подмешивается: источник — backlog.json в папке проекта.</p></div>'
 +'<div class="headmeta"><span class="dot"></span><span>синхронизировано · '+esc(S.syncAt)+'</span><button class="btn sm" data-a="bl-sync">Сверить</button><button class="btn pri sm" data-a="new-task">Новая задача</button></div></div>'
 +'<div class="toolbar"><div class="search"><input type="search" id="q" data-i="search" placeholder="Поиск задачи…" value="'+esc(S.search)+'"></div>'
 +'<div class="chips">'+["all","P0","P1","P2","P3"].map(function(p){return '<button class="chip '+(S.blPri===p?"on":"")+'" data-a="bl-pri" data-v="'+p+'">'+(p==="all"?"все":p)+'</button>';}).join("")+'</div>'
 +'<button class="btn sm" data-a="bl-export">Экспорт .json</button></div>'
 +'<div class="meter" style="margin-bottom:9px"><i style="width:'+pct+'%"></i></div>'
 +'<p class="mini" style="margin-bottom:14px"><b style="color:var(--ok)">'+done.length+'</b> готово · <b style="color:var(--warn)">'+doing.length+'</b> в работе · <b>'+todo.length+'</b> осталось · всего '+all.length+' · '+pct+'%</p>'
 +(l.length?grp("doing","В работе",l.filter(function(t){return t.status==="doing";}))+grp("todo","Осталось",l.filter(function(t){return t.status==="todo";}))+grp("done","Готово",l.filter(function(t){return t.status==="done";})):'<div class="empty"><b>Задач не найдено</b>Сбросьте фильтр приоритета или создайте задачу.<br><br><button class="btn pri sm" data-a="new-task">Новая задача</button></div>');}
function connPage(){return '<div class="pagehead"><div><h1><span class="pulse"></span>Подключения</h1><p>Ключи провайдеров, MCP-редакторы и разрешённые папки. Инструменты каждого коннектора — во вкладке «Инструменты».</p></div></div>'
 +'<div class="grouphead">Провайдеры<span class="ln"></span></div><div class="rows">'+Object.keys(S.models).map(function(k,i){const p=S.models[k];const dotCls=k==="local"?(S.localUp?"":"off"):(p.key?"":"off");return '<div class="row" style="--i:'+i+'"><span class="dot '+dotCls+'"></span><span class="nm">'+esc(p.label)+'</span><span class="meta">'+(k==="local"?"http://127.0.0.1:11434 · без ключа":"ключ в хранилище системы")+'</span><button class="btn sm" data-a="'+(k==="local"?"ping":"test-key")+'" data-v="'+k+'">Проверить</button></div>';}).join("")+'</div>'
 +'<div class="grouphead">MCP-редакторы<span class="ln"></span></div><div class="rows">'+[["unreal","Unreal Engine","127.0.0.1:8000/mcp"],["blender","Blender","uvx blender-mcp"],["figma","Figma Dev Mode","127.0.0.1:3845/mcp"],["office","Office","подключается последним"]].map(function(r,i){return '<div class="row" style="--i:'+i+'"><span class="dot '+(S.conn[r[0]]?"":"off")+'"></span><span class="nm">'+r[1]+'</span><span class="meta">'+r[2]+'</span><button class="sw '+(S.conn[r[0]]?"on":"")+'" data-a="conn" data-v="'+r[0]+'" role="switch" aria-checked="'+!!S.conn[r[0]]+'"></button></div>';}).join("")+'</div>'
 +'<div class="grouphead">Разрешённые папки<span class="ln"></span><button class="btn sm" data-a="add-root">Добавить</button></div>'
 +'<div class="rows">'+(S.roots.map(function(r,i){return '<div class="row" style="--i:'+i+'"><span class="nm" style="font-family:ui-monospace,Consolas,monospace;min-width:0;flex:1">'+esc(r.path)+'</span><span class="meta">'+(r.write?"чтение и запись":"только чтение")+'</span><button class="sw '+(r.write?"on":"")+'" data-a="root-write" data-v="'+i+'" role="switch" aria-checked="'+r.write+'"></button><button class="btn danger sm" data-a="root-del" data-v="'+i+'">Убрать</button></div>';}).join("")||'<div class="empty">Папок нет: агент попросит разрешение при первом обращении.</div>')+'</div>';}
function updPage(){const u=S.update;return '<div class="pagehead"><div><h1><span class="pulse"></span>Обновление</h1><p>Перед установщиком агент чистоты уносит уверенный мусор в карантин, ничего не удаляя навсегда.</p></div></div>'
 +'<div class="panel" style="max-width:660px"><h4>Канал релизов</h4>'
 +'<div class="stat"><span>Установлено</span><b>'+u.cur+'</b></div><div class="stat"><span>Доступно</span><b style="color:var(--amber)">'+(u.avail||"—")+'</b></div><div class="stat"><span>Проверено в тест-профиле</span><b style="color:var(--ok)">да · devtest</b></div>'
 +(u.progress>0&&u.progress<100?'<div class="progress"><i style="width:'+u.progress+'%"></i></div><p class="mini">Агент чистоты и установка… '+u.progress+'%</p>':"")
 +'<div class="dfoot"><button class="btn pri" data-a="do-update" '+(!u.avail||u.progress>0?"disabled":"")+'>Обновить до '+(u.avail||"—")+'</button><button class="btn" data-a="check-update">Проверить</button></div>'
 +'<p class="mini" style="margin-top:12px">Библиотека ядра обновляется умно: новое копируется, устаревшее обновляется, изменённое вами сохраняется с пометкой. Журнал опыта не трогается никогда.</p></div>';}
function docsPage(){return '<div class="pagehead"><div><h1><span class="pulse"></span>Справочники</h1><p>Правила, по которым ядро и контролёр принимают решения.</p></div></div>'
 +'<div class="grid">'+DOCS.map(function(d,i){return '<article class="card" style="--i:'+i+'"><div class="hd"><h3>'+esc(d[0])+'</h3></div><p class="desc">'+esc(d[1])+'</p><p class="desc" style="font-size:12px">'+esc(d[2].slice(0,140))+'…</p><div class="ft"><button class="btn sm" data-a="doc" data-v="'+i+'">Читать</button></div></article>';}).join("")+'</div>';}
function renderLayer(){let h="";
 if(S.drawer)h+='<div class="scrim" data-a="close"></div>'+drawer();
 if(S.palette)h+='<div class="scrim" data-a="close"></div>'+palette();
 if(S.confirm)h+='<div class="scrim" data-a="close"></div><div class="modal"><h3>'+esc(S.confirm.title)+'</h3><p>'+esc(S.confirm.text)+'</p><div class="dfoot" style="border:none;padding:0;margin:0"><button class="btn danger" data-a="confirm-yes">'+esc(S.confirm.yes||"Удалить")+'</button><button class="btn" data-a="close">Отмена</button></div></div>';
 $("#layer").innerHTML=h;if(S.palette){const i=$("#palq");if(i)i.focus();}}
function drawer(){const d=S.drawer;
 if(d.type==="agent"||d.type==="new-agent"){const a=d.type==="agent"?S.agents.find(function(x){return x.id===d.id;}):{id:"",name:"",zone:"разработка",runtime:"any",conns:[],desc:"",rules:[],enabled:true};if(!a)return "";
 return '<aside class="drawer"><h2>'+(d.type==="agent"?esc(a.name):"Новый агент")+'</h2><p class="sub">'+(d.type==="agent"?"id "+esc(a.id)+" · зона "+esc(a.zone):"Карточка попадёт в ядро сразу после сохранения.")+'</p>'
 +'<form data-f="agent" data-id="'+(d.type==="agent"?esc(a.id):"")+'">'
 +'<div class="field"><label>Имя</label><input name="name" required value="'+esc(a.name)+'" placeholder="Например: Кодер"></div>'
 +'<div class="field"><label>id (латиницей)</label><input name="id" required value="'+esc(a.id)+'" '+(d.type==="agent"?"readonly":"")+' placeholder="coder"></div>'
 +'<div class="field"><label>Зона</label><input name="zone" required value="'+esc(a.zone)+'"></div>'
 +'<div class="field"><label>Рантайм</label><select name="runtime">'+["any","cloud","local"].map(function(r){return '<option '+(a.runtime===r?"selected":"")+'>'+r+'</option>';}).join("")+'</select></div>'
 +'<div class="field"><label>Коннекторы через запятую</label><input name="conns" value="'+esc(a.conns.join(", "))+'" placeholder="files, shell"></div>'
 +'<div class="field"><label>Описание</label><textarea name="desc" style="min-height:66px;font-family:inherit">'+esc(a.desc)+'</textarea></div>'
 +'<div class="field"><label>Правила — по строке</label><textarea name="rules">'+esc(a.rules.join("\n"))+'</textarea></div>'
 +'<div class="field" style="display:flex;align-items:center;gap:10px"><label style="margin:0">Включён</label><button type="button" class="sw '+(a.enabled?"on":"")+'" data-a="drawer-sw" role="switch" aria-checked="'+a.enabled+'"></button></div>'
 +'<div class="dfoot"><button class="btn pri" type="submit">Сохранить</button>'+(d.type==="agent"?'<button class="btn" type="button" data-a="export-agent" data-v="'+esc(a.id)+'">.md</button><button class="btn danger" type="button" data-a="del-agent" data-v="'+esc(a.id)+'">Удалить</button>':"")+'<button class="btn" type="button" data-a="close">Закрыть</button></div></form></aside>';}
 if(d.type==="skill"||d.type==="new-skill"){const s=d.type==="skill"?S.skills.find(function(x){return x.id===d.id;}):{id:"",name:"",trigger:"",body:"",enabled:true};if(!s)return "";
 return '<aside class="drawer"><h2>'+(d.type==="skill"?esc(s.name):"Новый навык")+'</h2><p class="sub">Навык подмешивается в промпт, когда запрос совпадает с триггером.</p>'
 +'<form data-f="skill" data-id="'+(d.type==="skill"?esc(s.id):"")+'">'
 +'<div class="field"><label>Имя</label><input name="name" required value="'+esc(s.name)+'"></div>'
 +'<div class="field"><label>id</label><input name="id" required value="'+esc(s.id)+'" '+(d.type==="skill"?"readonly":"")+'></div>'
 +'<div class="field"><label>Триггеры через запятую</label><input name="trigger" required value="'+esc(s.trigger)+'"></div>'
 +'<div class="field"><label>Шаги (SKILL.md)</label><textarea name="body">'+esc(s.body)+'</textarea></div>'
 +'<div class="dfoot"><button class="btn pri" type="submit">Сохранить</button><button class="btn" type="button" data-a="close">Закрыть</button></div></form></aside>';}
 if(d.type==="task"){return '<aside class="drawer"><h2>Новая задача · '+esc(S.project)+'</h2><p class="sub">Задача попадёт в backlog.json этого проекта.</p>'
 +'<form data-f="task"><div class="field"><label>Название</label><input name="title" required placeholder="Что нужно сделать"></div>'
 +'<div class="field"><label>Приоритет</label><select name="pri">'+["P0","P1","P2","P3"].map(function(p){return '<option '+(p==="P2"?"selected":"")+'>'+p+'</option>';}).join("")+'</select></div>'
 +'<div class="field"><label>Статус</label><select name="status"><option value="todo">осталось</option><option value="doing">в работе</option><option value="done">готово</option></select></div>'
 +'<div class="field"><label>Заметка</label><textarea name="note" style="min-height:70px;font-family:inherit"></textarea></div>'
 +'<div class="dfoot"><button class="btn pri" type="submit">Создать</button><button class="btn" type="button" data-a="close">Отмена</button></div></form></aside>';}
 if(d.type==="root"){return '<aside class="drawer"><h2>Разрешить папку</h2><p class="sub">Агент читает и правит файлы только внутри разрешённых папок.</p>'
 +'<form data-f="root"><div class="field"><label>Путь</label><input name="path" required value="D:/XR/" placeholder="D:/XR/Project"></div>'
 +'<div class="field" style="display:flex;gap:10px;align-items:center"><label style="margin:0">Запись</label><input type="checkbox" name="write" style="width:auto"></div>'
 +'<div class="dfoot"><button class="btn pri" type="submit">Разрешить</button><button class="btn" type="button" data-a="close">Отмена</button></div></form></aside>';}
 if(d.type==="view"){return '<aside class="drawer"><h2>Сохранить вид</h2><p class="sub">Текущие поиск, фильтры и сортировка станут быстрым видом.</p>'
 +'<form data-f="view"><div class="field"><label>Название</label><input name="name" required placeholder="Например: качество local"></div>'
 +'<div class="dfoot"><button class="btn pri" type="submit">Сохранить</button><button class="btn" type="button" data-a="close">Отмена</button></div></form></aside>';}
 if(d.type==="delview"){return '<aside class="drawer"><h2>Удалить вид</h2><p class="sub">Выберите вид, который больше не нужен.</p><div class="rows">'+S.views.map(function(v,i){return '<div class="row"><span class="nm">'+esc(v.name)+'</span><span class="meta">'+esc(v.zone)+' · '+esc(v.runtime)+' · '+esc(v.sort)+'</span><button class="btn danger sm" data-a="view-del" data-v="'+i+'">Удалить</button></div>';}).join("")+'</div><div class="dfoot"><button class="btn" data-a="close">Закрыть</button></div></aside>';}
 if(d.type==="doc"){const x=DOCS[d.i];return '<aside class="drawer"><h2>'+esc(x[0])+'</h2><p class="sub">'+esc(x[1])+'</p><pre style="white-space:pre-wrap;font:12.5px/1.75 ui-monospace,Consolas,monospace;color:var(--muted)">'+esc(x[2])+'</pre><div class="dfoot"><button class="btn" data-a="close">Закрыть</button></div></aside>';}
 return "";}
function palItems(){const q=palQ.toLowerCase();const it=[];
 TABS.forEach(function(t){it.push({label:"Вкладка: "+t[1],k:"tab",run:function(){S.page="hub";S.tab=t[0];S.search="";}});});
 [["backlog","Бэклог проекта"],["conn","Подключения"],["upd","Обновление"],["docs","Справочники"]].forEach(function(p){it.push({label:"Страница: "+p[1],k:"page",run:function(){S.page=p[0];S.search="";}});});
 PROJECTS.forEach(function(p){it.push({label:"Проект: "+p,k:"project",run:function(){S.project=p;}});});
 S.agents.forEach(function(a){it.push({label:"Агент: "+a.name,k:a.id,run:function(){S.page="hub";S.tab="agents";S.drawer={type:"agent",id:a.id};}});});
 S.skills.forEach(function(s){it.push({label:"Навык: "+s.name,k:s.id,run:function(){S.page="hub";S.tab="skills";S.drawer={type:"skill",id:s.id};}});});
 it.push({label:"Действие: новый агент",k:"new",run:function(){S.drawer={type:"new-agent"};}});
 it.push({label:"Действие: новый навык",k:"skill",run:function(){S.drawer={type:"new-skill"};}});
 it.push({label:"Действие: новая задача",k:"task",run:function(){S.drawer={type:"task"};}});
 it.push({label:"Действие: проверить Ollama",k:"ping",run:ping});
 it.push({label:"Действие: выгрузить датасет",k:"dataset",run:exportDs});
 return it.filter(function(x){return !q||(x.label+" "+x.k).toLowerCase().indexOf(q)>=0;}).slice(0,12);}
function palette(){const it=palItems();palSel=Math.min(palSel,Math.max(0,it.length-1));
 return '<div class="palette"><input id="palq" data-i="palq" placeholder="Команда, агент, навык, вкладка…" value="'+esc(palQ)+'">'
 +'<div class="res">'+(it.map(function(x,i){return '<div class="pres '+(i===palSel?"sel":"")+'" data-a="pal-run" data-v="'+i+'"><span>'+esc(x.label)+'</span><span class="k">'+esc(x.k)+'</span></div>';}).join("")||'<div class="empty" style="border:none">Ничего не найдено.</div>')+'</div></div>';}
function renderToasts(){$("#toasts").innerHTML=toasts.map(function(t){return '<div class="toast '+t.kind+'"><span style="flex:1">'+esc(t.msg)+'</span>'+(t.undo?'<button data-a="undo">Отменить</button>':"")+'<button data-a="toast-x" data-v="'+t.id+'" style="color:var(--dim)">✕</button></div>';}).join("");}
function render(){renderTop();renderSide();renderMain();renderLayer();renderToasts();save();}
function ping(){toast("Проверяю Ollama на 127.0.0.1:11434…");setTimeout(function(){S.localUp=true;save();render();toast("Ollama доступна: "+S.models.local.models.filter(function(m){return m[2];}).length+" моделей загружено.");},650);}
function exportDs(){const rows=S.journal.filter(function(j){return j.outcome==="ok";}).map(function(j){return JSON.stringify({instruction:j.task,output:j.note,role:j.role,project:j.project});});download("streamxr-dataset.jsonl",rows.join("\n")+"\n","application/jsonl");toast("Датасет выгружен: "+rows.length+" успешных записей.");}
function pull(id){if(S.pulls[id]!==undefined)return;S.pulls[id]=0;render();
 if(timers[id])clearInterval(timers[id]);
 timers[id]=setInterval(function(){S.pulls[id]=Math.min(100,S.pulls[id]+Math.round(7+Math.random()*13));
 if(S.pulls[id]>=100){clearInterval(timers[id]);delete timers[id];delete S.pulls[id];const m=S.models.local.models.find(function(x){return x[0]===id;});if(m)m[2]=true;save();render();toast("Модель загружена: "+id);}
 else{save();renderMain();renderTop();}},420);}
function doUpdate(){if(S.update.progress>0)return;S.update.progress=4;render();
 if(timers.upd)clearInterval(timers.upd);
 timers.upd=setInterval(function(){S.update.progress=Math.min(100,S.update.progress+Math.round(9+Math.random()*13));renderMain();
 if(S.update.progress>=100){clearInterval(timers.upd);delete timers.upd;setTimeout(function(){const old=S.update.cur;S.update.cur=S.update.avail;S.update.avail=null;S.update.progress=0;save();render();toast("Установлено "+S.update.cur+" (было "+old+"). Чистота: в карантин 0, сомнительных 0. Откат доступен.");},420);}},300);}
function confirmThen(title,text,fn,yes){if(S.autonomy==="careful"){S.confirm={title:title,text:text,fn:fn,yes:yes};renderLayer();}else fn();}
document.addEventListener("click",function(e){const el=e.target.closest("[data-a]");if(!el)return;const a=el.dataset.a,v=el.dataset.v;
 if(a==="mode"){S.mode=v;S.zone="all";render();toast("Режим «"+MODES[v].label+"»: "+MODES[v].hint);}
 else if(a==="project"){S.project=v;S.search="";render();toast("Проект: "+v+" · бэклог и журнал свои.");}
 else if(a==="page"){S.page=v;S.search="";render();}
 else if(a==="tab"){S.page="hub";S.tab=v;S.search="";S.sel=[];render();}
 else if(a==="runtime"){S.runtime=v;renderMain();}
 else if(a==="view"){S.view=S.view==="grid"?"list":"grid";renderMain();}
 else if(a==="selmode"){S.selMode=!S.selMode;S.sel=[];renderMain();}
 else if(a==="sel-clear"){S.sel=[];renderMain();}
 else if(a==="clear-filters"){S.search="";S.zone="all";S.runtime="all";S.blPri="all";renderMain();}
 else if(a==="refresh"){S.syncAt=new Date().toLocaleTimeString("ru-RU");save();render();toast("Ядро перечитано: агентов "+S.agents.length+", навыков "+S.skills.length+".");}
 else if(a==="toggle"){const x=S.agents.find(function(y){return y.id===v;});mutate((x.enabled?"Выключен ":"Включён ")+x.name,function(){x.enabled=!x.enabled;});}
 else if(a==="toggle-skill"){const x=S.skills.find(function(y){return y.id===v;});mutate((x.enabled?"Выключен ":"Включён ")+x.name,function(){x.enabled=!x.enabled;});}
 else if(a==="edit-agent"){S.drawer={type:"agent",id:v};renderLayer();}
 else if(a==="new-agent"){S.drawer={type:"new-agent"};renderLayer();}
 else if(a==="export-agent"){const x=S.agents.find(function(y){return y.id===v;});download(x.id+".md",agentMd(x),"text/markdown");toast("Экспортирован "+x.id+".md");}
 else if(a==="del-agent"){confirmThen("Удалить агента?","Карточка уйдёт из ядра. Отменить можно тостом.",function(){const x=S.agents.find(function(y){return y.id===v;});mutate("Удалён "+x.name,function(){S.agents=S.agents.filter(function(y){return y.id!==v;});S.agents.forEach(function(y,i){y.order=i;});S.drawer=null;},"danger");},"Удалить");}
 else if(a==="bulk-on"){mutate("Включено "+S.sel.length+" агентов",function(){S.agents.forEach(function(x){if(S.sel.indexOf(x.id)>=0)x.enabled=true;});S.sel=[];});}
 else if(a==="bulk-off"){mutate("Выключено "+S.sel.length+" агентов",function(){S.agents.forEach(function(x){if(S.sel.indexOf(x.id)>=0)x.enabled=false;});S.sel=[];});}
 else if(a==="bulk-del"){confirmThen("Удалить выбранных?","Будет удалено агентов: "+S.sel.length+". Откат доступен тостом.",function(){const n=S.sel.length;mutate("Удалено "+n+" агентов",function(){S.agents=S.agents.filter(function(x){return S.sel.indexOf(x.id)<0;});S.agents.forEach(function(x,i){x.order=i;});S.sel=[];},"danger");});}
 else if(a==="reset-agents"){confirmThen("Восстановить штатных?","Ваши агенты будут заменены штатным набором.",function(){mutate("Восстановлены штатные агенты",function(){S.agents=JSON.parse(JSON.stringify(AGENTS));S.sel=[];});},"Восстановить");}
 else if(a==="import"){$("#mdfile").click();}
 else if(a==="new-skill"){S.drawer={type:"new-skill"};renderLayer();}
 else if(a==="edit-skill"){S.drawer={type:"skill",id:v};renderLayer();}
 else if(a==="del-skill"){confirmThen("Удалить навык?","Навык перестанет подмешиваться в промпт.",function(){const x=S.skills.find(function(y){return y.id===v;});mutate("Удалён навык "+x.name,function(){S.skills=S.skills.filter(function(y){return y.id!==v;});S.drawer=null;},"danger");});}
 else if(a==="learn-skills"){const good=S.journal.filter(function(j){return j.outcome==="ok";}).slice(-4);let made=0;
 good.forEach(function(j){const id="exp-"+j.id;if(S.skills.some(function(s){return s.id===id;}))return;made++;});
 if(!made){toast("Новых навыков из опыта нет: успехи уже разобраны.","warn");}
 else mutate("Создано навыков из опыта: "+made,function(){good.forEach(function(j){const id="exp-"+j.id;if(S.skills.some(function(s){return s.id===id;}))return;
 const trig=j.task.toLowerCase().split(/[^a-zа-я0-9]+/i).filter(function(w){return w.length>4;}).slice(0,3).join(", ")||"опыт";
 S.skills.push({id:id,name:"Опыт: "+j.task,trigger:trig,body:j.note,enabled:true,uses:0});});});}
 else if(a==="conn"){const on=!S.conn[v];mutate((on?"Подключён ":"Отключён ")+v,function(){S.conn[v]=on;});}
 else if(a==="root-write"){mutate("Права папки изменены",function(){S.roots[+v].write=!S.roots[+v].write;});}
 else if(a==="root-del"){confirmThen("Убрать папку?","Агент потеряет доступ до нового разрешения.",function(){mutate("Папка убрана",function(){S.roots.splice(+v,1);},"danger");});}
 else if(a==="add-root"){S.drawer={type:"root"};renderLayer();}
 else if(a==="ping"){ping();}
 else if(a==="pull"){pull(v);}
 else if(a==="test-key"){toast("Ключ "+S.models[v].label+" проверен: ответ 200, лимиты в норме.");}
 else if(a==="rate"){const parts=v.split("|");const x=S.journal.find(function(y){return y.id===parts[0];});mutate("Оценка учтена: "+(parts[1]==="ok"?"успех":"провал"),function(){x.outcome=x.outcome===parts[1]?null:parts[1];});}
 else if(a==="export-ds"){exportDs();}
 else if(a==="bl-toggle"){S.blOpen[v]=!S.blOpen[v];save();renderMain();}
 else if(a==="bl-pri"){S.blPri=v;renderMain();}
 else if(a==="bl-cycle"){const t=tasks().find(function(x){return x.id===v;});const next=t.status==="todo"?"doing":t.status==="doing"?"done":"todo";mutate("Задача "+v+" → "+(next==="done"?"готово":next==="doing"?"в работе":"осталось"),function(){t.status=next;});}
 else if(a==="bl-del"){confirmThen("Удалить задачу?","Задача уйдёт из бэклога проекта. Откат доступен.",function(){mutate("Удалена задача "+v,function(){S.backlogs[S.project]=tasks().filter(function(x){return x.id!==v;});},"danger");});}
 else if(a==="new-task"){S.drawer={type:"task"};renderLayer();}
 else if(a==="bl-sync"){S.syncAt=new Date().toLocaleTimeString("ru-RU");save();render();toast("Сверено с backlog.json проекта "+S.project+".");}
 else if(a==="bl-export"){download(S.project+"-backlog.json",JSON.stringify({tasks:tasks()},null,2),"application/json");toast("Бэклог выгружен: "+tasks().length+" задач.");}
 else if(a==="do-update"){doUpdate();}
 else if(a==="check-update"){S.update.avail=S.update.avail||"0.1.73";save();render();toast("Канал проверен: доступно "+S.update.avail);}
 else if(a==="doc"){S.drawer={type:"doc",i:+v};renderLayer();}
 else if(a==="palette"){S.palette=true;palQ="";palSel=0;renderLayer();}
 else if(a==="pal-run"){const x=palItems()[+v];if(x){S.palette=false;x.run();render();}}
 else if(a==="view-del"){mutate("Вид удалён",function(){S.views.splice(+v,1);S.drawer=null;});}
 else if(a==="close"){S.drawer=null;S.palette=false;S.confirm=null;renderLayer();}
 else if(a==="confirm-yes"){const f=S.confirm.fn;S.confirm=null;f();}
 else if(a==="undo"){undo();}
 else if(a==="toast-x"){toasts=toasts.filter(function(t){return t.id!==+v;});renderToasts();}
 else if(a==="drawer-sw"){const on=el.classList.contains("on")?false:true;el.classList.toggle("on",on);el.setAttribute("aria-checked",on);}
 else if(a==="reset-all"){confirmThen("Сбросить концепт?","Все изменения в демо-контуре вернутся к исходным.",function(){try{localStorage.removeItem(KEY);}catch(e){}S=seed();render();toast("Концепт сброшен к исходным данным.","warn");},"Сбросить");}
});
document.addEventListener("input",function(e){const el=e.target.closest("[data-i]");if(!el)return;const k=el.dataset.i;
 if(k==="search"){S.search=el.value;renderMain();}
 else if(k==="palq"){palQ=el.value;palSel=0;const r=$("#layer .res");if(r){const it=palItems();r.innerHTML=it.map(function(x,i){return '<div class="pres '+(i===palSel?"sel":"")+'" data-a="pal-run" data-v="'+i+'"><span>'+esc(x.label)+'</span><span class="k">'+esc(x.k)+'</span></div>';}).join("")||'<div class="empty" style="border:none">Ничего не найдено.</div>';}}});
document.addEventListener("change",function(e){const el=e.target.closest("[data-i]");if(!el)return;const k=el.dataset.i,v=el.value;
 if(k==="provider"){S.provider=v;render();toast("Провайдер: "+S.models[v].label+" · модель "+S.model[v]);}
 else if(k==="model"){S.model[S.provider]=v;render();toast("Рабочая модель: "+v);}
 else if(k==="autonomy"){S.autonomy=v;save();renderTop();toast("Автономность: "+(v==="careful"?"осторожный — удаления через подтверждение":v==="work"?"рабочий":"полный"),v==="full"?"warn":"");}
 else if(k==="zone"){S.zone=v;renderMain();}
 else if(k==="sort"){S.sort=v;renderMain();}
 else if(k==="workmodel"){const parts=v.split("|");S.model[parts[0]]=parts[1];S.provider=parts[0];save();render();toast("Рабочая модель "+parts[0]+": "+parts[1]);}
 else if(k==="sel"){const id=el.dataset.v;if(el.checked){if(S.sel.indexOf(id)<0)S.sel.push(id);}else S.sel=S.sel.filter(function(x){return x!==id;});renderMain();}
 else if(k==="views"){if(v==="__save"){S.drawer={type:"view"};renderLayer();}else if(v==="__del"){S.drawer={type:"delview"};renderLayer();}else if(v!==""){const w=S.views[+v];S.tab=w.tab;S.search=w.search;S.zone=w.zone;S.runtime=w.runtime;S.sort=w.sort;S.view=w.view;S.page="hub";render();toast("Вид «"+w.name+"» применён.");}el.value="";}});
document.addEventListener("submit",function(e){const f=e.target.closest("[data-f]");if(!f)return;e.preventDefault();const fd=new FormData(f),kind=f.dataset.f,id=f.dataset.id;
 if(kind==="agent"){const name=fd.get("name").trim(),nid=(fd.get("id")||"").trim().toLowerCase(),zone=fd.get("zone").trim(),runtime=fd.get("runtime"),conns=fd.get("conns").split(",").map(function(s){return s.trim();}).filter(Boolean),desc=fd.get("desc").trim(),rules=fd.get("rules").split("\n").map(function(s){return s.replace(/^[-•]\s*/,"").trim();}).filter(Boolean);
 if(!/^[a-z0-9\-]+$/.test(nid)){toast("id: только латиница, цифры и дефис.","danger");return;}
 const swb=f.querySelector('[data-a="drawer-sw"]');const en=swb?swb.classList.contains("on"):true;
 if(id){const a=S.agents.find(function(x){return x.id===id;});mutate("Сохранён "+name,function(){a.name=name;a.zone=zone;a.runtime=runtime;a.conns=conns;a.desc=desc;a.rules=rules;a.enabled=en;S.drawer=null;});}
 else{if(S.agents.some(function(x){return x.id===nid;})){toast("id уже занят: "+nid,"danger");return;}mutate("Создан агент "+name,function(){S.agents.push({id:nid,name:name,zone:zone,runtime:runtime,conns:conns,desc:desc,rules:rules,enabled:en,order:S.agents.length});S.drawer=null;});}}
 else if(kind==="skill"){const name=fd.get("name").trim(),sid=(fd.get("id")||"").trim().toLowerCase(),trigger=fd.get("trigger").trim(),body=fd.get("body").trim();
 if(!/^[a-z0-9\-]+$/.test(sid)){toast("id: только латиница, цифры и дефис.","danger");return;}
 if(id){const s=S.skills.find(function(x){return x.id===id;});mutate("Сохранён навык "+name,function(){s.name=name;s.trigger=trigger;s.body=body;S.drawer=null;});}
 else{if(S.skills.some(function(x){return x.id===sid;})){toast("id уже занят: "+sid,"danger");return;}mutate("Создан навык "+name,function(){S.skills.push({id:sid,name:name,trigger:trigger,body:body,enabled:true,uses:0});S.drawer=null;});}}
 else if(kind==="task"){const title=fd.get("title").trim(),pri=fd.get("pri"),status=fd.get("status"),note=fd.get("note").trim();
 const pre=S.project==="StreamXR"?"B":"I";let n=1;while(tasks().some(function(t){return t.id===pre+String(n).padStart(2,"0");}))n++;
 const nid=pre+String(n).padStart(2,"0");mutate("Создана задача "+nid,function(){tasks().push({id:nid,title:title,pri:pri,status:status,note:note,order:tasks().length});S.drawer=null;S.page="backlog";});}
 else if(kind==="root"){const path=fd.get("path").trim().replace(/\\/g,"/"),write=!!fd.get("write");
 if(S.roots.some(function(r){return r.path===path;})){toast("Папка уже разрешена.","warn");return;}mutate("Разрешена папка "+path,function(){S.roots.push({path:path,write:write});S.drawer=null;});}
 else if(kind==="view"){const name=fd.get("name").trim();mutate("Вид «"+name+"» сохранён",function(){S.views.push({name:name,tab:S.tab,search:S.search,zone:S.zone,runtime:S.runtime,sort:S.sort,view:S.view});S.drawer=null;});}});
$("#mdfile").addEventListener("change",function(e){const file=e.target.files[0];if(!file)return;const rd=new FileReader();
 rd.onload=function(){const text=String(rd.result),lines=text.split(/\r?\n/);
 const name=(lines.find(function(l){return l.indexOf("# ")===0;})||"# "+file.name.replace(/\.md$/,"")).slice(2).trim();
 const rules=lines.filter(function(l){return /^[-•]\s+/.test(l);}).map(function(l){return l.replace(/^[-•]\s+/,"").trim();});
 const desc=lines.filter(function(l){return l.trim()&&l.indexOf("#")!==0&&!/^[-•]\s+/.test(l)&&l.slice(0,14).indexOf(":")<0;}).join(" ").trim()||("Импортирован из "+file.name);
 let id=file.name.replace(/\.md$/,"").toLowerCase().replace(/[^a-z0-9\-]/g,"-");if(S.agents.some(function(a){return a.id===id;}))id=id+"-"+Date.now()%1000;
 mutate("Импортирован агент "+name,function(){S.agents.push({id:id,name:name,zone:"импорт",runtime:"any",conns:[],desc:desc,rules:rules.length?rules:["Читать файл перед правкой."],enabled:true,order:S.agents.length});S.page="hub";S.tab="agents";});};
 rd.readAsText(file);e.target.value="";});
let dragId=null;
document.addEventListener("dragstart",function(e){const c=e.target.closest("[data-drag]");if(!c)return;dragId=c.dataset.drag;e.dataTransfer.effectAllowed="move";try{e.dataTransfer.setData("text/plain",dragId);}catch(_){}});
document.addEventListener("dragover",function(e){const c=e.target.closest("[data-card]");if(!c||!dragId)return;e.preventDefault();c.classList.add("dragover");});
document.addEventListener("dragleave",function(e){const c=e.target.closest("[data-card]");if(c)c.classList.remove("dragover");});
document.addEventListener("drop",function(e){const c=e.target.closest("[data-card]");document.querySelectorAll(".dragover").forEach(function(x){x.classList.remove("dragover");});
 if(!c||!dragId||c.dataset.card===dragId){dragId=null;return;}e.preventDefault();const target=c.dataset.card,moving=dragId;
 mutate("Порядок агентов изменён",function(){const arr=S.agents.slice().sort(function(a,b){return a.order-b.order;});const from=arr.findIndex(function(a){return a.id===moving;}),to=arr.findIndex(function(a){return a.id===target;});const m=arr.splice(from,1)[0];arr.splice(to,0,m);arr.forEach(function(a,i){a.order=i;});S.agents=arr;});dragId=null;});
document.addEventListener("keydown",function(e){
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();S.palette=!S.palette;palQ="";palSel=0;renderLayer();return;}
 if(e.key==="Escape"){if(S.palette||S.drawer||S.confirm){S.palette=false;S.drawer=null;S.confirm=null;renderLayer();}return;}
 if(S.palette){const it=palItems();
 if(e.key==="ArrowDown"){e.preventDefault();palSel=Math.min(it.length-1,palSel+1);renderLayer();}
 else if(e.key==="ArrowUp"){e.preventDefault();palSel=Math.max(0,palSel-1);renderLayer();}
 else if(e.key==="Enter"){e.preventDefault();const x=it[palSel];if(x){S.palette=false;x.run();render();}}return;}
 if(e.key==="/"&&["INPUT","TEXTAREA","SELECT"].indexOf(document.activeElement.tagName)<0){e.preventDefault();S.page="hub";render();const q=$("#q");if(q)q.focus();}
 if(e.altKey&&["1","2","3","4","5"].indexOf(e.key)>=0){e.preventDefault();S.page="hub";S.tab=TABS[+e.key-1][0];S.search="";render();}});
render();
toast("Концепт загружен: "+S.agents.length+" агентов, "+modelCount()+" моделей, "+S.skills.length+" навыков. Ctrl+K — палитра.");
</script>
</body>
</html>
"""

OUT.write_text(HTML, encoding="utf-8")
print("Записан: " + str(OUT) + "  (" + str(len(HTML)) + " символов)")

start = HTML.rindex("<script>") + len("<script>")
end = HTML.rindex("</script>")
js = HTML[start:end]
tmp = ROOT / "_concept_syntax_check.js"
tmp.write_text(js, encoding="utf-8")

node = shutil.which("node")
if node:
    r = subprocess.run([node, "--check", str(tmp)], capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("СИНТАКСИС JS НЕ ПРОШЁЛ — браузер не открываю. Ошибка:")
        print((r.stdout or "") + (r.stderr or ""))
        sys.exit(1)
    print("node --check: синтаксис JS корректен.")
else:
    print("node не найден — проверка синтаксиса пропущена.")
tmp.unlink(missing_ok=True)

webbrowser.open(OUT.as_uri())
print("Открыт в браузере. Если вкладка уже была открыта — нажмите Ctrl+F5.")