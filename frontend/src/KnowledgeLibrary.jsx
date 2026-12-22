import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import SkillExchange from './SkillExchange.jsx';
import { sxInvalidate } from './streamOrchestrator';

export default function KnowledgeLibrary({ onImported }) {
  const [info, setInfo] = useState(null);
  const [query, setQuery] = useState('');
  const [files, setFiles] = useState([]);
  const [document, setDocument] = useState(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  async function refresh() {
    setInfo(await invoke('sx_knowledge_info'));
    setFiles(await invoke('sx_knowledge_list', { query }));
  }
  useEffect(() => { refresh().catch((e) => setMessage(String(e))); }, []);
  async function run(action) {
    setBusy(true); setMessage('');
    try { await action(); } catch (e) { setMessage(String(e)); }
    finally { setBusy(false); }
  }
  return <section className="sc-section">
    <h3>Собственные знания СТРИМа</h3>
    <p className="muted">Копия содержит агентов, навыки, материалы, проекты и журнал работы. Перенос между компьютерами выполняется вручную. После импорта проверьте доступность моделей и подключений на этом устройстве.</p>
    {info && <p>Материалов: {info.files}. Неразрешённых ссылок: {info.unresolved?.length || 0}. {info.conflicts && 'Есть сохранённые расхождения.'}</p>}
    {info?.knowledgePath && <details className="arsenal-scenarios"><summary>Где хранятся знания</summary>
      <dl><dt>Профиль на этом компьютере</dt><dd>{info.root}</dd>
        <dt>Рабочая библиотека</dt><dd>{info.knowledgePath}</dd>
        <dt>Копии для переноса</dt><dd>{info.exportsPath}</dd></dl></details>}
    <div className="sc-modal-actions">
      <button className="sc-btn" disabled={busy} onClick={() => run(async () => {
        const result = await invoke('sx_knowledge_export', { includeSnapshot: false });
        setMessage('Снимок сохранён: ' + result.path);
      })}>Сохранить копию профиля</button>
      <label className="sc-btn">Объединить с копией профиля<input type="file" accept=".json,.json.gz,application/json,application/gzip" aria-label="Копия профиля" disabled={busy} style={{ display: 'none' }} onChange={(event) => {
        const file = event.target.files?.[0]; event.target.value = ''; if (!file) return;
        run(async () => {
          let snapshot;
          if (file.name.toLowerCase().endsWith('.gz')) {
            const stream = file.stream().pipeThrough(new DecompressionStream('gzip'));
            try {
              snapshot = await new Response(stream).json();
            } catch {
              throw new Error('Не удалось прочитать сжатую копию профиля. Проверьте целостность файла.');
            }
          } else {
            snapshot = JSON.parse(await file.text());
          }
          const result = await invoke('sx_knowledge_import', { snapshot });
          sxInvalidate(); await refresh(); await onImported?.();
          setMessage('Снимок объединён. Резервная копия: ' + result.backup + (result.conflicts ? '. Расхождения сохранены в папке conflicts профиля.' : ''));
        });
      }} /></label>
    </div>
    <details className="arsenal-scenarios"><summary>Перенос на другой компьютер</summary>
      <ol><li>Нажмите «Сохранить копию профиля». Возьмите JSON по пути, указанному в результате.</li>
        <li>Перенесите копию и установщик СТРИМа той же версии на другой компьютер. Установите приложение и откройте «Ядро и обучение → Навыки и знания → Знания и перенос».</li>
        <li>Нажмите «Объединить с копией профиля» и выберите JSON или автоматическую копию .json.gz. Затем снова откройте два знакомых навыка и сверьте их инструкции.</li></ol>
      <p>В штатной установке СТРИМ сохраняет новые знания рядом с программой, в data/profile/stream-core. Фактический путь указан выше. Для следующего переноса создайте свежую копию. Файлы проектов, редакторы, веса моделей и входы в сервисы переносятся отдельно.</p>
    </details>
    <SkillExchange onImported={onImported} />
    <p role="status">{message}</p>
    <form onSubmit={(e) => { e.preventDefault(); run(refresh); }}>
      <input className="sc-input" value={query} onChange={(e) => setQuery(e.target.value)} data-stream-action="fill" placeholder="Поиск по пути материала" />
      <button className="sc-btn" disabled={busy}>Найти</button>
    </form>
    <div style={{ maxHeight: 240, overflow: 'auto' }}>{files.map((file) => <button key={file.path} className="sc-btn ghost" style={{ display: 'block' }} onClick={() => run(async () => setDocument(await invoke('sx_knowledge_read', { path: file.path, maxLines: 1000 })))}>{file.path}</button>)}</div>
    {document && <details open><summary>{document.path}</summary>{document.encoding === 'text'
      ? <pre style={{ whiteSpace: 'pre-wrap', maxHeight: 400, overflow: 'auto' }}>{document.content}</pre>
      : <p className="muted">Двоичный материал сохранён в библиотеке и переносимом снимке.</p>}</details>}
    {!!info?.unresolved?.length && <details><summary>Пробелы ссылок</summary><ul>{info.unresolved.map((item, index) => <li key={index}>{item.from} → {item.target}</li>)}</ul></details>}
  </section>;
}
