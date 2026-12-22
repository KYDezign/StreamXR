// The journal is a read-only projection of an order, never a request to a model.
export function readProgress(project, data) {
  if (!project || data?.project !== project || !Number.isSafeInteger(data.now) ||
      !Array.isArray(data.goals) || data.goals.some(g => !Number.isSafeInteger(g?.id) ||
        typeof g.state !== 'string' || !Array.isArray(g.events))) {
    throw Error('Invalid project snapshot');
  }
  return {project, now:data.now, goals:data.goals, status:'online'};
}

export function duration(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  if (s >= 3600) return Math.floor(s/3600)+' ч '+Math.floor(s%3600/60)+' мин';
  if (s < 60) return s+' с';
  return Math.floor(s/60)+' мин '+s%60+' с';
}

export function activity(g, now) {
  const state = {paused:'Пауза', blocked:'Нужна проверка', done:'Завершено',
    stopped:'Остановлено', stopping:'Останавливается', unconfirmed:'Остановка не подтверждена'};
  if (g.state !== 'active') return {label:state[g.state] || 'Статус не подтверждён'};
  if (g.lease && g.lease <= now) return {label:'Нет подтверждения от исполнителя'};
  if (g.lease > now && g.started > 0 && g.started <= now) {
    return {running:true, label:'В работе', elapsed:duration(now-g.started)};
  }
  if (g.due > now) return {label:'Ожидание · ещё '+duration(g.due-now)};
  return {label:'Ожидание этапа'};
}

// The verification practice can be active while the current object still needs revision.
export function lessonView(lesson) {
  const states = {trial:'испытание', active:'в работе', withdrawn:'отозван'};
  if (!lesson || !Object.hasOwn(states,lesson.state) || typeof lesson.origin!=='string' ||
      !lesson.origin.trim() || !Number.isSafeInteger(lesson.version) || lesson.version<1) return null;
  const count = key => Number.isSafeInteger(lesson[key]) && lesson[key]>=0 ? lesson[key] : '—';
  return {
    summary:'Навык проверки · '+lesson.origin+' · '+states[lesson.state],
    version:lesson.version,
    metrics:[['Проверок с навыком',count('applied')],['Других объектов с полным применением',count('transferred')],
      ['Объектов с повторной проверкой версии',count('compared')],
      ...(lesson.compared>0 ? [['Дефектов устранено',count('cleared')],['Дефектов осталось',count('persisted')]] : [])],
  };
}

export function profile(g) {
  const channel = {qwen:'MCP · Qwen Code', codex:'MCP · Codex', local:'Локально'}[g.provider];
  return [channel || g.provider, g.model, g.effort].filter(Boolean).join(' · ');
}

// Only one request in flight per subscription. Closing the project invalidates late replies.
export function subscribeProgress(project, call, publish, page = document) {
  let stopped = false, inFlight = false, timer;
  async function refresh() {
    if (stopped || inFlight) return;
    clearTimeout(timer);
    if (page.hidden) return;
    inFlight = true;
    let delay = 2500;
    try {
      const result = readProgress(project, await call({action:'progress',project}));
      if (!stopped) publish(result);
      if (!result.goals.some(g => g.state === 'active')) delay = 6000;
    } catch (error) {
      // Drop data immediately on revocation or failure. Never keep a green "live" badge.
      const denied = String(error).includes('нет доступа к этому проекту');
      if (!stopped) publish({project, goals:[], status:denied ? 'denied' : 'offline'});
      delay = 7500;
    } finally {
      inFlight = false;
      if (!stopped && !page.hidden) timer = setTimeout(refresh, delay);
    }
  }
  function resume() {
    if (!page.hidden && !stopped) {
      publish({project,goals:[],status:'loading'});
      refresh();
    }
  }
  page.addEventListener('visibilitychange', resume);
  refresh();
  return () => {
    stopped = true;
    clearTimeout(timer);
    page.removeEventListener('visibilitychange', resume);
  };
}
