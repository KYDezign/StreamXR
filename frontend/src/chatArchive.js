import { withMessageIds } from './chatSessions.js';

export async function openChatArchive(legacy, invoke, browserStorage) {
  const archive = invoke ? await invoke('sx_chat_sessions') : [];
  const revisions = new Map();
  const saved = new Map();
  const initial = withMessageIds(legacy);
  for (const { session, rows, revision } of archive) {
    initial[session] = rows;
    saved.set(session, rows);
    revisions.set(session, revision);
  }
  let queue = Promise.resolve();
  async function write(chats) {
    if (!invoke) {
      browserStorage.setItem('streamxr.chats', JSON.stringify(Object.fromEntries(Object.entries(chats)
        .map(([key, rows]) => [key, rows.filter(m => m.role !== 'ask')]))));
      return;
    }
    for (const [session, rows] of Object.entries(chats)) {
      if (rows === saved.get(session)) continue;
      const revision = await invoke('sx_chat_save', { session, rows: rows.filter(row => row.role !== 'ask'),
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