// liveStatus.js — единый «живой статус» работы СТРИМ: фаза, шаги инструментов, задействованные агенты.
// Его пишет agentChat.js, читают LivePreloader (чат) и AgentGraph (карта агентов).
const listeners = new Set();
let st = { active: false, phase: '', model: '', startedAt: 0, steps: [], agents: [], history: [], route: null, workflow: {} };
let seq = 0;

function snap() { return { ...st, steps: st.steps.slice(), agents: st.agents.slice(), history: st.history.slice() }; }
function emit() {
  const s = snap();
  listeners.forEach((f) => { try { f(s); } catch (e) { void e; } });
}

export const live = {
  get: snap,
  subscribe(fn) { listeners.add(fn); fn(snap()); return () => listeners.delete(fn); },
  begin() { st = { ...st, active: true, phase: 'Думаю', model: '', startedAt: Date.now(), steps: [], agents: [], workflow: {}, route: null, phases: [] }; emit(); },
  task(request, projectPath) { st = { ...st, request, projectPath, planned: [] }; emit(); },
  workflow(id, state, detail) { st = { ...st, workflow: { ...st.workflow, [id]: { state, detail } } }; emit(); },
  plan(labels) { st = { ...st, planned: labels.slice() }; emit(); },
  phase(label, model) {
    const activeModel = model || st.model;
    const history = st.phases || [];
    const previous = history.at(-1);
    const phases = st.active && (previous?.label !== label || previous?.model !== activeModel)
      ? [...history, { label, model: activeModel, t: Date.now() }].slice(-500) : history;
    st = { ...st, phase: label, model: activeModel, phases }; emit();
  },
  stepStart(label) {
    seq += 1;
    const id = seq;
    st = { ...st, planned: (st.planned || []).slice(1), steps: [...st.steps, { id, label: String(label), state: 'run', t0: Date.now() }].slice(-40) };
    emit();
    return id;
  },
  stepEnd(id, ok, ms) {
    st = { ...st, steps: st.steps.map((s) => (s.id === id ? { ...s, state: ok ? 'ok' : 'fail', ms: ms || Date.now() - s.t0 } : s)) };
    emit();
  },
  agents(list) {
    const ids = (Array.isArray(list) ? list : []).map((x) => String((x && (x.id || x.name || x.agent)) || x || '')).filter(Boolean);
    st = { ...st, agents: ids, history: [...ids, ...(st.history || []).filter((h) => !ids.includes(h))].slice(0, 12) };
    emit();
  },
  route(r) { st = { ...st, route: { ...r, at: Date.now() } }; emit(); },
  end() {
    const workflow = Object.fromEntries(Object.entries(st.workflow).map(([id, item]) => [id, item.state === 'run' ? { ...item, state: 'pause' } : item]));
    st = { ...st, active: false, phase: '', workflow }; emit();
  },
};
