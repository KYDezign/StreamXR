import { useEffect, useState } from 'react';
import { decodeCsvFile, readCsv } from './workspaceCsv.mjs';

export default function WorkspaceCsvImport({ busy, onApply, onCancel }) {
  const [file, setFile] = useState(null);
  const [encoding, setEncoding] = useState('utf-8');
  const [separator, setSeparator] = useState('auto');
  const [result, setResult] = useState(null);
  const [problem, setProblem] = useState('');
  const [title, setTitle] = useState('');
  useEffect(() => {
    let active = true;
    setResult(null); setProblem('');
    if (file) decodeCsvFile(file, encoding).then(text => readCsv(text, separator))
      .then(data => { if (active) setResult(data); })
      .catch(error => { if (active) setProblem(error.message); });
    return () => { active = false; };
  }, [file, encoding, separator]);
  return <form className="wb-import" aria-label="Импорт данных CSV" onSubmit={e => {
    e.preventDefault();
    if (result && title.trim()) onApply(title.trim(), result);
  }}>
    <div className="wb-filters">
      <label className="wb-control">Локальный файл
        <input type="file" accept=".csv,.tsv,text/csv,text/tab-separated-values" onChange={e => {
          const selected = e.target.files?.[0] || null;
          setFile(selected); setTitle(Array.from(selected?.name.replace(/\.(csv|tsv)$/i,'') || '').slice(0,120).join(''));
        }} /></label>
      <label className="wb-control">Кодировка<select value={encoding} onChange={e => setEncoding(e.target.value)}>
        <option value="utf-8">UTF-8</option><option value="windows-1251">Windows-1251</option>
      </select></label>
      <label className="wb-control">Разделитель<select value={separator} onChange={e => setSeparator(e.target.value)}>
        <option value="auto">Определить</option><option value=",">Запятая</option>
        <option value=";">Точка с запятой</option><option value={'\t'}>Табуляция</option>
      </select></label>
    </div>
    {problem && <p role="alert">{problem}</p>}
    {result && <>
      <label className="wb-control">Название таблицы<input value={title} maxLength={120} required onChange={e => setTitle(e.target.value)} /></label>
      <p>Строк данных · {result.rows.length}　Столбцов · {result.columns.length}</p>
      <CsvRows columns={result.columns} rows={result.rows.slice(0,3)} />
      <small>Строки сохраняются в проекте и входят в его экспорт JSON.</small>
    </>}
    <div className="wb-actions">
      <button disabled={!result || !title.trim() || busy}>Добавить в проект</button>
      <button type="button" disabled={busy} onClick={onCancel}>Отмена</button>
    </div>
  </form>;
}

export function CsvRows({columns, rows}) {
  return <div className="wb-table-scroll"><table className="wb-csv"><thead><tr>
    {columns.map((name, index) => <th key={index}>{name}</th>)}</tr></thead>
    <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}</tbody>
  </table></div>;
}
