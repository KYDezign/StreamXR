// A dataset contains plain strings. Cells are rendered as text, including spreadsheet formulas.
export const CSV_LIMITS = { bytes: 256 * 1024, columns: 48, rows: 2500, cell: 4096 };
export const DELIMITERS = [',', ';', '\t'];

function headerDelimiter(text) {
  const counts = new Map(DELIMITERS.map(d => [d, 0]));
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '"') {
      if (quoted && text[i + 1] === '"') i++;
      else quoted = !quoted;
    } else if (!quoted) {
      if (ch === '\n' || ch === '\r') break;
      if (counts.has(ch)) counts.set(ch, counts.get(ch) + 1);
    }
  }
  return DELIMITERS.reduce((best, d) => counts.get(d) > counts.get(best) ? d : best);
}

export function validateDataset(data) {
  if (!data || !Array.isArray(data.columns) || !data.columns.length || data.columns.length > CSV_LIMITS.columns ||
      !Array.isArray(data.rows) || data.rows.length > CSV_LIMITS.rows) throw new Error('Неверные размеры набора данных.');
  const headers = new Set();
  for (const name of data.columns) {
    if (typeof name !== 'string' || !name.trim() || Array.from(name).length > 120) throw new Error('Укажите название каждого столбца длиной до 120 символов.');
    const key = name.trim().toLowerCase();
    if (headers.has(key)) throw new Error('Повторяется название столбца: ' + name);
    headers.add(key);
  }
  for (const [i, row] of data.rows.entries()) {
    if (!Array.isArray(row) || row.length !== data.columns.length || row.some(c => typeof c !== 'string' || Array.from(c).length > CSV_LIMITS.cell)) {
      throw new Error('Проверьте число или длину полей в записи ' + (i + 2) + '.');
    }
  }
  return data;
}

export function readCsv(text, delimiter = 'auto') {
  if (typeof text !== 'string' || !text.trim()) throw new Error('CSV-файл пуст.');
  if (new TextEncoder().encode(text).length > CSV_LIMITS.bytes) throw new Error('Максимальный размер CSV — 256 КБ.');
  if (text.includes('\0')) throw new Error('Ожидается текстовый CSV. Проверьте формат и кодировку.');
  text = text.replace(/^\uFEFF/, '').replace(/^(?:\r\n|\r|\n)+/, '');
  const separator = delimiter === 'auto' ? headerDelimiter(text) : delimiter;
  if (!DELIMITERS.includes(separator)) throw new Error('Неизвестный разделитель CSV.');
  const records = [];
  let row = [], cell = '', quoted = false, closed = false, started = false;
  const finishRecord = () => {
    if (started || row.length || cell.length) {
      row.push(cell);
      if (row.length > CSV_LIMITS.columns) throw new Error('В CSV допускается до 48 столбцов.');
      records.push(row);
      if (records.length > CSV_LIMITS.rows + 1) throw new Error('В CSV допускается до 2500 записей.');
    }
    row = []; cell = ''; closed = false; started = false;
  };
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch !== '"') cell += ch;
      else if (text[i + 1] === '"') { cell += '"'; i++; }
      else { quoted = false; closed = true; }
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      finishRecord();
    } else if (ch === separator) {
      if (row.length + 1 >= CSV_LIMITS.columns) throw new Error('В CSV допускается до 48 столбцов.');
      row.push(cell); cell = ''; closed = false; started = true;
    } else if (closed || (ch === '"' && cell.length)) {
      throw new Error('Лишний символ рядом с кавычками в записи ' + (records.length + 1) + '.');
    } else if (ch === '"') {
      quoted = true; started = true;
    } else { cell += ch; started = true; }
  }
  if (quoted) throw new Error('В CSV не закрыты кавычки.');
  finishRecord();
  const [header = [], ...rows] = records;
  const columns = header.map(name => name.trim());
  return { ...validateDataset({ columns, rows }), delimiter: separator };
}

export async function decodeCsvFile(file, encoding = 'utf-8') {
  if (file.size > CSV_LIMITS.bytes) throw new Error('Максимальный размер CSV — 256 КБ.');
  try {
    return new TextDecoder(encoding, { fatal:true }).decode(await file.arrayBuffer());
  } catch {
    throw new Error('Не удалось прочитать CSV в выбранной кодировке.');
  }
}
