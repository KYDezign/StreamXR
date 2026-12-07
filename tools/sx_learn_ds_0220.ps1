$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.22.0'
$log="$env:USERPROFILE\Desktop\sx_learn_ds_0220.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX LEARN DS 0.22.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"
$ui="$repo\frontend\src"

Say "--- 1 НАВИГАЦИЯ В DESKTOP ---"
$nav = @"
// learning_nav.rs — ссылка на место в Figma ведёт в Desktop, браузер только по согласию.
use serde_json::{json, Value};

pub struct Target { pub kind: String, pub key: String, pub node: String }

pub fn classify(url: &str) -> Result<Target, String> {
    let t = url.trim();
    if t.is_empty() || t.len() > 600 { return Err("Пустая или слишком длинная ссылка.".into()); }
    let parsed = tauri::Url::parse(t).map_err(|_| "Некорректная ссылка.")?;
    if parsed.scheme() != "https" { return Err("Нужна ссылка https://".into()); }
    if !parsed.username().is_empty() || parsed.password().is_some() || parsed.port().is_some() {
        return Err("Ссылка не должна содержать учётные данные или порт.".into());
    }
    let host = parsed.host_str().unwrap_or("").to_ascii_lowercase();
    let segs: Vec<&str> = parsed.path().split('/').filter(|s| !s.is_empty()).collect();
    let mut kind = String::from("web");
    let mut key = String::new();
    if host == "figma.com" || host == "www.figma.com" {
        if segs.len() >= 2 && (segs[0] == "design" || segs[0] == "file") {
            kind = String::from("file"); key = segs[1].to_string();
        } else if segs.len() >= 3 && segs[0] == "community" && segs[1] == "file" {
            kind = String::from("community"); key = segs[2].to_string();
        }
    }
    let mut node = String::new();
    for (k, v) in parsed.query_pairs() {
        if k == "node-id" { node = v.replace('-', ":"); }
    }
    Ok(Target { kind, key, node })
}

pub fn desktop_uri(t: &Target) -> String {
    if t.node.is_empty() { format!("figma://file/{}", t.key) }
    else { format!("figma://file/{}?node-id={}", t.key, t.node.replace(':', "-")) }
}

pub fn desktop_running() -> bool {
    let mut cmd = std::process::Command::new("tasklist");
    cmd.args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    match cmd.output() {
        Ok(o) => String::from_utf8_lossy(&o.stdout).contains("Figma.exe"),
        Err(_) => false,
    }
}

fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain(std::iter::once(0)).collect() }

fn shell_open(target: &str) -> Result<(), String> {
    #[cfg(windows)]
    {
        use windows::core::PCWSTR;
        use windows::Win32::UI::Shell::ShellExecuteW;
        use windows::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;
        let op = wide("open");
        let file = wide(target);
        let code = unsafe {
            ShellExecuteW(None, PCWSTR(op.as_ptr()), PCWSTR(file.as_ptr()),
                          PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL)
        };
        if code.0 as isize <= 32 { return Err(format!("Система не открыла ссылку (код {}).", code.0 as isize)); }
        Ok(())
    }
    #[cfg(not(windows))]
    { let _ = target; Err("Открытие доступно только в Windows.".into()) }
}

#[tauri::command]
pub(crate) fn learning_open(url: String) -> Result<Value, String> {
    let t = classify(&url)?;
    if t.kind == "web" {
        shell_open(url.trim())?;
        return Ok(json!({"opened":"browser","kind":"web"}));
    }
    if !desktop_running() {
        return Ok(json!({"opened":"none","needsConsent":true,"url":url.trim(),"kind":t.kind}));
    }
    let uri = desktop_uri(&t);
    shell_open(&uri)?;
    Ok(json!({"opened":"desktop","kind":t.kind,"key":t.key,"node":t.node,"uri":uri}))
}

#[tauri::command]
pub(crate) fn learning_open_browser(url: String) -> Result<Value, String> {
    classify(&url)?;
    shell_open(url.trim())?;
    Ok(json!({"opened":"browser"}))
}

#[cfg(test)]
mod nav_tests {
    use super::{classify, desktop_uri};

    #[test]
    fn design_link_becomes_desktop_uri_with_node() {
        let t = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp?node-id=12-2#receipt-abc").unwrap();
        assert_eq!(t.kind, "file");
        assert_eq!(t.node, "12:2");
        assert_eq!(desktop_uri(&t), "figma://file/z9bAMml3g1czzOJMVXsZNp?node-id=12-2");
    }

    #[test]
    fn community_link_becomes_desktop_uri() {
        let t = classify("https://www.figma.com/community/file/1484548529005244626").unwrap();
        assert_eq!(t.kind, "community");
        assert_eq!(desktop_uri(&t), "figma://file/1484548529005244626");
    }

    #[test]
    fn documentation_stays_browser() {
        let t = classify("https://help.figma.com/hc/en-us/articles/31289464393751").unwrap();
        assert_eq!(t.kind, "web");
    }

    #[test]
    fn lookalike_host_rejected_as_figma() {
        let t = classify("https://figma.com.example.com/design/AbC").unwrap();
        assert_eq!(t.kind, "web");
    }

    #[test]
    fn plain_http_rejected() {
        assert!(classify("http://figma.com/design/AbC").is_err());
    }
}
"@
Wr "$src\learning_nav.rs" $nav
Say "  learning_nav.rs записан"
$lp="$src\lib.rs"; Bk $lp
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch '(?m)^mod learning_nav;'){
  $m=[regex]::Match($t,'(?m)^mod core_gate;')
  if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod learning_nav;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::lesson_review,'
  if($t -notmatch 'learning_nav::learning_open'){
    if($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            learning_nav::learning_open, learning_nav::learning_open_browser,"); Say "  команды зарегистрированы" }
    else { Say "STOP: якорь команд"; $ok=$false }
  }
}

Say ""
Say "--- 2 DS-СТИЛИ ОБУЧЕНИЯ ---"
$css = @"
.sx-learn{
  --bg:#0a0e15; --surface:#111825; --surface2:#16203200; --raise:#1a2436;
  --line:rgba(150,180,255,.14); --line2:rgba(150,180,255,.30);
  --text:#e9eefb; --muted:#8ea4c9; --dim:#61748f;
  --teal:#2fe0cd; --blue:#5b8cff; --violet:#a78bfa;
  --ok:#4ade80; --warn:#fbbf24; --bad:#fb7185;
  --r:12px; --r-sm:8px;
  display:flex; flex-direction:column; gap:14px;
  color:var(--text); font-size:13px; line-height:1.5;
}
.sx-learn *{box-sizing:border-box}
.sx-learn ::-webkit-scrollbar{width:10px;height:10px}
.sx-learn ::-webkit-scrollbar-track{background:#0c121c;border-radius:8px}
.sx-learn ::-webkit-scrollbar-thumb{background:linear-gradient(180deg,#2b3d5c,#1d2a40);border-radius:8px;border:2px solid #0c121c}
.sx-learn ::-webkit-scrollbar-thumb:hover{background:linear-gradient(180deg,var(--teal),var(--blue))}

.sx-head{display:flex;align-items:center;gap:12px;flex-wrap:wrap;
  padding:14px 16px;border:1px solid var(--line);border-radius:var(--r);
  background:linear-gradient(135deg,#121b2b 0%,#0e1522 60%,#131d2e 100%)}
.sx-head h4{margin:0;font-size:16px;font-weight:650;letter-spacing:.2px}
.sx-head .sx-spacer{flex:1 1 auto}
.sx-state{display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border-radius:999px;
  font-size:11.5px;font-weight:600;border:1px solid var(--line2);background:#0d1522}
.sx-state i{width:7px;height:7px;border-radius:50%;background:var(--dim);font-style:normal}
.sx-state.is-run i{background:var(--teal);box-shadow:0 0 0 3px rgba(47,224,205,.18);animation:sx-pulse 1.8s infinite}
.sx-state.is-idle i{background:var(--warn)}
@keyframes sx-pulse{0%,100%{opacity:1}50%{opacity:.45}}

.sx-btn{appearance:none;border:1px solid var(--line2);background:#131d2e;color:var(--text);
  padding:7px 14px;border-radius:var(--r-sm);font:inherit;font-size:12.5px;font-weight:550;
  cursor:pointer;transition:.16s ease;white-space:nowrap}
.sx-btn:hover:not(:disabled){border-color:var(--teal);background:#17253a;transform:translateY(-1px)}
.sx-btn:active:not(:disabled){transform:translateY(0)}
.sx-btn:disabled{opacity:.4;cursor:not-allowed}
.sx-btn.is-primary{background:linear-gradient(135deg,var(--teal),#22b8d8);color:#04202a;border-color:transparent;font-weight:700}
.sx-btn.is-primary:hover:not(:disabled){box-shadow:0 6px 18px -6px rgba(47,224,205,.6)}
.sx-btn.is-ghost{background:transparent}
.sx-btn.is-ok{border-color:rgba(74,222,128,.45);color:var(--ok)}
.sx-btn.is-bad{border-color:rgba(251,113,133,.45);color:var(--bad)}
.sx-btn.is-sm{padding:4px 10px;font-size:11.5px}

.sx-fields{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:900px){.sx-fields{grid-template-columns:1fr}}
.sx-field{display:flex;flex-direction:column;gap:6px}
.sx-field label{font-size:11px;text-transform:uppercase;letter-spacing:.7px;color:var(--muted);font-weight:600}
.sx-field .sx-row{display:flex;gap:8px}
.sx-input{flex:1;min-width:0;background:#0c121c;border:1px solid var(--line);color:var(--text);
  padding:9px 12px;border-radius:var(--r-sm);font:inherit;font-size:12.5px;transition:.16s}
.sx-input::placeholder{color:var(--dim)}
.sx-input:focus{outline:none;border-color:var(--teal);box-shadow:0 0 0 3px rgba(47,224,205,.12)}

.sx-tabs{display:flex;gap:2px;border-bottom:1px solid var(--line);overflow-x:auto}
.sx-tab{appearance:none;background:none;border:0;border-bottom:2px solid transparent;color:var(--muted);
  padding:10px 16px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;transition:.16s;white-space:nowrap}
.sx-tab:hover{color:var(--text)}
.sx-tab.is-on{color:var(--teal);border-bottom-color:var(--teal)}
.sx-tab .sx-count{display:inline-block;margin-left:7px;padding:1px 7px;border-radius:999px;
  background:#1b2740;font-size:11px;color:var(--muted)}
.sx-tab.is-on .sx-count{background:rgba(47,224,205,.16);color:var(--teal)}

.sx-toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.sx-chip{appearance:none;border:1px solid var(--line);background:#0e1624;color:var(--muted);
  padding:4px 11px;border-radius:999px;font:inherit;font-size:11.5px;cursor:pointer;transition:.16s}
.sx-chip:hover{color:var(--text);border-color:var(--line2)}
.sx-chip.is-on{background:rgba(91,140,255,.16);border-color:var(--blue);color:#cfe0ff}

.sx-list{display:flex;flex-direction:column;gap:10px;max-height:520px;overflow-y:auto;padding-right:4px}
.sx-card{border:1px solid var(--line);border-radius:var(--r);background:var(--surface);
  padding:12px 14px;transition:.16s}
.sx-card:hover{border-color:var(--line2);background:#141d2e}
.sx-card-top{display:flex;align-items:flex-start;gap:12px}
.sx-card-title{font-weight:620;font-size:13.5px;flex:1;min-width:0}
.sx-card-sub{color:var(--dim);font-size:11.5px;margin-top:3px;word-break:break-all}
.sx-badge{padding:3px 9px;border-radius:999px;font-size:11px;font-weight:650;white-space:nowrap;
  border:1px solid transparent}
.sx-badge.is-ok{background:rgba(74,222,128,.14);color:var(--ok);border-color:rgba(74,222,128,.3)}
.sx-badge.is-warn{background:rgba(251,191,36,.14);color:var(--warn);border-color:rgba(251,191,36,.3)}
.sx-badge.is-bad{background:rgba(251,113,133,.14);color:var(--bad);border-color:rgba(251,113,133,.3)}
.sx-badge.is-info{background:rgba(167,139,250,.14);color:var(--violet);border-color:rgba(167,139,250,.3)}

.sx-ring{width:46px;height:46px;border-radius:50%;flex:0 0 auto;display:grid;place-items:center;
  font-size:11.5px;font-weight:700;position:relative}
.sx-ring::after{content:'';position:absolute;inset:5px;border-radius:50%;background:var(--surface)}
.sx-ring span{position:relative;z-index:1}

.sx-link{appearance:none;background:none;border:0;padding:0;color:var(--blue);font:inherit;font-size:11.5px;
  cursor:pointer;text-align:left;word-break:break-all;text-decoration:none}
.sx-link:hover{color:var(--teal);text-decoration:underline}

.sx-crit{margin-top:10px;border-top:1px solid var(--line);padding-top:9px;display:grid;gap:5px}
.sx-crit-row{display:grid;grid-template-columns:18px 1fr;gap:8px;font-size:12px;align-items:start}
.sx-crit-row b{font-weight:600}
.sx-crit-mark{font-weight:700}
.sx-crit-mark.is-ok{color:var(--ok)}
.sx-crit-mark.is-bad{color:var(--bad)}
.sx-crit-val{color:var(--muted);font-size:11.5px}

.sx-todo{margin-top:9px;padding:9px 11px;border-radius:var(--r-sm);
  background:rgba(251,191,36,.07);border:1px solid rgba(251,191,36,.22)}
.sx-todo b{color:var(--warn);font-size:11.5px;display:block;margin-bottom:4px}
.sx-todo div{font-size:12px;color:var(--text)}

.sx-group{border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
.sx-group-head{display:flex;justify-content:space-between;align-items:center;gap:12px;
  padding:10px 14px;background:linear-gradient(90deg,#16203200,#182338);border-bottom:1px solid var(--line)}
.sx-group-head strong{font-size:13.5px}
.sx-group-head span{font-size:11.5px;color:var(--muted)}
.sx-group-body{padding:10px 14px;display:grid;gap:9px;max-height:400px;overflow-y:auto}

.sx-empty{padding:36px 20px;text-align:center;color:var(--dim);border:1px dashed var(--line);border-radius:var(--r)}
.sx-empty b{display:block;color:var(--muted);font-size:13px;margin-bottom:5px}

.sx-consent{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:11px 14px;
  border-radius:var(--r);background:rgba(251,191,36,.08);border:1px solid rgba(251,191,36,.3)}
.sx-consent span{flex:1;min-width:200px;font-size:12.5px}

.sx-note{font-size:11.5px;color:var(--dim)}
.sx-err{padding:9px 12px;border-radius:var(--r-sm);background:rgba(251,113,133,.1);
  border:1px solid rgba(251,113,133,.3);color:#ffc9d1;font-size:12.5px}
"@
Wr "$ui\LearningPanel.css" $css
Say "  LearningPanel.css записан"

Say ""
Say "--- 3 КОМПОНЕНТ НА DS ---"
$jsx = @"
import { useMemo, useState } from 'react';
import './LearningPanel.css';

const TABS = [
  { id: 'lessons', label: 'Уроки' },
  { id: 'sources', label: 'Источники' },
  { id: 'practice', label: 'Практика' },
  { id: 'review', label: 'Проверка' }
];

function editorOf(url) {
  const host = String(url || '').replace(/^https?:\/\//, '').split('/')[0].toLowerCase();
  if (host.endsWith('figma.com')) return 'Figma';
  if (host.endsWith('blender.org')) return 'Blender';
  if (host.endsWith('epicgames.com')) return 'Unreal Engine';
  if (host.endsWith('microsoft.com')) return 'Office';
  return host || 'Прочее';
}

function Ring({ percent }) {
  const p = Math.max(0, Math.min(100, percent || 0));
  const hue = p === 100 ? '#4ade80' : p >= 60 ? '#2fe0cd' : p > 0 ? '#fbbf24' : '#61748f';
  const style = { background: 'conic-gradient(' + hue + ' ' + (p * 3.6) + 'deg, #1b2740 0deg)' };
  return <div className="sx-ring" style={style}><span style={{ color: hue }}>{p}%</span></div>;
}

function Badge({ state }) {
  const map = {
    passed: ['is-ok', 'принято'], read: ['is-ok', 'прочитано'],
    queued: ['is-warn', 'в очереди'], unavailable: ['is-bad', 'недоступно'],
    locally_verified: ['is-info', 'проверено локально'], awaiting_mentor: ['is-warn', 'ожидает проверки']
  };
  const [cls, label] = map[state] || ['is-info', state || '—'];
  return <span className={'sx-badge ' + cls}>{label}</span>;
}

export default function LearningPanel({ lessons, sources, busy, onOpen, onShow, onReview, onAddSource }) {
  const [tab, setTab] = useState('lessons');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [expanded, setExpanded] = useState({});
  const [url, setUrl] = useState('');

  const lessonRows = lessons?.lessons ?? [];
  const sourceRows = sources?.sources ?? [];
  const notes = sources?.notes ?? [];
  const attempts = sources?.attempts ?? [];
  const requests = lessons?.requests ?? [];
  const reviews = lessons?.reviews ?? [];
  const pending = requests.filter(r => !reviews.some(v => v.source === r.source));

  const counts = {
    lessons: lessonRows.length,
    sources: sourceRows.length,
    practice: attempts.length,
    review: pending.length
  };

  const filteredSources = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sourceRows.filter(s => {
      if (filter === 'learned' && !notes.some(n => n.source === s.url)) return false;
      if (filter === 'failed' && s.state !== 'unavailable') return false;
      if (filter === 'queued' && s.state !== 'queued') return false;
      if (q && !((s.title || '') + ' ' + s.url).toLowerCase().includes(q)) return false;
      return true;
    });
  }, [sourceRows, notes, filter, query]);

  const groups = useMemo(() => {
    const g = {};
    filteredSources.forEach(s => {
      const k = editorOf(s.url);
      if (!g[k]) g[k] = [];
      g[k].push(s);
    });
    return g;
  }, [filteredSources]);

  const toggle = id => setExpanded(prev => ({ ...prev, [id]: !prev[id] }));

  return (
    <div className="sx-learn">
      <div className="sx-fields">
        <div className="sx-field">
          <label htmlFor="sx-src">Источник знаний · любой редактор</label>
          <div className="sx-row">
            <input id="sx-src" className="sx-input" type="url" value={url}
              placeholder="https://docs.blender.org/… или help.figma.com/…"
              onChange={e => setUrl(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && url.trim()) { onAddSource(url.trim()); setUrl(''); } }} />
            <button className="sx-btn is-primary" disabled={busy || !url.trim()}
              onClick={() => { onAddSource(url.trim()); setUrl(''); }}>Добавить</button>
          </div>
        </div>
        <div className="sx-field">
          <label>Что изучено</label>
          <div className="sx-row" style={{ alignItems: 'center', gap: 14 }}>
            <span className="sx-note">Уроков принято при 100%: <b style={{ color: '#4ade80' }}>{lessons?.accepted ?? 0}</b> из {lessons?.total ?? 0}</span>
            <span className="sx-note">Конспектов: <b>{sources?.counts?.notes ?? 0}</b></span>
            <span className="sx-note">Ждут твоей проверки: <b style={{ color: '#fbbf24' }}>{pending.length}</b></span>
          </div>
        </div>
      </div>

      <div className="sx-tabs" role="tablist">
        {TABS.map(t => (
          <button key={t.id} role="tab" aria-selected={tab === t.id}
            className={'sx-tab' + (tab === t.id ? ' is-on' : '')} onClick={() => setTab(t.id)}>
            {t.label}<span className="sx-count">{counts[t.id]}</span>
          </button>
        ))}
      </div>

      {tab === 'lessons' && (
        <div className="sx-list">
          {lessonRows.length === 0 && <div className="sx-empty"><b>Уроков пока нет</b>Добавь источник и нажми «Изучай» — курс начнёт разбор.</div>}
          {lessonRows.map(l => (
            <article className="sx-card" key={l.id}>
              <div className="sx-card-top">
                <Ring percent={l.score?.percent} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="sx-card-title">{l.technique}</div>
                  <div className="sx-card-sub">{l.id} · критериев {l.score?.passed ?? 0}/{l.score?.total ?? 0}</div>
                  {l.source && <button className="sx-link" onClick={() => onOpen(l.source)}>{l.source}</button>}
                </div>
                <Badge state={l.state} />
              </div>
              {(l.score?.todo ?? []).length > 0 && (
                <div className="sx-todo">
                  <b>Что нужно сделать</b>
                  {l.score.todo.map((r, i) => <div key={i}>{r.title}: нужно {r.expected}, сейчас {r.actual}</div>)}
                </div>
              )}
              {(l.score?.criteria ?? []).length > 0 && (
                <>
                  <button className="sx-btn is-ghost is-sm" style={{ marginTop: 9 }} onClick={() => toggle(l.id)}>
                    {expanded[l.id] ? 'Скрыть критерии' : 'Показать критерии'}
                  </button>
                  {expanded[l.id] && (
                    <div className="sx-crit">
                      {l.score.criteria.map(c => (
                        <div className="sx-crit-row" key={c.id}>
                          <span className={'sx-crit-mark ' + (c.ok ? 'is-ok' : 'is-bad')}>{c.ok ? '✓' : '✗'}</span>
                          <span><b>{c.title}</b><div className="sx-crit-val">ожидалось {c.expected} → получено {c.actual}</div></span>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}
            </article>
          ))}
        </div>
      )}

      {tab === 'sources' && (
        <>
          <div className="sx-toolbar">
            <input className="sx-input" style={{ maxWidth: 320 }} value={query}
              placeholder="Поиск по названию или адресу…" onChange={e => setQuery(e.target.value)} />
            {[['all', 'Все'], ['learned', 'Изучено'], ['failed', 'Недоступно'], ['queued', 'В очереди']].map(([k, label]) => (
              <button key={k} className={'sx-chip' + (filter === k ? ' is-on' : '')} onClick={() => setFilter(k)}>{label}</button>
            ))}
            <span className="sx-note">показано {filteredSources.length} из {sourceRows.length}</span>
          </div>
          {Object.keys(groups).length === 0 && <div className="sx-empty"><b>Ничего не найдено</b>Измени фильтр или запрос.</div>}
          {Object.keys(groups).sort().map(name => (
            <section className="sx-group" key={name}>
              <header className="sx-group-head">
                <strong>{name}</strong>
                <span>{groups[name].length} источников</span>
              </header>
              <div className="sx-group-body">
                {groups[name].slice(0, 40).map(s => {
                  const learned = notes.filter(n => n.source === s.url);
                  return (
                    <div className="sx-card" key={s.url} style={{ padding: '10px 12px' }}>
                      <div className="sx-card-top">
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="sx-card-title" style={{ fontSize: 13 }}>{s.title || s.url}</div>
                          <button className="sx-link" onClick={() => onOpen(s.url)}>{s.url}</button>
                          {s.diagnostic && <div className="sx-card-sub" style={{ color: '#fb7185' }}>{s.diagnostic}</div>}
                          <div className="sx-card-sub">
                            {learned.length ? 'Выучено: ' + learned.map(n => n.skill).join(' · ') : 'Темы не выделены'}
                          </div>
                        </div>
                        <Badge state={s.state} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </>
      )}

      {tab === 'practice' && (
        <div className="sx-list">
          {attempts.length === 0 && <div className="sx-empty"><b>Попыток нет</b>Практика появится после первого разбора источника.</div>}
          {attempts.map(a => (
            <article className="sx-card" key={a.id}>
              <div className="sx-card-top">
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="sx-card-title">{a.technique}</div>
                  <div className="sx-card-sub">{a.id} · ревизия {a.revision}</div>
                  {a.diagnostic && <div className="sx-card-sub">{a.diagnostic}</div>}
                </div>
                <Badge state={a.state} />
              </div>
              <div className="sx-toolbar" style={{ marginTop: 9 }}>
                <button className="sx-btn is-sm" disabled={busy} onClick={() => onShow(a.id)}>Показать в Figma</button>
                {a.source && <button className="sx-link" onClick={() => onOpen(a.source)}>Источник</button>}
              </div>
            </article>
          ))}
        </div>
      )}

      {tab === 'review' && (
        <div className="sx-list">
          {pending.length === 0 && <div className="sx-empty"><b>Всё проверено</b>Приёмы без механического экзамена появятся здесь.</div>}
          {pending.map(r => (
            <article className="sx-card" key={r.source}>
              <div className="sx-card-title">{r.skill}</div>
              {r.exercise && <div className="sx-card-sub" style={{ color: '#8ea4c9' }}>{r.exercise}</div>}
              <button className="sx-link" onClick={() => onOpen(r.source)}>{r.source}</button>
              <div className="sx-toolbar" style={{ marginTop: 9 }}>
                <button className="sx-btn is-ok is-sm" disabled={busy}
                  onClick={() => onReview(r.source, r.skill, 'approved')}>Подтверждаю</button>
                <button className="sx-btn is-bad is-sm" disabled={busy}
                  onClick={() => onReview(r.source, r.skill, 'rejected')}>Не подтверждено</button>
              </div>
            </article>
          ))}
          {reviews.length > 0 && (
            <div className="sx-card">
              <div className="sx-card-title" style={{ marginBottom: 7 }}>Твои решения</div>
              {reviews.map(v => (
                <div className="sx-crit-row" key={v.source}>
                  <span className={'sx-crit-mark ' + (v.decision === 'approved' ? 'is-ok' : 'is-bad')}>{v.decision === 'approved' ? '✓' : '✗'}</span>
                  <span>{v.skill}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
"@
Wr "$ui\LearningPanel.jsx" $jsx
Say "  LearningPanel.jsx записан"

Say ""
Say "--- 4 ПАНЕЛЬ КУРСА: ПЕРЕПИСАНА НА DS ---"
$fp="$ui\FigmaCourseProgress.jsx"; Bk $fp
$panel = @"
import { useCallback, useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { readKnowledge } from './readKnowledge.js';
import LessonJournal from './LessonJournal';
import LearningDynamics from './LearningDynamics';
import LiveLearningFlow from './LiveLearningFlow';
import LearningPanel from './LearningPanel';
import { summarizeFigmaCourse } from './figmaCourseArsenal.js';
import './LearningPanel.css';

async function reportData() {
  const [courseRead, registry, theory] = await Promise.allSettled([
    readKnowledge('learning/figma-course-input.json', null),
    readKnowledge('learning/arsenal-assessments.json', []),
    invoke('study_control_status'),
  ]);
  if ([courseRead,registry,theory].every(result => result.status === 'rejected')) throw new Error('Журналы обучения недоступны');
  const raw = courseRead.status === 'fulfilled' ? courseRead.value : null;
  const records = registry.status === 'fulfilled' && Array.isArray(registry.value) ? registry.value : [];
  const analytics = {activity:raw?.learningActivity ?? null, records, control:theory.status === 'fulfilled' ? theory.value : null,
    partial:[courseRead,registry,theory].some(result=>result.status === 'rejected')};
  if (!raw) {
    const previous = await readKnowledge('learning/figma-course.json', null).catch(()=>null);
    return {...previous,analytics};
  }
  const report = summarizeFigmaCourse(raw.topics, records);
  report.abilities.forEach(item => { item.research = raw.assignments?.[item.id] ?? null; });
  return { ...report, analytics, course:raw.course, lessons:raw.lessons ?? [], reviewCounts:raw.reviewCounts ?? {}, practice:raw.practice, verification:raw.verification, totalTopics:raw.totalTopics };
}

function displayTime(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime()) ? date.toLocaleString('ru-RU') : '—';
}

export default function FigmaCourseProgress({ openAbility, agents = [] }) {
  const [report, setReport] = useState(null);
  const [runtime, setRuntime] = useState(null);
  const [sources, setSources] = useState(null);
  const [lessonData, setLessonData] = useState(null);
  const [warning, setWarning] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState('');
  const [consent, setConsent] = useState('');
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision(value => value + 1), []);

  useEffect(() => {
    let closed = false, timer;
    async function refresh() {
      const [data, running] = await Promise.allSettled([reportData(), invoke('figma_course_runtime')]);
      if (closed) return;
      if (data.status === 'fulfilled') setReport(data.value);
      setWarning(data.status === 'rejected' ? 'Не удалось обновить учебный журнал.' : '');
      if (running.status === 'fulfilled') setRuntime(running.value);
      invoke('study_sources_report').then(v => { if (!closed) setSources(v); }).catch(() => {});
      invoke('lesson_report').then(v => { if (!closed) setLessonData(v); }).catch(() => {});
      timer = window.setTimeout(refresh, 5000);
    }
    void refresh();
    return () => { closed = true; window.clearTimeout(timer); };
  }, [revision]);

  async function act(command, args = {}) {
    setBusy(true); setError('');
    try {
      await invoke(command, command === 'figma_course_start' && file.trim() ? { fileUrl:file.trim() } : args);
      setFile(''); reload();
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  async function openLink(url) {
    if (!url) return;
    setBusy(true); setError(''); setConsent(''); setWarning('');
    try {
      const r = await invoke('learning_open', { url });
      if (r.needsConsent) setConsent(url);
      else if (r.opened === 'desktop') setWarning('Открыто в Figma Desktop' + (r.node ? ' · слой ' + r.node : ''));
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  const running = Boolean(runtime?.enabled);
  const hasWork = Boolean(runtime?.activity);
  const course = report?.course;
  const overall = report?.overall;

  return <section className="arsenal arsenal-detail sx-learn" aria-label="Обучение">
    <div className="sx-head">
      <h4>Обучение редакторам</h4>
      <span className={'sx-state ' + (running ? 'is-run' : 'is-idle')}>
        <i />{running ? (hasWork ? 'Идёт обучение' : 'Курс включён') : 'Ожидает запуска'}
      </span>
      <div className="sx-spacer" />
      {course?.file && <button className="sx-btn" disabled={busy} onClick={() => act('figma_course_show')}>Показать в Figma</button>}
      <button className={'sx-btn' + (running ? '' : ' is-primary')} disabled={busy || (!running && !file.trim() && !course?.file)}
        onClick={() => act(running ? 'figma_course_pause' : 'figma_course_start')}>
        {running ? 'Приостановить' : 'Изучай'}
      </button>
    </div>

    <div className="sx-field">
      <label htmlFor="sx-file">Учебный файл Figma · где проходит практика</label>
      <input id="sx-file" className="sx-input" type="url" value={file}
        placeholder="https://www.figma.com/design/…" onChange={e => setFile(e.target.value)} />
    </div>

    {error && <div className="sx-err" role="alert">{error}</div>}
    {warning && <div className="sx-note" role="status" style={{color:'#2fe0cd'}}>{warning}</div>}
    {consent && <div className="sx-consent">
      <span>Figma Desktop не обнаружен. Открыть эту ссылку в браузере?</span>
      <button className="sx-btn is-sm" disabled={busy} onClick={async () => {
        const u = consent; setConsent(''); setBusy(true);
        try { await invoke('learning_open_browser', { url: u }); } catch (e) { setError(String(e)); }
        finally { setBusy(false); }
      }}>Открыть в браузере</button>
      <button className="sx-btn is-ghost is-sm" onClick={() => setConsent('')}>Отмена</button>
    </div>}

    <LiveLearningFlow flow={runtime?.activity} enabled={runtime?.enabled} />

    <LearningPanel lessons={lessonData} sources={sources} busy={busy}
      onOpen={openLink}
      onShow={id => act('figma_course_show', { attemptId: id })}
      onReview={(source, skill, decision) => act('lesson_review', { source, skill, decision, note: 'решение оператора' })}
      onAddSource={url => act('study_source_add', { url })} />

    {report?.analytics && <LearningDynamics {...report.analytics} agents={agents} lessons={report.lessons || []}
      openAbility={openAbility} onShow={attemptId => act('figma_course_show', {attemptId})} />}

    {report?.lessons?.length > 0 && <LessonJournal lessons={report.lessons} current={report?.practice?.attemptId} busy={busy}
      onShow={attemptId => act('figma_course_show', { attemptId })}
      onRetry={(attemptId,revision) => act('figma_course_retry_review', { attemptId, revision })}
      onOpenSource={openLink} />}

    {overall && <div className="sx-card">
      <div className="sx-card-title">{overall.label} · подтверждено {overall.confirmed} из {overall.total}</div>
      <div className="sx-card-sub">{course?.current?.title || course?.lastEvent} · {displayTime(course?.updatedAt)}</div>
      <ul className="arsenal-course-abilities">{report.abilities.map(item =>
        <li key={item.id}><button type="button" className="arsenal-link" onClick={() => openAbility(item.id)}>{item.id} · {item.title}</button>
          <span>{item.confirmed ? item.level : 'Ожидает практики'}{item.research != null && ' · материалов ' + item.research}</span></li>)}</ul>
    </div>}
  </section>;
}
"@
Wr $fp $panel
Say "  FigmaCourseProgress.jsx переписан"

Say ""
Say "--- 5 КУРС СТАРТУЕТ НА ПАУЗЕ ---"
$cfg=Join-Path $inst 'data\profile\stream-core\learning\figma-community\runtime-config.json'
if(Test-Path -LiteralPath $cfg){
  Bk $cfg
  $s=[System.IO.File]::ReadAllText($cfg)
  $n=[regex]::Replace($s,'"enabled"\s*:\s*true','"enabled": false')
  Wr $cfg $n
  Wr (Join-Path (Split-Path $cfg) 'pause') 'paused'
  Say "  enabled=false, маркер pause выставлен"
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'nav_tests|test result|FAILED|error\[|error:' | Select-Object -First 18 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА 0.22.0 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.22.0: Desktop link routing via figma:// protocol, DS-based tabbed learning UI, course starts paused" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
