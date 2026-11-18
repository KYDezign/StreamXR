import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

const CONCEPTS = [
  { id: 'stream-core', label: 'Ядро СТРИМ', path: 'D:/XR/StreamXR/StreamXR_concept.html' },
];

export default function ConceptPreview() {
  const [sel, setSel] = useState(CONCEPTS[0]);
  const [spec, setSpec] = useState(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');

  async function genSpec() {
    setBusy(true);
    setNote('Генерирую спеку из концепта...');
    try {
      const out = await invoke('shell_run', {
        command: 'python -c "import json; from pathlib import Path; Path(\'figma_work\').mkdir(exist_ok=True); spec={\'screens\': [\'Ядро СТРИМ\', \'Агенты\', \'Модели\'], \'tokens\': {\'bg\': \'#0b1016\', \'surface\': \'#111a24\'}}; Path(\'figma_work/spec.json\').write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding=\'utf-8\'); print(\'Спека создана: figma_work/spec.json\')"'
      });
      setNote(String(out || 'Спека создана.'));
      setSpec(JSON.parse(out.match(/\{[\s\S]+\}/)?.[0] || '{}'));
    } catch (e) {
      setNote('Ошибка: ' + String(e));
    } finally {
      setBusy(false);
    }
  }

  async function mapTo(editor) {
    setBusy(true);
    setNote(`Маппинг на ${editor}...`);
    try {
      const cmd = editor === 'figma'
        ? 'python -c "print(\'Для маппинга на Figma попросите агента: собери концепт в Figma по спеке figma_work/spec.json\')"'
        : editor === 'blender'
        ? 'python -c "print(\'Для маппинга на Blender попросите агента: создай 3D-сцену по спеке figma_work/spec.json\')"'
        : 'python -c "print(\'Для маппинга на UE попросите агента: создай уровень UE по спеке figma_work/spec.json\')"';
      const out = await invoke('shell_run', { command: cmd });
      setNote(String(out || 'Инструкция выведена.'));
    } catch (e) {
      setNote('Ошибка: ' + String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="section">
      <h2>Просмотр концептов</h2>
      <p className="muted">
        Интерактивный просмотрщик концептов перед работой в редакторах. Откройте концепт, изучите логику,
        затем сгенерируйте спеку и передайте её агенту для маппинга на Figma/Blender/UE.
      </p>
      <div className="row" style={{ marginBottom: 14 }}>
        <select value={sel.id} onChange={(e) => setSel(CONCEPTS.find((c) => c.id === e.target.value))}>
          {CONCEPTS.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
        </select>
        <button onClick={genSpec} disabled={busy}>Сгенерировать спеку</button>
        <button className="ghost" onClick={() => mapTo('figma')} disabled={busy}>→ Figma</button>
        <button className="ghost" onClick={() => mapTo('blender')} disabled={busy}>→ Blender</button>
        <button className="ghost" onClick={() => mapTo('unreal')} disabled={busy}>→ UE</button>
      </div>
      {note && <div className="note">{note}</div>}
      <div style={{ border: '1px solid var(--sk-line)', borderRadius: 12, overflow: 'hidden', marginTop: 14 }}>
        <iframe
          src={'asset://localhost/' + sel.path.replace(/\\/g, '/')}
          style={{ width: '100%', height: 720, border: 0, background: '#fff' }}
          title={sel.label}
        />
      </div>
      {spec && (
        <div style={{ marginTop: 14 }}>
          <h2 className="sub">Спека (figma_work/spec.json)</h2>
          <pre className="sx-pre" style={{ marginTop: 6 }}>{JSON.stringify(spec, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
