====================================================================================
ПРОВЕРКА 1: ПОПАЛ ЛИ CSS В СОБРАННОЕ ПРИЛОЖЕНИЕ (dist/assets/*.css)
====================================================================================
  файл: index-DH35t5Ff.css  (74164 симв.)
    ✗ НЕТ В СБОРКЕ  SX STREAM SKIN v2
    ✓  --sx-grad
    ✓  sxSkinRise
    ✓  .sc-switch:has
    ✗ НЕТ В СБОРКЕ  .sc-tags em:nth-child(1)
  ⇒ ПРОБЛЕМА №1: свежая кожа НЕ попала в собранный css.
    Значит приложение, которое ты открываешь, собрано НЕ из этого App.css,
    либо dist устарел, либо css бандлится из другого файла.

====================================================================================
ПРОВЕРКА 2: КАКИЕ CSS ФАЙЛЫ ЕСТЬ И КТО ИХ ИМПОРТИРУЕТ
====================================================================================
  css: frontend\src\App.css
  импорт './App.css' ← App.jsx
  App.css импортируется: ДА

====================================================================================
ПРОВЕРКА 3: ГДЕ КАКИЕ ПРАВИЛА ДЛЯ КЛЮЧЕВЫХ КЛАССОВ (файл:строка + селектор)
====================================================================================
  App.css:62  .cat-head
  App.css:70  .item
  App.css:75  .item:hover
  App.css:76  .item.active
  App.css:77  .item small
  App.css:101  .modes button.active
  App.css:124  .msg
  App.css:128  .msg.user
  App.css:129  .msg.assistant
  App.css:130  .msg.system
  App.css:131  .msg.sources
  App.css:159  .section
  App.css:160  .section h2
  App.css:164  .section p
  App.css:165  .section b
  App.css:187  .row
  App.css:188  .row button
  App.css:191  .row button.ghost
  App.css:192  .row button:disabled
  App.css:193  .note
  App.css:216  .conn .note
  App.css:223  .msg.assistant
  App.css:224  .msg.assistant p
  App.css:225  .msg.assistant p:last-of-type
  App.css:226  .msg.assistant ul
  App.css:227  .msg.assistant li
  App.css:228  .msg.assistant .md-h
  App.css:229  .msg.assistant code
  App.css:233  .msg.assistant pre
  App.css:237  .msg.assistant pre code
  App.css:241  .section .sub
  App.css:242  .section code
  App.css:263  .mlist .note
  App.css:302  .msg.tool
  App.css:303  .msg.tool.failed
  App.css:328  .main > .msg
  App.css:330  .content > div:not(.section):not(.empty)
  App.css:331  .content > div:not(.section):not(.empty) > div:first-child
  App.css:335  .section
  App.css:435  .sx-card.active
  App.css:441  .sx-badge
  App.css:442  .sx-badge.act
  App.css:443  .sx-badge.ram
  App.css:444  .sx-badge.emb
  App.css:484  .sc-tabs
  App.css:485  .sc-tab
  App.css:486  .sc-tab:hover
  App.css:487  .sc-tab.on
  App.css:494  .sc-card
  App.css:495  .sc-card:hover
  App.css:496  .sc-card.off
  App.css:497  .sc-card-top
  App.css:498  .sc-card-top b
  App.css:499  .sc-card p
  App.css:500  .sc-card ul
  App.css:502  .sc-tags
  App.css:503  .sc-tags em
  App.css:504  .sc-tags em.conn
  App.css:508  .sc-card-actions
  App.css:509  .sc-switch
  App.css:510  .sc-switch input
  App.css:511  .sc-switch span
  App.css:512  .sc-switch span:before
  App.css:513  .sc-switch input:checked + span
  App.css:514  .sc-switch input:checked + span:before
  App.css:572  .modes button.active
  App.css:582  .cat-head span
  App.css:583  .item
  App.css:584  .item:hover
  App.css:585  .item.active
  App.css:586  .item small
  App.css:589  .msg
  App.css:590  .msg.user
  App.css:591  .msg.system
  App.css:593  .msg pre,.msg code
  App.css:594  .msg pre
  App.css:597  .content button,.section button
  App.css:598  .content button:hover,.section button:hover
  App.css:599  .content input,.content select,.content textarea,.section input,.section select,.section textarea
  App.css:600  .content input:focus,.content select:focus,.content textarea:focus,.section input:focus,.section select:focus,
  App.css:601  .section h2
  App.css:602  .section h2.sub
  App.css:621  .sc-tab-n
  App.css:622  .sc-tab.on .sc-tab-n
  App.css:623  .sc-tab-new
  App.css:666  .pp-tabs
  App.css:667  .pp-tab
  App.css:668  .pp-tab:hover
  App.css:669  .pp-tab.on
  App.css:670  .pp-tab.on::after
  App.css:707  .sx-chips
  App.css:800  .msg
  App.css:801  .msg.user
  App.css:802  .msg.system
  App.css:803  .msg.bad,.msg.error,.msg.danger
  App.css:804  .msg.warn
  App.css:805  .msg pre,.msg code
  App.css:806  .msg pre
  App.css:807  .msg .meta,.msg-meta,.msg .muted
  App.css:808  .msg .meta button,.msg-meta button
  App.css:809  .msg .meta button:hover,.msg-meta button:hover
  App.css:810  .msg a
  App.css:811  .msg a:hover
  App.css:812  .msg ul,.msg ol
  App.css:813  .msg li
  App.css:814  .msg b,.msg strong
  App.css:871  .section,.panel,.sx-panel,.sc-card,.card
  App.css:872  .sc-card,.card
  App.css:873  .sc-card:hover,.card:hover
  App.css:874  .sc-card.off,.card.off
  App.css:875  .sc-card.dragover,.card.dragover
  App.css:876  .sc-card h3,.card h3,.sc-card-top b,.card .top b
  App.css:877  .sc-card p,.card .desc,.sc-hint,.muted
  App.css:878  .sc-card ul li::before,.card ul li::before
  App.css:885  .sc-tags em,.tags .tag,.tag
  App.css:886  .t-id,.sc-tags em:first-child
  App.css:890  .t-conn,.sc-tags em.conn
  App.css:904  .sc-tabs,.pp-tabs,.tabs
  App.css:905  .sc-tab,.pp-tab,.tabs button
  App.css:906  .sc-tab:hover,.pp-tab:hover
  App.css:907  .sc-tab.on,.pp-tab.on,.tabs button.on
  App.css:908  .sc-tab.on::after,.pp-tab.on::after,.tabs button.on::after
  App.css:909  .sc-tab-n,.sc-tab-new,.tabs .n
  App.css:910  .sc-tab-new
  App.css:918  .rows .row
  App.css:919  .rows .row:hover
  App.css:928  .sw,.sc-switch
  App.css:929  .sw::after,.sc-switch span
  App.css:930  .sw.on,.sc-switch:has(input:checked)
  App.css:931  .sw.on::after,.sc-switch:has(input:checked) span
  App.css:967  .cat-head,.side h6
  App.css:968  .item,.nav
  App.css:969  .item:hover,.nav:hover
  App.css:970  .item.active,.nav.on
  App.css:978  .msg
  App.css:979  .msg.user
  App.css:980  .msg.system
  App.css:981  .msg.bad,.msg.error,.msg.danger
  App.css:982  .msg.warn
  App.css:983  .msg pre,.msg code
  App.css:984  .msg pre
  App.css:985  .msg .meta,.msg-meta
  App.css:986  .msg a
  App.css:987  .msg b,.msg strong
  App.css:1056  .sx-chips
  App.css:1064  .section,.sc-card,.sx-card,.sx-panel
  App.css:1065  .sc-card,.sx-card
  App.css:1066  .sc-card:hover,.sx-card:hover
  App.css:1067  .sc-card.off
  App.css:1068  .sx-card.active
  App.css:1069  .sc-card-top
  App.css:1070  .sc-card-top b
  App.css:1071  .sc-card-actions
  App.css:1072  .sc-card p,.sc-hint,.muted,.hint
  App.css:1073  .sc-card ul
  App.css:1074  .sc-card ul li::before
  App.css:1077  .section h2
  App.css:1091  button.active:not(.item):not(.sc-tab):not(.pp-tab):not(.sx-chip):not(.sc-btn):not(.sx-btn)
  App.css:1098  .cat-head
  App.css:1099  .item
  App.css:1100  .item:hover
  App.css:1101  .item.active
  App.css:1105  .sx-badge,.agent-badge
  App.css:1106  .sx-badge b,.agent-badge b
  App.css:1114  .sc-tabs,.pp-tabs
  App.css:1115  .sc-tab,.pp-tab
  App.css:1116  .sc-tab:hover,.pp-tab:hover
  App.css:1117  .sc-tab.on,.pp-tab.on
  App.css:1118  .sc-tab.on::after,.pp-tab.on::after
  App.css:1119  .sc-tab-n
  App.css:1120  .sc-tab.on .sc-tab-n
  App.css:1121  .sc-tab-new
  App.css:1137  .sc-tags
  App.css:1138  .sc-tags em
  App.css:1139  .sc-tags em:nth-child(1)
  App.css:1140  .sc-tags em:nth-child(2)
  App.css:1141  .sc-tags em:nth-child(3)
  App.css:1142  .sc-tags em:nth-child(n+4)
  App.css:1143  .sc-tags em.conn
  App.css:1153  .sc-switch
  App.css:1154  .sc-switch input
  App.css:1155  .sc-switch span
  App.css:1156  .sc-switch:has(input:checked)
  App.css:1157  .sc-switch:has(input:checked) span
  App.css:1158  .sc-switch.on
  App.css:1212  .note
  App.css:1213  .note.ok
  App.css:1218  .row
  App.css:1221  .msg
  App.css:1222  .msg.system
  App.css:1223  .msg.danger

====================================================================================
ПРОВЕРКА 4: ТОЧНЫЙ JSX С ТЕГАМИ (шапка, сайдбар, чат, композер)
====================================================================================
--- КНОПКИ РЕЖИМОВ (какой тег и класс): НЕ НАЙДЕНО ---

--- ЗАГОЛОВОК КАТЕГОРИИ САЙДБАРА (строка 1467) ---
  1465: 
  1466:         <div className="cat">
  1467:           <div className="cat-head">
  1468:             <span>Проекты</span>
  1469:             <button className="icon" onClick={addProject} title="Новый проект">+</button>
  1470:           </div>
  1471:           {projects.length === 0 && <div className="muted">Пока нет проектов</div>}
  1472:           {projects.map((p) => (

--- ПУНКТ САЙДБАРА (тег и класс) (строка 1475) ---
  1472:           {projects.map((p) => (
  1473:             <button
  1474:               key={p.id}
  1475:               className={`item ${p.id === projectId && !sectionId ? 'active' : ''}`}
  1476:               onClick={() => { setProjectId(p.id); setSectionId(null); setPanelOn(true); }}
  1477:             >
  1478:               {p.name}
  1479:             </button>

--- РЕНДЕР СООБЩЕНИЯ ЧАТА (тег и класс) (строка 135) ---
  129:   }
  130: }
  131: 
  132: /** Карточки подтверждений живут только в памяти: в сохранённой истории они давали «Запрос разрешения устарел». */
  133: function stripAsks(all) {
  134:   const out = {};
  135:   for (const [k, list] of Object.entries(all || {})) out[k] = Array.isArray(list) ? list.filter((m) => m && m.role !== 'ask') : list;
  136:   return out;
  137: }
  138: 
  139: function SxPalette({ open, onClose, items }) {
  140:   const [q, setQ] = useState('');
  141:   const [sel, setSel] = useState(0);
  142:   useEffect(() => { if (open) { setQ(''); setSel(0); } }, [open]);
  143:   if (!open) return null;
  144:   const list = items.filter((it) => !q || (it.label + ' ' + (it.hint || '')).toLowerCase().includes(q.toLowerCase())).slice(0, 12);
  145:   const run = (it) => { if (it) { it.run(); onClose(); } };
  146:   return (
  147:     <div className="sx-pal-scrim" onClick={onClose}>
  148:       <div className="sx-pal" onClick={(e) => e.stopPropagation()}>

--- КОМПОЗЕР ЧАТА (строка 411) ---
  405:       </div>
  406:       <div className="composer">
  407:         <div className="compose-box">
  408:           <textarea
  409:             ref={areaRef}
  410:             value={text}
  411:             placeholder="Опишите задачу…"
  412:             rows={1}
  413:             onChange={(e) => { setText(e.target.value); fitArea(); }}
  414:             onKeyDown={(e) => {
  415:               if (e.key === 'Enter' && !e.shiftKey) {
  416:                 e.preventDefault();

--- КЛАСС СООБЩЕНИЯ (строка 384) ---
  381:         )}
  382:         {messages.map((m, i) => {
  383:           if (m.role === 'ask') return <AskCard key={i} ask={agent.asks[m.askId]} onAnswer={agent.answer} />;
  384:           if (m.role === 'tool') return <div key={i} className={`msg tool ${m.failed ? 'failed' : ''}`}>{m.content}</div>;
  385:           return (
  386:             <div key={i} className={`msg ${m.role}`}>
  387:               {m.role === 'assistant' ? <Rich text={m.content} /> : m.content}
  388:               {m.role === 'assistant' && m.meta && (


====================================================================================
ПРОВЕРКА 5: НЕ ПЕРЕЗАПИСЫВАЕТ ЛИ СБОРКА МОИ ФАЙЛЫ
====================================================================================
  auto_builder.py упоминает 'App.css' на строках: 38
  auto_builder.py упоминает 'App.jsx' на строках: 38, 240, 242
  auto_builder.py упоминает 'write_text' на строках: 76, 128, 381, 388
  auto_builder.py упоминает 'shutil.copy' на строках: 415
  auto_builder.py упоминает 'TEMPLATE' на строках: 38, 74
  ✗ ВОЗМОЖНАЯ ПРОБЛЕМА №3: найдены шаблоны/базлайны: frontend\src-tauri\target\release\build\tauri-2098adcf79a1782f\out\permissions\tray\autogenerated\commands\set_icon_as_template.toml, frontend\src-tauri\target\release\build\tauri-2098adcf79a1782f\out\permissions\tray\autogenerated\commands\set_icon_with_as_template.toml, frontend\src-tauri\target\debug\build\tauri-0cab333cf155c4b7\out\permissions\tray\autogenerated\commands\set_icon_as_template.toml, frontend\src-tauri\target\debug\build\tauri-0cab333cf155c4b7\out\permissions\tray\autogenerated\commands\set_icon_with_as_template.toml, .venv\Lib\site-packages\PySide6\Qt6QuickTemplates2.dll, .venv\Lib\site-packages\PySide6\metatypes\qt6quicktemplates2_metatypes.json, .venv\Lib\site-packages\PySide6\qml\QtQuick\Templates, .venv\Lib\site-packages\PySide6\qml\QtQuick3D\Particles3D\designer\source\particlesystem_animatedsprite_template.qml, .venv\Lib\site-packages\PySide6\qml\QtQuick3D\Particles3D\designer\source\particlesystem_attractor_template.qml, .venv\Lib\site-packages\PySide6\qml\QtQuick3D\Particles3D\designer\source\particlesystem_burst_template.qml
    Если сборщик копирует их поверх src — мои правки стираются при каждой сборке.