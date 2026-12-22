export function chatScope(projectId, mode) {
  return (projectId || 'none') + ':' + mode;
}

export function sessionRows(chats, scope) {
  const keys = [scope, ...Object.keys(chats).filter(key => key.startsWith(scope + ':'))];
  return keys.map(key => {
    const items = chats[key] || [];
    const first = items.find(row => row.role === 'user');
    return { key, label: first?.content?.split('\n')[0]?.slice(0, 55) || (key === scope ? 'Основная сессия' : 'Новая сессия'),
      time: items.at(-1)?.time || 0 };
  }).sort((a, b) => b.time - a.time);
}

export function withMessageIds(chats) {
  return Object.fromEntries(Object.entries(chats || {}).filter(([, rows]) => Array.isArray(rows)).map(([key, rows]) =>
    [key, rows.filter(Boolean).map(row => row.id ? row : { ...row, id: crypto.randomUUID() })]));
}

export function sameMessage(a, b) {
  return Boolean(a && b && a.session === b.session && a.message === b.message);
}

const IMAGE_FILE = /\.(png|jpe?g|webp|bmp|gif|tiff?)$/iu;
const TEXT_FILE = /\.(txt|md|csv|json|log|xml|yaml|yml|html|css|js|jsx|ts|tsx|py|rs|toml|ini|sql)$/iu;

export async function readChatFiles(files) {
  const entries = [];
  let total = 0;
  for (const file of files) {
    if (IMAGE_FILE.test(file.name)) {
      total += file.size;
      if (total > 8 * 1024 * 1024) throw new Error('Изображения до 8 МБ на сообщение.');
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = '';
      for (let i = 0; i < bytes.length; i += 8192) {
        binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
      }
      entries.push({ name: file.name, kind: 'image', image: btoa(binary) });
      continue;
    }
    if (!TEXT_FILE.test(file.name))
      throw new Error('Файл «' + file.name + '» не поддержан. Текст: txt, md, csv, json, код. Чертежи: png, jpg, webp, bmp.');
    total += file.size;
    if (total > 256 * 1024) throw new Error('За одно сообщение можно приложить до 256 КБ текста.');
    const bytes = new Uint8Array(await file.arrayBuffer());
    let body;
    try {
      const encoding = bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le' :
        bytes[0] === 0xfe && bytes[1] === 0xff ? 'utf-16be' : 'utf-8';
      body = new TextDecoder(encoding, { fatal: true }).decode(bytes);
    } catch { throw new Error('Проверьте кодировку файла «' + file.name + '». Поддерживаются UTF-8 и UTF-16.'); }
    if (body.includes('\0')) throw new Error('Файл «' + file.name + '» содержит двоичные данные.');
    entries.push({ name: file.name, kind: 'text', body });
  }
  return entries;
}

export function attachmentPrompt(text, files) {
  const parts = [text.trim() || 'Проанализируй приложенный материал.'];
  for (const file of files) {
    if (file.kind === 'image') parts.push('Изображение «' + file.name + '» приложено к сообщению.');
    else parts.push('Файл «' + file.name + '»\n' + file.body);
  }
  return parts.join('\n\n');
}
