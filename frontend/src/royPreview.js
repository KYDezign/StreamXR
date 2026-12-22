export const angles = {beauty:'Рендер',iso:'Общий вид',front:'Спереди',right:'Справа',top:'Сверху'};
export function selectedView(build, choice) {
  return choice && choice!=='beauty' ? choice : build.hasBeauty===true ? 'beauty' : 'iso';
}

const digest = value => typeof value==='string' && /^[a-f0-9]{64}$/i.test(value);
const ordinal = value => Number.isSafeInteger(value) && value>0;
export const versionId = b => b.version+':'+b.revision;

export function versions(items) {
  if (!Array.isArray(items)) return [];
  return items.filter(b=>ordinal(b?.version) && digest(b.revision) &&
    Number.isSafeInteger(b.phase) && b.phase>=0 && typeof b.label==='string' &&
    typeof b.reviewed==='boolean' && typeof b.rework==='boolean').sort((a,b)=>b.version-a.version);
}

export function selectVersion(items, pinned) {
  return items.find(b=>versionId(b)===pinned) || items.find(b=>!b.archived && b.phase===0) ||
    items.find(b=>!b.archived) || items.find(b=>b.phase===0) || items[0];
}

export function versionTitle(b) {
  const phase = b.phase===0 ? 'Основная сцена' : 'Этап '+(b.phase+1);
  return ['№'+b.version,phase,b.label!==phase && b.label].filter(Boolean).join(' · ');
}

// Один запрос на видимый ракурс, даже если на экране одновременно обзор и журнал.
export function createPreviewReader(call,project) {
  const pending = new Map();
  return async function read(goal,version,revision,view) {
    if (!project || !ordinal(goal) || !ordinal(version) || !digest(revision) || !Object.hasOwn(angles,view)) throw Error();
    const request = {action:'preview',project,goal,version,revision,view};
    const id = JSON.stringify(request);
    if (pending.has(id)) return pending.get(id);
    const task = call(request).then(data=>{
      if (data?.project!==project || data.goal!==goal || data.version!==version ||
          data.revision!==revision || data.view!==view || data.error ||
          typeof data.image!=='string' || !/^data:image\/jpeg;base64,[a-zA-Z0-9+/]+={0,2}$/.test(data.image)) throw Error();
      return data.image;
    });
    pending.set(id,task);
    try { return await task; }
    finally { pending.delete(id); }
  };
}

// При смене версии или проекта поздний ответ не должен заменять видимый снимок.
export function watchPreview(node, read, publish, page=document, Observer=globalThis.IntersectionObserver) {
  let closed=false, started=false, visible=!Observer;
  const observer = Observer && new Observer(([entry])=>{
    visible=entry.isIntersecting;
    refresh();
  });
  async function refresh() {
    if (closed || started || page.hidden || (!visible && !node.querySelector?.('dialog[open]'))) return;
    started=true;
    let image=null;
    try { image=await read(); } catch { /* Текст системной ошибки не выводим. */ }
    if (!closed) publish(image);
  }
  observer?.observe(node);
  page.addEventListener('visibilitychange',refresh);
  refresh();
  return ()=>{
    closed=true;
    observer?.disconnect();
    page.removeEventListener('visibilitychange',refresh);
  };
}
