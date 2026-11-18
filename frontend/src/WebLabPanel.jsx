import React, { useState, useEffect } from 'react';
import { invoke } from '@tauri-apps/api/core';

const PURPOSE = {
  'qwen3.5:9b': 'рабочая роль: ответы и рассуждения',
  'bge-m3:latest': 'эмбеддинги для поиска опыта',
  'llama3.1:8b': 'черновики и тексты',
  'gemma3:12b': 'тексты и перевод',
  'qwen2.5-coder:7b': 'код',
  'mistral-nemo:12b': 'анализ',
  'phi4:14b': 'рассуждения'
};

export default function WebLabPanel() {
  const [url, setUrl] = useState('');
  const [src, setSrc] = useState('');
  const [srcDoc, setSrcDoc] = useState('');
  const [concepts, setConcepts] = useState(() => { try { return JSON.parse(localStorage.getItem('sx-concepts') || '[]'); } catch { return []; } });
  const [name, setName] = useState('');
  const [paste, setPaste] = useState('');
  const [note, setNote] = useState('');

  const save = (list) => { setConcepts(list); localStorage.setItem('sx-concepts', JSON.stringify(list)); };
  const norm = (u) => { u = (u || '').trim(); if (!u) return ''; return /^https?:\/\//.test(u) ? u : 'https://' + u; };

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const list = await invoke('fs_call', { tool: 'fs_list', arguments: { path: 'D:/XR/StreamXR', depth: 1 } });
        const htmls = (list || []).filter((f) => String(f.name || f.path || '').endsWith('.html'));
        const add = [];
        for (const f of htmls.slice(0, 12)) {
          const p = f.path || ('D:/XR/StreamXR/' + f.name);
          try {
            const raw = await invoke('fs_call', { tool: 'fs_read', arguments: { path: p, max_lines: 4000 } });
            const body = String(raw).replace(/^\s*\d+:\s?/gm, '');
            if (body.indexOf('<html') >= 0 || body.indexOf('<!DOCTYPE') >= 0) add.push({ id: 'auto-' + f.name, name: f.name, html: body, src: 'auto', t: Date.now() });
          } catch (e) {}
        }
        if (alive && add.length) {
          setConcepts((cur) => {
            const have = new Set(cur.map((c) => c.name));
            const next = cur.concat(add.filter((a) => !have.has(a.name)));
            localStorage.setItem('sx-concepts', JSON.stringify(next));
            return next;
          });
        }
      } catch (e) {}
    })();
    return () => { alive = false; };
  }, []);

  const openConcept = (c) => { setSrcDoc(c.html); setSrc(''); setNote('Концепт: ' + c.name); };
  const delConcept = (id) => save(concepts.filter((c) => c.id !== id));
  const exportConcept = (c) => {
    const b = new Blob([c.html], { type: 'text/html;charset=utf-8' });
    const u = URL.createObjectURL(b); const a = document.createElement('a');
    a.href = u; a.download = c.name.endsWith('.html') ? c.name : c.name + '.html'; a.click();
    setTimeout(() => URL.revokeObjectURL(u), 800);
  };
  const addPaste = () => {
    if (!paste.trim()) return;
    const n = (name.trim() || ('concept-' + Date.now())) + '.html';
    save([{ id: 'c' + Date.now(), name: n, html: paste, src: 'manual', t: Date.now() }].concat(concepts));
    setPaste(''); setName(''); setNote('Сохранено: ' + n);
  };
  const onFile = (e) => {
    const f = e.target.files[0]; if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { save([{ id: 'c' + Date.now(), name: f.name, html: String(rd.result), src: 'file', t: Date.now() }].concat(concepts)); setNote('Загружен: ' + f.name); };
    rd.readAsText(f); e.target.value = '';
  };

  return (
    <div className="sx-weblab">
      <div className="sc-bar">
        <input className="sc-input" style={{ flex: 1 }} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="URL для исследования, например habr.com/ru" onKeyDown={(e) => { if (e.key === 'Enter') { setSrc(norm(url)); setSrcDoc(''); } }} />
        <button className="sc-btn" onClick={() => { setSrc(norm(url)); setSrcDoc(''); setNote('Читаю здесь: ' + norm(url)); }}>Читать здесь</button>
        <button className="sc-btn accent" onClick={() => { window.open(norm(url), '_blank'); setNote('Открыто в браузере под твоей учёткой'); }}>В браузере (моя сессия)</button>
      </div>
      <p className="sc-hint">«Читать здесь» — публичные страницы внутри ядра для исследований и обучения. «В браузере (моя сессия)» — сайты с авторизацией под твоими куками. Поиск стрим делает сам, когда ответ модели неточен.</p>
      {note && <div className="note">{note}</div>}
      <div className="sx-web-frame" style={{ marginTop: 10 }}>
        {srcDoc ? <iframe title="concept" srcDoc={srcDoc} style={{ width: '100%', height: '520px', border: '1px solid var(--sk-line)', borderRadius: 12, background: '#fff' }} />
          : src ? <iframe title="web" src={src} sandbox="allow-scripts allow-forms allow-same-origin allow-popups" style={{ width: '100%', height: '520px', border: '1px solid var(--sk-line)', borderRadius: 12, background: '#fff' }} />
          : <div className="empty">Открой URL для исследования или выбери концепт ниже.</div>}
      </div>
      <div className="sc-bar" style={{ marginTop: 16, justifyContent: 'space-between' }}>
        <b>Концепты стрима ({concepts.length})</b>
        <label className="sc-btn tiny">Загрузить .html<input type="file" accept=".html,.htm" hidden onChange={onFile} /></label>
      </div>
      <div className="rows">
        {concepts.map((c, i) => (
          <div key={c.id} className="row" style={{ '--i': i }}>
            <span className="tag t-id">{c.src === 'auto' ? 'auto' : c.src}</span>
            <span style={{ flex: 1, fontFamily: 'ui-monospace,Consolas,monospace', fontSize: 12 }}>{c.name}</span>
            <button className="sc-btn tiny" onClick={() => openConcept(c)}>Открыть</button>
            <button className="sc-btn tiny" onClick={() => exportConcept(c)}>.html</button>
            <button className="sc-btn tiny danger" onClick={() => delConcept(c.id)}>Удалить</button>
          </div>
        ))}
        {!concepts.length && <div className="empty">Концептов пока нет. Стрим сохраняет сюда свои HTML-концепты; они живут, пока ты их не удалишь.</div>}
      </div>
      <div className="sc-bar" style={{ marginTop: 10 }}>
        <input className="sc-input" style={{ width: 180 }} value={name} onChange={(e) => setName(e.target.value)} placeholder="имя концепта" />
        <textarea className="sc-input" style={{ flex: 1, minHeight: 60 }} value={paste} onChange={(e) => setPaste(e.target.value)} placeholder="вставь HTML концепта" />
        <button className="sc-btn accent" onClick={addPaste}>Сохранить</button>
      </div>
    </div>
  );
}
