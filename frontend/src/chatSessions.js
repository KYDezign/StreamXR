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

export async function readChatFiles(files) {
  const entries = [];
  let total = 0;
  for (const file of files) {
    if (!/\.(txt|md|csv|json|log|xml|yaml|yml|html|css|js|jsx|ts|tsx|py|rs|toml|ini|sql)$/iu.test(file.name))
      throw new Error('Не удалось прочитать «' + file.name + 'Не удалось прочитать файл как текст. Для чертежа или картинки выбери PNG, JPG, WEBP или BMP — они уходят зрячей модели.');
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
    entries.push({ name: file.name, body });
  }
  return entries;
}

export function attachmentPrompt(text, files) {
  return [text.trim() || 'Проанализируй приложенный материал.', ...files.map(file =>
    'Файл «' + file.name + '»\n' + file.body)].join('\n\n');
}
