// liveStatus.js — единый «живой статус» работы СТРИМ: фаза, шаги инструментов, задействованные агенты.
// Его пишет agentChat.js, читают LivePreloader (чат) и AgentGraph (карта агентов).
const listeners = new Set();
let st = { active: false, phase: '', model: '', startedAt: 0, steps: [], agents: [], history: [], route: null };
let seq = 0;

function snap() { return { ...st, steps: st.steps.slice(), agents: st.agents.slice(), history: st.history.slice() }; }
function emit() {
  const s = snap();
  listeners.forEach((f) => { try { f(s); } catch (e) { void e; } });
}

export const live = {
  get: snap,
  subscribe(fn) { listeners.add(fn); fn(snap()); return () => listeners.delete(fn); },
  begin() { st = { ...st, active: true, phase: 'Думаю', model: '', startedAt: Date.now(), steps: [], agents: [] }; emit(); },
  phase(label, model) { st = { ...st, phase: label, model: model || st.model }; emit(); },
  stepStart(label) {
    seq += 1;
    const id = seq;
    st = { ...st, steps: [...st.steps, { id, label: String(label), state: 'run', t0: Date.now() }].slice(-40) };
    emit();
    return id;
  },
  stepEnd(id, ok, ms) {
    st = { ...st, steps: st.steps.map((s) => (s.id === id ? { ...s, state: ok ? 'ok' : 'fail', ms: ms || Date.now() - s.t0 } : s)) };
    emit();
  },
  agents(list) {
    const ids = (Array.isArray(list) ? list : []).map((x) => String((x && (x.id || x.name || x.agent)) || x || '')).filter(Boolean);
    st = { ...st, agents: ids, history: [...ids, ...st.history.filter((h) => !ids.includes(h))].slice(0, 12) };
    emit();
  },
  route(r) { st = { ...st, route: { ...r, at: Date.now() } }; emit(); },
  end() { st = { ...st, active: false, phase: '' }; emit(); },
};
