import { invoke } from '@tauri-apps/api/core';

export async function readKnowledge(path, fallback) {
  const chunks = [];
  let startLine = 1;
  do {
    let part;
    try { part = await invoke('sx_knowledge_read', { path, startLine, maxLines: 1000 }); }
    catch (error) {
      if (startLine === 1 && /os error (2|3)\b|No such file/i.test(String(error))) return fallback;
      throw error;
    }
    chunks.push(part.content);
    startLine += 1000;
    if (startLine > part.lines) break;
  } while (true);
  return JSON.parse(chunks.join('\n'));
}
