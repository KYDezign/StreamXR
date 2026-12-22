import { withMessageIds } from './chatSessions.js';

// Памятка из личного чата Роя существует только в памяти текущего окна.
const persistent = m => m.role !== 'ask' && !m.royContext;
const restored = rows => rows.some(m => m.royContext) ? rows.filter(m => !m.royContext) : rows;

export async function openChatArchive(legacy, invoke, browserStorage) {
  const archive = invoke ? await invoke('sx_chat_sessions') : [];
  const revisions = new Map();
  const saved = new Map();
  const initial = withMessageIds(legacy);
  for (const key of Object.keys(initial)) initial[key] = restored(initial[key]);
  for (const { session, rows, revision } of archive) {
    initial[session] = restored(rows);
    saved.set(session, rows);
    revisions.set(session, revision);
  }
  let queue = Promise.resolve();
  async function write(chats) {
    if (!invoke) {
      browserStorage.setItem('streamxr.chats', JSON.stringify(Object.fromEntries(Object.entries(chats)
        .map(([key, rows]) => [key, rows.filter(persistent)]))));
      return;
    }
    for (const [session, rows] of Object.entries(chats)) {
      if (rows === saved.get(session)) continue;
      const revision = await invoke('sx_chat_save', { session, rows: rows.filter(persistent),
        expected: revisions.get(session) ?? null });
      saved.set(session, rows);
      revisions.set(session, revision);
    }
  }
  return { initial, persist(chats) {
    queue = queue.catch(() => {}).then(() => write(chats));
    return queue;
  } };
}