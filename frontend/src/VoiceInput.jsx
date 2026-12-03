import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';

export default function VoiceInput({ disabled, onText, onNotice }) {
  const active = useRef(null);
  const mounted = useRef(true);
  const [levels, setLevels] = useState(null);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      const id = active.current; active.current = null;
      if (id) void invoke('sx_voice_cancel', { id }).catch(() => {});
    };
  }, []);
  async function toggle() {
    if (active.current) {
      const id = active.current; active.current = null; setLevels(null);
      await invoke('sx_voice_cancel', { id }).catch(e => onNotice(String(e)));
      return;
    }
    const id = crypto.randomUUID(); active.current = id;
    let unsubscribe;
    setLevels(Array(22).fill(0)); onNotice('Подключаю микрофон…');
    try {
      unsubscribe = await listen('sx-voice-level', ({payload}) => {
        if (payload.id !== active.current) return;
        setLevels(values => [...(values || []).slice(1), payload.level]); onNotice('Говорите');
      });
      if (!mounted.current || active.current !== id) return;
      const text = await invoke('sx_voice_dictate', { id });
      if (mounted.current && active.current === id) { onText(text); onNotice('Фраза добавлена в сообщение'); }
    } catch(e) { if (mounted.current && active.current === id) onNotice(String(e.message || e)); }
    finally { unsubscribe?.(); if (active.current === id) { active.current = null; if (mounted.current) setLevels(null); } }
  }
  return <><button type="button" disabled={disabled && !levels} aria-pressed={Boolean(levels)} aria-label={levels ? 'Отменить диктовку' : 'Диктовать сообщение'}
    title={levels ? 'Отменить диктовку' : 'Локальная диктовка'} onClick={toggle}>
    <svg aria-hidden="true" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.6">
      <rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8"/></svg></button>
    {levels && <span className="ds-voice-level" aria-label="Уровень звука">{levels.map((v,i) =>
      <i key={i} style={{height: Math.max(2, Math.sqrt(v / 100) * 20) + 'px'}} />)}</span>}</>;
}