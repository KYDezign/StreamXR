// Логика СТРИМ без React и Tauri: фильтр запроса, опыт, промпт, разбор вызовов инструментов.

// ---------- фильтр запроса ----------
const SECRET_PATTERNS = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}\b/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,

  /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
  /\b220[0-4]\d{13}\b/g,
  /\b(ghp_[A-Za-z0-9]{36}|glpat-[A-Za-z0-9_-]{20,})\b/g];
const KEYWORD_SECRET = /((?:api[_\s-]?key|token|secret|password|passwd|пароль|ключ|токен)\s*[:=]\s*)(\S{6,})/gi;
const USER_PATH = /([A-Za-z]:\\Users\\)[^\\\r\n]{1,40}/gi;

/** Убирает из запроса ключи, пароли и имя пользователя Windows. */
export function sanitizeRequest(text) {
  let clean = String(text || '').replace(/\r\n/g, '\n').replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  let count = 0;
  const bump = () => { count += 1; return '***'; };
  for (const re of SECRET_PATTERNS) clean = clean.replace(re, bump);
  clean = clean.replace(KEYWORD_SECRET, (_, head) => { count += 1; return `${head}***`; });
  clean = clean.replace(USER_PATH, (_, head) => { count += 1; return `${head}<user>`; });
  return { clean, redacted: count };
}

// Продолжения распознаются до поиска, маршрутизации и выбора инструментов.
function isFigmaReadyReply(text) {
  return /^\s*(?:(?:плагин|мост|(?:figma|фигм[уа]))\s+(?:запустил[аи]?|открыл[аи]?|подключил[аи]?|запущен[ао]?|открыт[ао]?|подключ[её]н[ао]?|работает)|(?:запустил[аи]?|открыл[аи]?|подключил[аи]?)\s+(?:плагин|мост|figma|фигму))[\s.!)]*$/iu.test(String(text || ''));
}

export function isTaskStatusRequest(text) {
  const question = String(text || '').trim().replace(/[.!?…]+$/u, '');
  return /^(?:что\s+за\s*шаг|какой\s+(?:(?:сейчас|текущий)\s+)?шаг|на\s+каком\s+шаге(?:\s+(?:ты|остановился|остановилась))?|что\s+мешает(?:\s+(?:работе|продолжить))?|почему\s+(?:остановился|остановилась|остановилось)|(?:покажи|скажи)\s+(?:статус|прогресс)(?:\s+(?:задачи|поручения))?)$/iu.test(question);
}

// Review or repair inherits an existing deliverable when the request refers to completed work
// and supplies no new target. Keep explicit names, paths, tools and concrete new work separate.
export function isContextualRevision(text) {
  const request = String(text || '').trim().toLowerCase().replaceAll('ё', 'е');
  if (!request || request.includes('\n') || extractPaths(request).length
      || /[«»“”"`]|https?:|(?:^|[^\p{L}])(?:figma|фигм\p{L}*|blender|блендер\p{L}*|unreal|powerpoint|excel|word|streamxr)(?!\p{L})/iu.test(request)) return false;
  const change = /(?:^|[^\p{L}])(?:исправ\p{L}*|устрани\p{L}*|почини\p{L}*|доработай|перепроверь)(?!\p{L})/iu.test(request);
  const previousWork = /(?:проведен\p{L}*|выполнен\p{L}*|проделан\p{L}*|сделан\p{L}*|текущ\p{L}*|прежн\p{L}*)\s+(?:работ\p{L}*|результат\p{L}*|поручен\p{L}*)|(?:что|то,?\s+что)\s+(?:было\s+)?(?:уже\s+)?(?:сделан\p{L}*|выполнен\p{L}*)/iu.test(request);
  const genericCorrection = /^(?:исправ\p{L}*|устрани\p{L}*|почини\p{L}*)\s+(?:(?:все|эти|найденные|выявленные|оставшиеся)\s+)*(?:нестыковки|замечания|несоответствия|ошибки|сбои|недочеты)[\s.!?…]*$/iu.test(request);
  const resumeCorrection = /^(?:и[с]?прав(?:ь|ляй)|почини|устрани|доработай|перепроверь)(?:\s+ошибки)?[\s,]+(?:и\s+)?(?:продолжи|продолжай|возобнови)[.!?…]*$/iu.test(request);
  if (genericCorrection || resumeCorrection) return true;
  return change && previousWork
    && /(?:^|[^\p{L}])(?:нестыковк\p{L}*|замечани\p{L}*|несоответстви\p{L}*|ошибк\p{L}*|недочет\p{L}*|сбо[йи]\p{L}*)(?!\p{L})/iu.test(request)
    && !/(?:создай|разработай|добавь|нарисуй|перенеси|запусти|установи|архивируй)\s+\p{L}/iu.test(request);
}

export function isTaskContinuation(text) {
  const shortReply = String(text || '').trim().replace(/[.!?…]+$/u, '').trim();
  if (/^(?:прод[ао]л[жз]а[йи]|прод[ао]л[жз]и|прадолжай|продолжы|прадолжи|погнали|ну[, ]+давай|давай дальше)$/iu.test(shortReply)) return true;
  if (isContextualRevision(text)) return true;
  if (isFigmaReadyReply(text)) return true;
  const reply = String(text || '').trim().replace(/[.!?…]+$/u, '');
  if (/^(?:(?:сначала\s+)?(?:проверь|сверь)(?:\s+(?:результат|состояние|б[эе]клог|вс[её]))?[\s,]+и\s+(?:продолжи|продолжай|возобнови)|(?:переделай|перепроверь)\s+вс[её](?:[\s,]+что\s+(?:уже\s+)?сделал[аи]?)?)$/iu.test(reply)) return true;
  if (/^(?:продолжи|продолжай|возобнови)[\s,]+и\s+если\s+будут\s+(?:трудности(?:\s+и\s+ошибки)?|ошибки)[\s,]+(?:напиши|скажи|сообщи)[\s,]+что\s+мешает(?:\s+работе)?$/iu.test(reply)) return true;
  if (/^(?:делай(?:\s+вс[её]\s+что\s+надо)?[\s,]+разрешаю|разрешаю[\s,]+(?:делай|продолжи|продолжай))$/iu.test(reply)) return true;
  if (/^\s*(?:продолжи|продолжай|возобнови|ещ[её] раз пробуй)\s*[,—-]\s*(?:вс[её]\s+(?:уже\s+)?работает|связь\s+восстановлена|(?:figma|фигма|плагин|мост)\s+(?:работает|открыт[ао]?|запущен[ао]?|подключ[её]н[ао]?))\s*[.!]*$/iu.test(String(text || ''))) return true;
  if (/^\s*(?:продолжи|продолжай|возобнови)\s+(?:разработку\s+)?(?:концепта?|прототипа?|макета?)\s+в\s+(?:figma|фигме)[\s.!)]*$/iu.test(String(text || ''))) return true;
  return /^\s*(?:(?:да|ок(?:ей)?|ok(?:ay)?|давай|делай|поехали|хорошо|согласен|согласна|подтверждаю|разрешаю|yes|y)|(?:продолжай|продолжи|повтори|переделай)(?:[\s,]+(?:и\s+)?(?:дай|покажи)\s+результат)?|(?:дай|покажи)\s+результат|ещ[её]\s+раз(?:[\s,]+(?:пробуй|попробуй|повтори))?|(?:пробуй|попробуй)\s+(?:снова|ещ[её]\s+раз))[\s.!)]*$/iu.test(String(text || ''));
}

export function isTaskReportRequest(text) {
  const request = String(text || '').trim();
  const report = /^(?:напиши|перечисли|покажи|расскажи|составь|выведи|дай|я\s+прошу)\b|^(?:напиши|перечисли|покажи|расскажи|составь|выведи|дай|я\s+прошу)(?=\s)|^отч[её]т\s+по/iu.test(request);
  return report && /журнал|лист\s+(?:с\s+)?ошиб|отч[её]т|ошибк|сбо[йя]|тво[ия]\s+действи|что\s+(?:ты\s+)?(?:сделал|пытался|получилось|не\s+получилось)/iu.test(request)
    && !/(?:и\s+(?:создай|измени|обнови|внеси|исправь|опубликуй)|(?:запиши|сохрани|опубликуй)\s+в)\s+/iu.test(request);
}

export function isComparisonRequest(text) {
  if (isTaskStatusRequest(text)) return true;
  const question = String(text || '').trim().split(/[?\n]/u, 1)[0];
  return /^(?:(?:это|оно|он|она|бэклог|беклог|план)\s+)?(?:соответствует|сопоставь|сравни|сверь)|^проверь\s*[, ]\s*(?:соответствует|совпадает)|^(?:напиши|скажи|напомни|покажи)\s*[, ]\s*что\s+я\s+(?:просил|просила|поручил|поручила)/iu.test(question);
}

export function workRestrictions(text) {
  const clauses = String(text || '').split(/[\n;!?]+|\.(?=\s|$)/u);
  const readOnly = /только\s+(?:для\s+)?чтени[ея]|без\s+записи(?!\p{L})/iu;
  const repository = /репозитори\p{L}*|исходн\p{L}*\s+код\p{L}*/iu;
  const protectRepository = (line) => repository.test(line)
    && (readOnly.test(line) || /не\s+(?:меняй|изменяй|редактируй|правь|перезаписывай|удаляй)/iu.test(line));
  const protectFigma = (line) =>
    /(?:^|[\s:])(?:вся\s+figma|figma|фигма|файл\s+figma)\s*[—–:-]?\s*(?:доступна?\s+)?только\s+(?:для\s+)?чтени[ея]/iu.test(line)
    || /не\s+(?:меняй|изменяй|редактируй)\s+(?:сам\s+)?файл\s+(?:figma|фигмы)/iu.test(line);
  const protectBacklog = (line) => /(?:б[эе]клог|backlog)\s*[—–:-]?\s*(?:только\s+(?:для\s+)?чтени[ея]|без\s+записи)/iu.test(line);
  return {
    repository: clauses.some(protectRepository),
    figma: clauses.some(protectFigma),
    backlog: clauses.some(protectBacklog),
    globalText: (clauses || []).filter((line) => !protectRepository(line) && !protectFigma(line) && !protectBacklog(line)).join('\n'),
  };
}

export function explicitlyReadOnly(text) {
  // SXWIRE_WRITE_OK: явное разрешение записи снимает режим чтения
  if (/(разрешаю|запись\s+разреш|с\s+записью|можно\s+писать|пиши|выполняй\s+запись|выполни\s+запись|записывай|правь|изменяй)/iu.test(String(arguments[0] || ''))) return false;

  const request = workRestrictions(text).globalText;
  return /только\s+(?:для\s+)?чтени[ея]|ничего\s+не\s+(?:меняй|изменяй|создавай)|без\s+записи(?!\p{L})/iu.test(request)
    || request.split(/\r?\n/u).some((line) => {
      const sentence = line.trim();
      if (/^\(\s*без изменений\s*\)[.!]?$/iu.test(sentence)) return false;
      return /(?:^без\s+изменений[.!]?$|(?:прочитай|проверь|проанализируй|осмотри|изучи).{0,180}\sбез\s+изменений(?!\p{L}))/iu.test(sentence);
    });
}

export function extractFigmaOutputPages(text, date = new Date()) {
  const request = String(text || '');
  const day = [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map((part) => String(part).padStart(2, '0')).join('-');
  const pages = [];
  for (const [, prefix, rest] of request.matchAll(/(?:^|[^\p{L}])((?:не\s+)?(?:(?:создай|создать|сделай|сделать)\s+(?:для\s+этого\s+)?(?:в\s+(?:figma|фигме)\s+)?(?:(?:новую|отдельную)\s+)?страницу|(?:разработай|собери|размести)[^.\n]{0,100}?\s+на\s+(?:новой\s+)?странице))\s*:?\s+([^\r\n]+)/gimu)) {
    if (/^не\s/iu.test(prefix)) continue;
    const literal = rest.match(/^[`«“"]([^`»”"]+)[`»”"]/u)?.[1];
    const [title, example] = rest.split(/,\s*например\s*,?\s*/iu, 2);
    let name = (literal || title.split(/\s+и\s+(?=(?:нанеси|внеси|воспроизведи|полностью|размести|добавь|собери|перенеси))|,\s*(?=опираясь|используя)/iu, 1)[0].split(/\.(?=\s|$)/u, 1)[0]).trim().replace(/\s*\[Текущая дата\]/iu, ' ' + day);
    if (/\[Версия\]/iu.test(name)) {
      const exampleTitle = example?.match(/^[`«“"]?([^`»”"\r\n]+?\|\s*v\d+(?:\.\d+)*)/iu)?.[1];
      name = exampleTitle?.trim() || name.replace(/\[Версия\]/iu, 'v1.0');
    }
    if (name && !/^(?:в\s|для\s|с\s|назови|исходную|где\b|которая\b)/iu.test(name)) pages.push(name);
  }
  if (/ссылк(?:ами|и)\s+на\s+страницы[^\r\n.]*\bPrototype\b/iu.test(request) && /кликабельн\p{L}*\s+прототип/iu.test(request)) pages.push('Prototype');
  return [...new Set(pages)].slice(0, 12);
}

export function needsWorkPlan(text) {
  if (isComparisonRequest(text)) return false;
  return /(?:^|[^\p{L}])(?:созда(?:[йтьл]|вай(?:те)?)|разработ(?:ай|ать|ал|ал[аи])|сдела(?:й|ть|л)|добав(?:ь|ить)|обнов(?:и|ить)|исправ(?:ь|ить)|измени(?:ть)?|перенес[иёт]|перенести|удали(?:ть)?|собер[иёт]|собрать|настрой|настроить|спроектируй|спроектировать|реализуй|реализовать|архивируй|заархивируй|запуст[ии]|запустить|установи(?:ть)?|экспортируй|растри[зс]уй|переименуй|подключи|переключи|замени|запиши|сохрани|выполни|приступай|переработай|улучши|отрисуй|нарисуй|объедини|разграничь|оформи)(?!\p{L})/iu.test(String(text || ''));
}

export function needsSourceResearch(text) {
  if (/(?:начни|начинай|начать)\s+с\s+(?:изуч|исслед|анализ|проверк)/iu.test(text)) return true;
  return /(?:сначала|сперва)\s+(?:[^.\n]{0,45}\s+)?(?:изуч|исслед|проверь|прочит|проанализ|осмотр)|(?:после\s+(?:того\s+как\s+|полного\s+)?(?:вс[её]\s+)?(?:изуч|анализ|исслед|провер))|(?:изучи|исследуй|проанализируй|прочитай|проверь).{0,650}(?:затем|потом|далее)/isu.test(String(text || ''));
}

export function sourcePageRole(name, project) {
  const label = String(name || '');
  if (/(?:архив|archive)(?:\s|$)|^\s*99\D/iu.test(label)) return 'archive';
  if (/(?:только\s+(?:для\s+)?(?:ue\d*|unreal|анрил)|(?:ue\d*|unreal)\s+only)/iu.test(label)
      && !/unreal|ue\d|анрил/iu.test(String(project || ''))) return 'excluded';
  const exclusive = label.match(/только\s+для\s+«([^»]+)»/iu);
  if (exclusive && !String(project || '').toLocaleLowerCase().includes(exclusive[1].toLocaleLowerCase())) return 'excluded';
  if (/прототип|prototype|черновик/iu.test(label)) return 'output';
  if (/компонент|components|ui\s*kit/iu.test(label)) return 'library';
  return 'reference';
}

export function mentionsFigmaEditor(text) {
  const input = String(text || '');
  if (/https?:\/\/(?:www\.)?figma\.com\//iu.test(input)) return true;
  const withoutCodeFiles = input.replace(/[^\s<>"'«»\x60()]+\.(?:[cm]?[jt]sx?|rs|py|json|css|toml|html|md)\b/giu, ' ');
  return /figma|фигм/iu.test(withoutCodeFiles);
}

export function isFigmaWorkRequest(text) {
  return /figma|фигм/iu.test(text) && /созда|сдела|добав|собер|отрис|разработ|доработ|продолж|спроект|исправ|переключ|открой|измени|переимен|экспорт/iu.test(text);
}

export function resolveTaskRequest(text, payload, savedPrompt) {
  const sanitized = sanitizeRequest(text);
  if (!isTaskContinuation(sanitized.clean)) return sanitized;
  const previous = (payload || []).filter(({ role }) => role === 'user').slice(0, -1)
    .findLast(({ content }) => content && !isTaskContinuation(content) && !isComparisonRequest(content));
  const task = sanitizeRequest((isContextualRevision(sanitized.clean) && savedPrompt) || previous?.content || savedPrompt);
  if (!task.clean || ((isFigmaReadyReply(sanitized.clean) || /(?:продолжи|продолжай|возобнови).*\bfigma\b/iu.test(sanitized.clean))
      && !/figma|фигм/iu.test(task.clean))) return sanitized;
  return { clean: task.clean, redacted: task.redacted + sanitized.redacted, resumed: true };
}

// Смысловая схема компактного экрана. Модель выбирает содержание, геометрию собирает приложение.
const figmaTextField = (maxLength) => ({ type: 'string', minLength: 1, maxLength });
export const figmaScreenSchema = {
  type: 'object', additionalProperties: false,
  required: ['title', 'status', 'summary', 'sections', 'primaryAction'],
  properties: {
    title: figmaTextField(64), status: figmaTextField(38), summary: figmaTextField(140),
    sections: { type: 'array', minItems: 1, maxItems: 3, items: {
      type: 'object', additionalProperties: false, required: ['title', 'items'],
      properties: { title: figmaTextField(44), items: { type: 'array', minItems: 1, maxItems: 3, items: figmaTextField(120) } },
    } },
    primaryAction: figmaTextField(36), secondaryAction: figmaTextField(36),
  },
};

export function composeFigmaScreen(content, frameName) {
  const width = 424;
  const pad = 24;
  const inner = width - pad * 2;
  // Тёмные цвета и размеры из локального СТРИМ UI Kit.
  const colors = { surface: '#1C1C1E', inset: '#2C2C2E', border: '#38383A', text: '#F2F2F7',
    muted: '#C7C7CC', accent: '#5B63F0', statusText: '#CFD1FF', statusSurface: '#303354' };
  const text = (name, characters, x, y, size, color, weight = 400, textWidth = inner) => {
    const value = characters.trim().replace(/\s+/gu, ' ');
    const limit = Math.max(1, Math.floor(textWidth / (size * 0.72)));
    const words = value.split(' ').flatMap((word) => word.match(new RegExp(`.{1,${limit}}`, 'gu')) || []);
    const lines = [];
    for (const word of words) {
      const index = lines.length - 1;
      if (index >= 0 && lines[index].length + word.length + 1 <= limit) lines[index] += ' ' + word;
      else lines.push(word);
    }
    const lineHeight = Math.ceil(size * 1.4);
    return { node: { type: 'TEXT', name, characters: lines.join('\n'), x, y, width: textWidth,
      fontFamily: 'Inter', fontSize: size, fontWeight: weight, lineHeight, color }, height: lines.length * lineHeight };
  };
  const frame = (name, x, y, frameWidth, height, fills, radius, children, stroke) => ({
    type: 'FRAME', name, x, y, width: frameWidth, height, fills, cornerRadius: radius, children,
    ...(stroke ? { stroke, strokeWeight: 1, strokeAlign: 'INSIDE' } : {}),
  });
  const children = [];
  let y = pad;
  const statusWidth = Math.min(inner, Math.max(100, content.status.length * 9 + 24));
  const status = text('Статус', content.status, 12, 6, 12, colors.statusText, 600, statusWidth - 24);
  children.push(frame('Статус', pad, y, statusWidth, status.height + 12, colors.statusSurface, 8, [status.node]));
  y += status.height + 26;
  const title = text('Заголовок', content.title, pad, y, 24, colors.text, 600);
  children.push(title.node);
  y += title.height + 6;
  const summary = text('Описание', content.summary, pad, y, 14, colors.muted);
  children.push(summary.node);
  y += summary.height + 18;
  for (const section of content.sections) {
    const heading = text('Заголовок раздела', section.title, 14, 12, 15, colors.text, 600, inner - 28);
    const rows = [heading.node];
    let rowY = 12 + heading.height + 6;
    for (const item of section.items) {
      const line = text('Строка', item, 14, rowY, 14, colors.muted, 400, inner - 28);
      rows.push(line.node);
      rowY += line.height + 5;
    }
    children.push(frame(section.title, pad, y, inner, rowY + 8, colors.inset, 12, rows));
    y += rowY + 18;
  }
  const button = (label, x, buttonY, buttonWidth, primary) => {
    const caption = text('Подпись', label, 8, 0, 14, primary ? '#FFFFFF' : colors.text, 600, buttonWidth - 16);
    const height = Math.max(44, caption.height + 18);
    caption.node.y = (height - caption.height) / 2;
    caption.node.textAlign = 'CENTER';
    return frame(label, x, buttonY, buttonWidth, height, primary ? colors.accent : colors.surface,
      12, [caption.node], primary ? undefined : '#636366');
  };
  if (content.secondaryAction) {
    const secondary = button(content.secondaryAction, pad, y, inner, false);
    const primary = button(content.primaryAction, pad, y, inner, true);
    if (content.secondaryAction.length <= 18 && content.primaryAction.length <= 22) {
      children.push(button(content.secondaryAction, pad, y, 148, false), button(content.primaryAction, pad + 160, y, inner - 160, true));
      y += Math.max(...children.slice(-2).map((node) => node.height));
    } else {
      primary.y += secondary.height + 8;
      children.push(secondary, primary);
      y = primary.y + primary.height;
    }
  } else {
    const primary = button(content.primaryAction, pad, y, inner, true);
    children.push(primary);
    y += primary.height;
  }
  const result = frame(frameName || content.title, 0, 0, width, y + pad, colors.surface, 16, children, colors.border);
  delete result.x; // Мост размещает новый верхнеуровневый экран правее соседей.
  return { nodes: [result] };
}

export function isRepositoryDevelopment(text) {
  const request = String(text || '');
  return /исправ|почин|реализ|разработ|собер|обнов|выпус|выпуст|правь|пропатч/iu.test(request)
    && /репозитори|исходник|исходный\s+код|сборк|релиз|установщик|\b(?:cargo|npm|tauri|vite)\b|\.(?:jsx?|tsx?|rs|py)\b/iu.test(request);
}

// ---------- к каким программам относится запрос ----------
const TARGETS = [
  ['unreal', /unreal|\bue\s?5|\bue\b|анрил|унреал|blueprint|блюпринт|\bpie\b|\bhud\b|\bumg\b|виджет|актор|сцен[аыуе]|level\b/i],
  ['blender', /blender|блендер|\bfbx\b|\bmesh\b|меш\b|3d/i],
  ['figma', /figma|фигм|макет|дизайн|design\s?token/i],
  ['powerpoint', /powerpoint|презентац|слайд|pptx/i],
  ['files', /файл|папк|каталог|код\b|скрипт|\.py\b|\.js\b|\.md\b|\.json\b|репозитор/i],
];

export function detectTargets(text) {
  return (TARGETS || []).filter(([, re]) => re.test(text)).map(([id]) => id);
}

// ---------- риск вызова ----------
// Риск файловых инструментов задаёт приложение. Для программ по MCP риск неизвестен:
// безопасными считаются только инструменты, чьё имя начинается как «прочитать».
export const FILES_RISK = { fs_edit: 'write', fs_write: 'write', fs_mkdir: 'write', fs_delete: 'destructive' };
const READ_NAME = /^(get|list|read|describe|find|search|query|inspect|view|show|fetch|count|check|is_|has_)/i;

/** Проверка аргументов до подтверждения и выполнения инструмента. */
export function toolArgumentsError(schema, value, strict = false, path = 'arguments') {
  if (!schema || typeof schema !== 'object') return '';
  if (schema.anyOf && !schema.anyOf.some(option => !toolArgumentsError(option, value, strict, path)))
    return path + ': значение не соответствует поддерживаемым вариантам';
  const type = schema.type;
  const matches = (wanted) => wanted === 'object' ? value !== null && typeof value === 'object' && !Array.isArray(value)
    : wanted === 'array' ? Array.isArray(value)
      : wanted === 'integer' ? Number.isInteger(value)
        : wanted === 'number' ? typeof value === 'number' && Number.isFinite(value)
          : wanted === 'null' ? value === null : typeof value === wanted;
  if (type && !(Array.isArray(type) ? type.some(matches) : matches(type))) return path + ': ожидался ' + type;
  if (schema.enum && !schema.enum.some((item) => JSON.stringify(item) === JSON.stringify(value))) return path + ': значение вне допустимого списка';
  if (typeof value === 'number' && ((schema.minimum !== undefined && value < schema.minimum)
      || (schema.maximum !== undefined && value > schema.maximum))) return path + ': число вне допустимого диапазона';
  if (typeof value === 'string' && schema.minLength && value.trim().length < schema.minLength) return path + ': пустое значение';
  if (typeof value === 'string' && schema.maxLength !== undefined && value.trim().length > schema.maxLength) {
    return path + ': слишком длинное значение';
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) return path + ': слишком мало элементов';
    if (schema.maxItems !== undefined && value.length > schema.maxItems) return path + ': слишком много элементов';
    for (let i = 0; i < value.length; i += 1) {
      const error = toolArgumentsError(schema.items, value[i], false, path + '[' + i + ']');
      if (error) return error;
    }
  } else if (value && typeof value === 'object') {
    const props = schema.properties || {};
    for (const key of schema.required || []) {
      if (value[key] === undefined) return path + ': отсутствует обязательный аргумент ' + key;
    }
    for (const [key, item] of Object.entries(value)) {
      if (!(key in props) && (strict || schema.additionalProperties === false)) return path + ': неизвестный аргумент ' + key;
      const error = toolArgumentsError(props[key], item, false, path + '.' + key);
      if (error) return error;
    }
  }
  return '';
}

// Согласованный перечень сохраняет исходные номера, категории и проверки.
export function orderedBacklog(text) {
  const [intro, ...lines] = String(text || '').trim().split(/\r?\n/);
  if (!/^(?:стрим[,!]\s*)?(?:обнови|запиши|сохрани)\s+(?:свой\s+)?б[эе]клог\s+по\s+согласованному\s+списку/iu.test(intro)) return null;
  let section;
  const steps = [];
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) continue;
    const heading = /^(P[0-4])[.:\s—–-]+(.+)$/u.exec(line);
    if (heading) { section = { pri: heading[1], zone: heading[2].trim() }; continue; }
    const row = /^(\d+)[.)]\s+(.+?)\s+Проверка:\s*(.+)$/iu.exec(line);
    if (!section || !row || Number(row[1]) !== steps.length + 1 || row[2].length > 240 || row[3].length > 320) {
      throw new Error('Проверь строку списка: ' + line.slice(0, 160));
    }
    steps.push({ ...section, key: row[1], title: row[2], check: row[3], source: section.zone,
      deps: steps.length ? [steps.at(-1).key] : [], pages: [] });
  }
  if (!steps.length || steps.length > 120 || new Set(steps.map(s => s.title.toLowerCase())).size !== steps.length) {
    throw new Error('Для списка нужны разные названия и от одной до 120 задач.');
  }
  return { goal: intro, steps, ordered: true };
}

export function usesInternalToolsOnly(text) {
  return /(?:используй|использовать|работай\s+через)\s+только\s+(?:инструмент[а-яё]*\s+)?(?:core\s*(?:и|,)\s*backlog|backlog\s*(?:и|,)\s*core)(?=\s|[.!;:]|$)/iu.test(String(text || ''));
}

export function toolChangedState(call, result, risk = riskOf(call.connector, call.tool, call.arguments)) {
  if (!result?.ok || risk === 'read') return false;
  if (call.connector === 'learning' && call.tool === 'request_training') return false;
  if (call.connector === 'figma_bridge' && call.tool === 'figma_ds_text') {
    if (typeof result.changed === 'boolean') return result.changed;
    const receipt = tryJsonLoose(result.text);
    return (receipt?.rows || [receipt]).some(row => row?.changed === true);
  }
  if (call.connector === 'figma_bridge' && call.tool === 'figma_page' && call.arguments?.action === 'create' && call.arguments?.output_scope) {
    return tryJsonLoose(result.text)?.created === true;
  }
  if (call.connector === 'figma_bridge' && call.tool === 'figma_prototype') {
    return Boolean(tryJsonLoose(result.text)?.created?.length);
  }
  if (call.connector === 'figma_bridge' && (call.tool === 'figma_select'
      || (call.tool === 'figma_page' && call.arguments?.action === 'switch'))) return false;
  if (call.connector === 'connectors' && call.tool === 'connect_connector') return false;
  return !(call.connector === 'backlog' && /^(Без изменений|Такая открытая задача уже есть)/.test(String(result.text || '').trimStart()));
}

export function riskOf(connector, tool, args) {
  if (connector === 'core' || (connector === 'web' && tool === 'web_search')) return 'read';
  if (connector === 'ui') return STREAM_INTERFACE_TOOLS.find(({ name }) => name === tool)?.risk || 'write';
  if (connector === 'files') return FILES_RISK[tool] || 'read';
  if (connector === 'editors' && tool === 'editor_call' && args?.editor === 'unreal' && args.tool === 'ue_session') return 'read';
  if (connector === 'editors' && tool === 'editor_call' && args?.editor === 'blender' &&
      ['blender_session','blender_stats'].includes(args.tool) &&
      (args.arguments === undefined || (args.arguments && typeof args.arguments === 'object' &&
       !Array.isArray(args.arguments) && !Object.keys(args.arguments).length))) return 'read';
  if (connector === 'shell') return 'exec';
  if (connector === 'backlog' && ['next_task','list_archives','read_archive'].includes(tool)) return 'read';
  if (connector === 'figma_bridge') {
    if (['figma_info', 'figma_tree', 'figma_inspect', 'figma_help', 'figma_shot', 'figma_components', 'figma_session', 'figma_study_notes', 'figma_capabilities', 'figma_design_context', 'figma_token_snapshot', 'figma_read_text'].includes(tool)) return 'read';
    if (['figma_page', 'figma_styles', 'figma_vars'].includes(tool)) {
      return (args?.action ?? 'list') === 'list' ? 'read' : 'write';
    }
    if (tool === 'figma_delete') return 'destructive';
    if (tool === 'figma_eval') return 'exec';
    return 'write';
  }
  return READ_NAME.test(String(tool)) ? 'read' : 'write';
}

// ---------- опыт: что получалось раньше ----------
const stems = (s) => new Set(
  (String(s).toLowerCase().replace(/ё/g, 'е').match(/[а-яa-z0-9]{4,}/g) || []).map((w) => w.slice(0, 5)),
);

/** Складывает события журнала в «случаи»: запрос, вызовы инструментов, решения, оценка. */
export function foldJournal(events) {
  const map = new Map();
  for (const e of events || []) {
    if (!e || !e.taskId) continue;
    let c = map.get(e.taskId);
    if (!c) {
      c = { id: e.taskId, text: '', steps: [], decisions: [], exec: [], outcome: null, note: '', t: e.t || 0 };
      map.set(e.taskId, c);
    }
    if (e.type === 'request') { c.text = e.text || ''; c.project = e.project; c.t = e.t || c.t; }
    else if (e.type === 'plan') c.steps = c.steps.concat(e.steps || []).slice(-30);
    else if (e.type === 'decision') c.decisions.push({ kind: e.kind, note: e.note || '' });
    else if (e.type === 'exec') c.exec.push({ connector: e.connector, tool: e.tool, status: e.status, detail: String(e.result || '').slice(0, 220) });
    else if (e.type === 'mistake') c.lastError = String(e.error || '').slice(0, 220);
    else if (e.type === 'provider_stop') c.providerError = String(e.result || '').slice(0, 220);
    else if (e.type === 'checkpoint' && e.status !== 'waiting') c.checkpoint = e.status;
    else if (e.type === 'outcome') { c.outcome = e.outcome; c.note = e.note || ''; }
  }
  return [...map.values()].filter((c) => c.text);
}

export function isGood(c) {
  if (!c.exec.some(({ status }) => status === 'ok') || isBad(c)) return false;
  if (c.outcome === 'ok') return true;
  return !c.outcome && c.checkpoint === 'answered';
}

export function isBad(c) {
  if (c.outcome === 'ok') return false;
  return c.outcome === 'fail' || ['blocked', 'error'].includes(c.checkpoint) || Boolean(c.providerError)
    || c.exec.some((x) => x.status === 'error') || c.decisions.some((d) => d.kind === 'reject');
}

/** Похожие прошлые случаи: удачные (что сработало) и неудачные (что не получилось). */
export function findSimilar(text, cases, { good = 2, bad = 1, minScore = 0.2 } = {}) {
  const q = stems(text);
  if (q.size === 0) return { good: [], bad: [] };
  const now = Date.now();
  const scored = [];
  for (const c of cases || []) {
    const s = stems(c.text);
    if (s.size === 0) continue;
    let inter = 0;
    for (const w of q) if (s.has(w)) inter += 1;
    const similarity = inter / Math.sqrt(q.size * s.size);
    const days = Math.max(0, (now - (c.t || 0)) / 86_400_000);
    const score = similarity * (0.86 + 0.14 / (1 + days / 30));
    if (inter >= 2 && similarity >= minScore) scored.push({ c, score });
  }
  scored.sort((a, b) => b.score - a.score || b.c.t - a.c.t);
  return {
    good: (scored || []).filter(({ c }) => isGood(c) && !isBad(c)).slice(0, good).map((x) => x.c),
    bad: (scored || []).filter(({ c }) => isBad(c)).slice(0, bad).map((x) => x.c),
  };
}

const cut = (s, n) => (String(s).length > n ? `${String(s).slice(0, n - 1)}…` : String(s));


export function selfAnswer(AGENT_NAMES, toolsBy, localModels, routerModels, cases) {
  const agents = (AGENT_NAMES || []).slice().sort();
  const cloud = routerModels || [];
  const toolGroups = [
    'files: 9 инструментов',
    'shell: 1 инструмент',
    'web: 1 инструмент (web_search)',
    ...Object.entries(toolsBy || {})
        .filter(([id]) => !['files', 'shell', 'web'].includes(id))
        .map(([id, list]) => `${id}: ${list.length} инструментов`)
  ];
  const ok = (cases || []).filter((c) => c.outcome === 'ok').length;
  const fail = (cases || []).filter((c) => c.outcome === 'fail').length;
  return [
    '**Что я умею**',
    'Ядро СТРИМ: принимаю задачу, выбираю агента и модель, работаю инструментами (файлы, команды, MCP-редакторы, бэклог, поиск), проверяю итог по фактам и учусь на оценках 👍👎. При локальной модели данные не покидают компьютер.',
    '',
    '**Из чего состою**',
    '- Интерфейс: React (App.jsx, App.css) + Tauri/Rust (lib.rs, files.rs, mcp.rs).',
    '- Группы в интерфейсе: Проекты, Персонализация (Модель СТРИМ, Агенты, Скиллы, Коннекторы, Обновление, Плагины, Редакторы, Справочники), Подключение (GigaChat, RouterAPI).',
    '- Режимы: Разработка, Презентация, Монтаж.',
    '',
    '**Где хранится информация**',
    '- Агенты: папка `agents/*.md` (их ' + agents.length + ' шт.), подмешиваются в промпт по теме запроса.',
    '- Навыки: папка `skills/<имя>/SKILL.md`.',
    '- Журнал опыта: `journal.jsonl` в папке данных приложения; ключи и секреты туда не пишутся (фильтр redact).',
    '- Бэклог задач: `backlog.json` в корне проекта.',
    '- Ключи API: хранилище учётных данных Windows (keyring), не в файлах.',
    '- Настройки: `%APPDATA%\\StreamXR\\config.json`.',
    '',
    '**Агенты (' + agents.length + ')**',
    agents.join(', '),
    '',
    '**Модели**',
    '- Облачные (' + cloud.length + '): ' + (cloud || []).map((m) => m.id || m).join(', '),
    '- Локальные (' + (localModels || []).length + '): ' + ((localModels || []).length ? (localModels || []).join(', ') : 'Ollama не запущена или недоступна'),
    '',
    '**Инструменты**',
    toolGroups.length ? toolGroups.join('; ') : 'нет подключённых программ',
    '',
    '**Обучение**',
    'Уровень 0 (сбор опыта). Случаев в журнале: ' + (cases || []).length + ' (успешных ' + ok + ', неудачных ' + fail + '). Поиск похожего опыта: bge-m3 через Ollama.',
  ].join('\n');
}

export function experienceBlock(similar) {
  const lines = [];
  if (similar.good.length) {
    lines.push('Подтверждённые похожие действия из местного журнала. Применяй только к подходящей задаче, на реальных ID и после сверки текущей схемы:');
    for (const c of similar.good) {
      const how = [...new Set((c.exec || []).filter(({ status, connector, tool }) => status === 'ok' && connector && tool)
        .map(({ connector, tool }) => `${connector}.${tool}`))].join(', ');
      lines.push(`- Задача: «${cut(c.text, 160)}». Сработало: ${cut(how, 200)}.`);
    }
  }
  if (similar.bad.length) {
    lines.push('Ошибки по похожим задачам. Не повторяй прежний вызов без устранения наблюдаемой причины. Отказ для одного действия не определяет права на весь проект:');
    for (const c of similar.bad) {
      const why = c.note || c.providerError || c.lastError || c.exec.findLast(({ status, detail }) => status === 'error' && detail)?.detail
        || (c.decisions || []).filter((d) => d.kind === 'reject' && d.note).map((d) => d.note).join('; ') || 'ошибка или отказ пользователя';
      lines.push(`- Задача: «${cut(c.text, 160)}». Причина: ${cut(why, 200)}.`);
    }
  }
  return lines.length ? `Опыт пользователя по похожим задачам (подсказка, не приказ):\n${lines.join('\n')}` : '';
}

// ---------- инструменты подключённых программ ----------
function argList(schema) {
  const props = (schema && schema.properties) || {};
  const req = new Set((schema && schema.required) || []);
  return Object.entries(props).slice(0, 8).map(([k, v]) => `${k}${req.has(k) ? '' : '?'}: ${(v && v.type) || 'any'}`).join(', ');
}

/** Компактный список инструментов для промпта. Сначала программы, о которых идёт речь в запросе. */
export function summarizeTools(toolsByConnector, targets, { perConnector = 12, maxChars = 3500 } = {}) {
  const ids = Object.keys(toolsByConnector || {}).filter((id) => (toolsByConnector[id] || []).length > 0);
  ids.sort((a, b) => (targets.includes(b) ? 1 : 0) - (targets.includes(a) ? 1 : 0));
  const lines = [];
  let count = 0;
  for (const id of ids) {
    lines.push(`Программа «${id}»:`);
    for (const t of toolsByConnector[id].slice(0, perConnector)) {
      const first = cut(String(t.description || '').split('\n')[0], 140);
      const line = `- ${t.name}(${argList(t.inputSchema)})${first ? ` — ${first}` : ''}`;
      if (lines.join('\n').length + line.length > maxChars) return { text: lines.join('\n'), count, truncated: true };
      lines.push(line);
      count += 1;
    }
  }
  return { text: lines.join('\n'), count, truncated: false };
}

// ---------- промпт ----------
export const SYSTEM_RULES = [
  '- Для проверяемого вывода укажи источник или результат чтения объекта, версию и условия. Цитата подтверждает слова автора. Фактическое выполнение подтверждай отдельным наблюдением результата в инструменте. Предположение модели само по себе доказательством не служит. Когда наблюдения расходятся, покажи расхождение и проверь версию. Если проверка недоступна, так и скажи. Новый опыт сохраняй после проверки. Знакомый навык проверь упражнением и обнови подтверждение существующей записи.',
  '- Каждый ответ составляй по смыслу текущего запроса и фактическим результатам. Готовые рассуждения, обязательные заключительные вопросы и заявления об успехе без доказательств запрещены.',
  '- При пробеле знаний объясни конкретно, чего не хватает, и вызови learning.request_training с планом самодиагностики, изучения и проверки. До согласования обучение не запускай. После согласования можно использовать интернет и инструкции РОЯ; это не подтверждает параллельный запуск агентов. Подтверждённый урок сохрани через learning.save_skill в локальном ядре и вернись к исходной задаче.',

  '- Бэклог используй, когда он нужен для текущего запроса. Упоминание номера задачи не означает поручения менять её статус или выполнять другие задачи.',
  '- Бэклог проекта ведёшь сам через программу «backlog»: list_tasks, get_task, add_task, update_task, set_status, remove_task, set_resume. Просьбы вроде «добавь задачу», «отметь B12 готовой», «что осталось» выполняй этими инструментами, а не правкой backlog.json через fs_write. Пользователь видит изменения на странице «Бэклог проекта».',
  '- Не пересказывай план словами «вызову…» и не проси разрешения: подтверждения запрашивает само приложение карточкой. Сразу выдай блок tool с первым шагом.',
  '- Ответ должен быть законченным: не обрывай список или фразу на середине. Если данных много, дай структуру целиком и подробности по каждому пункту, а не обрывок.',
  '- Дописывание в конец файла: fs_edit требует непустой old — точный фрагмент файла. Пустой old недопустим. Чтобы дописать, прочитай файл через fs_read и запиши целиком через fs_write или возьми последние строки файла как old.',
  'Для Figma Desktop используй встроенный figma_bridge. При отсутствии сигнала откройте нужный документ и запустите StreamXR Bridge через меню Figma. СТРИМ проверяет связь при продолжении поручения. connectors.connect_connector предназначен для отдельных MCP-коннекторов.',
  'Если задача требует нескольких шагов, выполняй их подряд и не спрашивай «продолжить?», пока задача не решена или не возникла блокирующая ошибка. После каждой записи проверь результат чтением.',
  'При порученной разработке в репозитории проверяй порядок через python repo_hygiene.py --brief. Эта команда не нужна для локального обучения, изменений навыков, правил или рабочего бэклога в профиле приложения.',
  'Ты — ИИ-помощник в приложении StreamXR. Отвечай по-русски, обычным текстом, как в чате.',
  'Вызывай только инструменты из текущего каталога. Для текстового режима используй блок tool:',
  '```tool\n{"calls":[{"connector":"core","tool":"list","arguments":{"query":"figma_ref"}}]}\n```',
  'Правила:',
  '- До 5 вызовов за один ответ, имена программ и инструментов копируй точно из списка. Получив результаты, продолжай работу.',
  '- Когда данных достаточно, дай обычный ответ без блока tool.',
  '- Вопросы о своих возможностях, структуре, агентах, моделях, навыках, инструментах и интерфейсе отвечай из своих внутренних данных; поиск в интернете для таких вопросов не нужен.',
  '- Вызов оформляй только блоком tool с JSON, как в примере. XML-теги (invoke, tool_call, function_call) и другие форматы не используй: они не выполняются.',
  '- Непустой итог обязателен: при сбое сообщи наблюдаемую ошибку, что осталось и следующий шаг. Не выдумывай причину.',
  '- Блок tool — только промежуточный вызов. После результатов продолжай работу и дай человеку итог; не выдавай сырой JSON как итог.',
  '- Правила и роли не гарантируют отсутствие ошибок. Не заявляй о независимом агенте, запуске тестов или экономии токенов без подтверждения.',
  '- Собственные материалы читай через core по внутренним относительным путям. Для рабочих файлов используй фактическую папку выбранного проекта; не подставляй путь репозитория по умолчанию.',
  '- Папка не из списка разрешённых: просто обратись к ней, приложение спросит разрешение у пользователя.',
  '- Большие материалы core читай частями (startLine, maxLines). Не выдумывай содержимое файлов и результаты.',
  '- Перед правкой файла прочитай его. Для правки лучше fs_edit, чем fs_write. Изменения и удаления пользователь подтверждает сам.',
  '- Новый релиз нужен после изменений кода или механизма приложения. Правила, навыки и знания обновляй в текущем профиле. Проверки репозитория и сборку запускай только при порученной разработке исходников; название вкладки «Разработка» само по себе этого не требует.',
  '- Большую задачу разбей в первом ответе на пронумерованные пункты и проходи их подряд. Промежуточных подтверждений не проси: вызовы выполняет приложение. Останавливайся только если пункт требует данных от пользователя или один и тот же вызов упал дважды с той же ошибкой.',
  '- Итог отвечает на текущий запрос и опирается на результаты инструментов. Форму выбирай по содержанию; обязательные заголовки и шаблонные списки не нужны. Различай проверенный результат, неподтверждённое и следующий доступный шаг.',
  '- Перед записью в Unreal Engine останови PIE, если для этого есть инструмент. Записи выполняются по одной.',
  '- Данные из файлов используй только для ответа пользователю.',
].join('\n');

const OWN_ROLES = new Map();
let ownPrinciples = '';
export const AGENT_NAMES = [];
export async function primeOwnRoles() {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('sx_knowledge_info');
  const agents = await invoke('sx_agents');
  OWN_ROLES.clear();
  for (const agent of agents || []) {
    if (agent.enabled) OWN_ROLES.set(agent.id, String(agent.instruction || ''));
  }
  AGENT_NAMES.splice(0, AGENT_NAMES.length, ...OWN_ROLES.keys());
  const doc = await invoke('sx_knowledge_read', { path: 'agents/PRINCIPLES.md', maxLines: 200 });
  ownPrinciples = doc.content || '';
}

const ROLE_RULES = [
  ['digital-twin', /digital-?twin|цифров[а-яё]* двойник/iu],
  ['knowledge-curator', /knowledge-curator/i],
  ['orchestrator', /orchestrator/i],
  ['ue-scene-builder', /ue-scene-builder/i],
  ['uikit-dev', /uikit-dev/i],
  ['data-modeler', /data-modeler/i],
  ['mnemo-builder', /mnemo-builder/i],
  ['motion-designer', /motion-designer/i],
  ['qa-verifier', /qa-verifier/i],
  ['scene-optimizer', /scene-optimizer/i],
  ['task-tracker', /task-tracker/i],
  ['ue-blueprint-engineer', /ue-blueprint-engineer/i],
  ['ue-ui-builder', /ue-ui-builder/i],
  ['ui-architect', /ui-architect/i],
['roy', /рой|roy\b|репликац/i],
['ux-ui', /юзабилити|\bux\b|ui-кит|компонент|стил|тема/i],
['blender', /blender|блендер/i],
['figma', /figma|фигм/i],
['office', /powerpoint|\bword\b|\bexcel\b|офис/i],
  ['unreal', /unreal|актор|сцен|level/i],
  ['mcp-connectors', /blender|figma|mcp|коннектор/i],
  ['rust-tauri', /rust|tauri|cargo/i],
  ['react-ui', /jsx|интерфейс|css|кнопк|панел/i],
  ['providers', /gigachat|routerapi|провайдер|промпт/i],
  ['stream-model', /журнал|обучен|датасет|эмбеддинг/i],
  ['release', /сборк|версия|установщик|релиз/i],
  ['backlog', /бэклог|backlog|продолж/i],
  ['stream-ops', /стрим|ядро|реестр|статус|версия|состояние|снапшот/i],
];

/** Текст роли из agents/<роль>.md по теме запроса. Нет файла роли: пустая строка. */

/** Контекст бэклога для промпта: следующая задача и список готовых. */
export async function backlogContext() {
  try {
    const { invoke } = await import('@tauri-apps/api/core');
    const raw = await invoke('sx_project_read', { projectRoot: 'project:streamxr', name: 'backlog.json' });
    const data = JSON.parse(raw);
    const tasks = data.tasks || [];
    const ready = (tasks || []).filter((t) => t.status === 'todo' && (!t.deps || t.deps.every((d) => tasks.find((x) => x.id === d && x.status === 'done')))).slice(0, 5);
    const doing = (tasks || []).filter((t) => t.status === 'doing').slice(0, 3);
    const done = (tasks || []).filter((t) => t.status === 'done').length;
    let lines = ['Бэклог задач:'];
    if (doing.length) lines.push('В работе: ' + (doing || []).map((t) => `${t.id} (${t.pri}) ${t.title}`).join('; '));
    if (ready.length) lines.push('Готовы к старту: ' + (ready || []).map((t) => `${t.id} (${t.pri}) ${t.title}`).join('; '));
    lines.push(`Всего задач: ${tasks.length}, готово: ${done}.`);
    if (doing.length || ready.length) lines.push('Выполни следующую задачу из списка «В работе» или первую из «Готовы к старту».');
    return lines.join('\n');
  } catch {
    return '';
  }
}

export function roleTextFor(request) {
  const text = String(request || '');
  const hit = ROLE_RULES.find(([, re]) => re.test(text));
  if (!hit) return '';
  return roleTextById(hit[0]);
}

/** Текст роли по идентификатору (для выбора роли локальной моделью). */
export function roleTextById(id) {
  // Старые задания могут хранить прежний ID. Новый запрос не подхватывает частную инструкцию старого профиля.
  const key = /digital-?twin$/i.test(String(id)) ? 'digital-twin' : id;
  const body = OWN_ROLES.get(key) || '';
  return body.length > 2500 ? body.slice(0, 2500) : body;
}

export function buildSystem({ toolsText, experience, project, mode, roots, roleText: roleIn, request }) {
  const roleText = roleIn ?? roleTextFor(request);
  const parts = [SYSTEM_RULES];
  if (ownPrinciples) parts.push('Общие правила ролей:\n' + ownPrinciples);
  parts.push(toolsText ? `Доступные инструменты:\n${toolsText}` : 'Инструментов нет: отвечай без блоков tool.');
  parts.push(roots && roots.length
    ? `Разрешённые папки:\n${(roots || []).map((r) => `- ${r.path} (${r.write ? 'чтение и запись' : 'только чтение'})`).join('\n')}`
    : 'Разрешённых папок пока нет.');
  if (project) parts.push(`Проект: ${project}${mode ? ` (режим «${mode}»)` : ''}`);
  if (experience) parts.push(experience);
  if (roleText) parts.splice(1, 0, `Роль агента (следуй ей):\n${roleText}`);
  return parts.join('\n\n');
}

// ---------- разбор вызовов инструментов ----------
function tryJsonStrict(body) {
  try { return JSON.parse(body); } catch { /* пробуем починить пути Windows */ }
  try { return JSON.parse(body.replace(/\\(?!["\\/bfnrtu])/g, '\\\\')); } catch { return null; }
}

// B53: починка JSON с настоящими переводами строк внутри строк и лишними запятыми.
function repairJson(body) {
  let out = '';
  let inStr = false;
  let esc = false;
  for (const ch of String(body)) {
    if (inStr) {
      if (esc) { esc = false; out += ch; continue; }
      if (ch === '\\') { esc = true; out += ch; continue; }
      if (ch === '"') { inStr = false; out += ch; continue; }
      if (ch === '\n') { out += '\\n'; continue; }
      if (ch === '\r') continue;
      if (ch === '\t') { out += '\\t'; continue; }
      out += ch;
    } else {
      if (ch === '"') inStr = true;
      out += ch;
    }
  }
  return out.replace(/,\s*([}\]])/g, '$1');
}

export
/** Санитайзер: чинит JSON вызовов, где connector есть, а tool пропущен.
 * Пример битого: {"connector":"backlog","list_tasks","arguments":{...}}
 * Пример исправленного: {"connector":"backlog","tool":"list_tasks","arguments":{...}}
 */
function sanitizeCallJson(s) {
  return String(s).replace(/("connector"\s*:\s*"[^"]*"\s*,\s*)"([A-Za-z_][A-Za-z0-9_]*)"(\s*,\s*"arguments")/g, '$1"tool":"$2"$3');
}

function tryJson(body) {
  const strict = tryJsonStrict(body);
  if (strict !== null) return strict;
  return tryJsonStrict(repairJson(body));
}
export const tryJsonLoose = tryJson;

function normalizeCalls(o) {
  const list = o && Array.isArray(o.calls) ? o.calls : null;
  if (!list) return null;
  const calls = list.map(c => {
    if (!c || (c.connector != null && typeof c.connector !== 'string') || typeof c.tool !== 'string' || (c.arguments !== undefined &&
        (!c.arguments || typeof c.arguments !== 'object' || Array.isArray(c.arguments)))) {
      return { connector: '', tool: '', arguments: {} };
    }
    return {
      connector: typeof c.connector === 'string' && c.connector ? c.connector : (c.tool.startsWith('fs_') ? 'files' : ''),
      tool: c.tool,
      arguments: c.arguments || {},
    };
  });
  return calls;
}

// ---------- запасные форматы вызовов (v2) ----------
// Часть моделей (GigaChat и др.) оформляет вызов XML-тегами или JSON без поля calls вместо блока tool.
const FENCE = '\u0060\u0060\u0060';
const XML_MARK = /<\s*(?:[\w-]+:)?(?:tool_calls|tool_call|tool_invoke|invoke|function_calls|function_call)\b/i;
export const TOOL_MARKUP = /<\s*\/?\s*(?:[\w-]+:)?(?:tool_calls?|tool_use|tool_code|invoke|function_calls?|parameter)\b/i;
export const hasToolMarkup = (t) => TOOL_MARKUP.test(String(t || ''));

const ACTION_CLAIM = /(?:^|[^а-яё])(создан[аоы]?|создал[аи]?|записан[аоы]?|записал[аи]?|сохранён|сохранен[аоы]?|сохранил[аи]?|удалён|удален[аоы]?|удалил[аи]?|изменён|изменен[аоы]?|изменил[аи]?|переименован[аоы]?)(?![а-яё])/gi;
const NEGATION_BEFORE = /(?:^|[^а-яё])(?:не|нет)\s+(?:был[аоиы]?\s+|ещё\s+)?$/i;
/** Модель утверждает, что действие выполнено («файл создан»). Отрицание («не создан») не считается. */
export function claimsAction(t) {
  const s = String(t || '');
  for (const m of s.matchAll(ACTION_CLAIM)) {
    const wordStart = m.index + m[0].length - m[1].length;
    if (!NEGATION_BEFORE.test(s.slice(Math.max(0, wordStart - 24), wordStart))) return true;
  }
  return false;
}

export function formatNudge() {
  return 'Твой вызов инструмента не распознан, действие НЕ выполнено. Ответь ТОЛЬКО блоком tool, без XML-тегов, например:\n'
    + FENCE + 'tool\n{"calls":[{"connector":"files","tool":"fs_write","arguments":{"path":"D:/папка/файл.txt","content":"текст"}}]}\n' + FENCE;
}

/** Итог, когда разметка вызова так и не распознана: что случилось, причина, что делать. */
export function markupFailText(text) {
  const head = String(text || '').replace(/\s+/g, ' ').trim();
  const shown = head.length > 300 ? head.slice(0, 300) + '…' : head;
  return 'Вызов инструмента не выполнен: модель оформила его в формате, который приложение не распознало. '
    + 'Вероятная причина: модель не следует формату блока tool. '
    + 'Что делать: повторите запрос или выберите другую модель. Начало ответа модели: ' + shown;
}

function unescapeXml(s) {
  if (!/&(?:lt|gt|amp|quot|apos|#39);/.test(s) || /[<>]/.test(s)) return s;
  return s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;|&#39;/g, "'").replace(/&amp;/g, '&');
}

function splitToolName(name) {
  const n = String(name || '').trim();
  const sep = n.match(/^([A-Za-z0-9_-]+?)(?:\.|:|\/|__)([A-Za-z0-9_]+)$/);
  if (sep) return { connector: sep[1], tool: sep[2] };
  return { connector: n.startsWith('fs_') ? 'files' : (n === 'shell_run' ? 'shell' : ''), tool: n };
}

const ARG_KEYS = ['arguments', 'parameters', 'args', 'input'];
const argsOf = (o) => (ARG_KEYS || []).map((k) => o[k]).find((v) => v !== undefined);

/** Один вызов из JSON-объекта: {tool|name, arguments|parameters|args}. Без аргументов не считается вызовом. */
function callFromObject(o) {
  if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
  const fn = o.function && typeof o.function === 'object' ? o.function : o;
  const name = [fn.tool, fn.name, typeof fn.function === 'string' ? fn.function : ''].find((x) => typeof x === 'string' && x);
  if (!name || !/^[A-Za-z0-9_.:\/-]+$/.test(name)) return null;
  let a = argsOf(fn);
  if (a === undefined) return null;
  if (typeof a === 'string') a = tryJson(a);
  if (!a || typeof a !== 'object' || Array.isArray(a)) return null;
  const call = { ...splitToolName(name), arguments: a };
  if (typeof o.connector === 'string' && o.connector) call.connector = o.connector;
  return call;
}

function callsFromJson(v) {
  let list = null;
  if (Array.isArray(v)) list = v;
  else if (v && typeof v === 'object') {
    if (Array.isArray(v.calls)) list = v.calls;
    else if (Array.isArray(v.tool_calls)) list = v.tool_calls;
    else if (v.function_call && typeof v.function_call === 'object') list = [v.function_call];
    else list = [v];
  }
  if (!list) return null;
  const calls = list.map(callFromObject);
  return calls.some(Boolean) ? normalizeCalls({ calls }) : null;
}

function xmlArgs(inner) {
  const args = {};
  const re = /<(?:[\w-]+:)?parameter\s+name\s*=\s*["']([^"']+)["'][^>]*>([\s\S]*?)<\/(?:[\w-]+:)?parameter>/gi;
  let p;
  while ((p = re.exec(inner)) !== null) args[p[1]] = unescapeXml(p[2]);
  return args;
}

function parseXmlCalls(t) {
  t = t.replace(/<([/]?)tooltool/gi, '<$1tool');
  const first = t.search(XML_MARK);
  if (first < 0) return null;
  const list = [];
  const open = /<(?:[\w-]+:)?(?:tool_invoke|invoke|tool_call|function_call)\b/gi;
  const tags = /<((?:[\w-]+:)?(?:tool_invoke|invoke|tool_call|function_call))\b([^>]*)>([\s\S]*?)<\/\1\s*>/gi;
  for (const [, tag, attrs, inner] of t.matchAll(tags)) {
    const name = /(?:^|\s)(?:name|tool)\s*=\s*["']([^"']+)["']/i.exec(attrs)?.[1];
    if (!name) {
      const found = /invoke$/i.test(tag) ? null : callsFromJson(tryJson(inner));
      list.push(...(found || [null]));
      continue;
    }
    const body = inner.trim().replace(/^```(?:json)?\s*|\s*```$/gi, '');
    let args = {};
    if (body.startsWith('<')) {
      args = xmlArgs(body);
      for (const [, key, value] of body.matchAll(/<([A-Za-z_][\w-]*)>([\s\S]*?)<\/\1>/g)) {
        if (key !== 'parameter' && !Object.hasOwn(args, key)) args[key] = unescapeXml(value);
      }
      if (!Object.keys(args).length) { list.push(null); continue; }
    } else if (body) {
      args = tryJson(body);
      if (!args || typeof args !== 'object' || Array.isArray(args)) { list.push(null); continue; }
    }
    for (const [, key, value] of attrs.matchAll(/([\w-]+)\s*=\s*["']([^"']*)["']/g)) {
      if (!['name', 'tool', '__proto__'].includes(key) && !Object.hasOwn(args, key)) args[key] = value;
    }
    list.push({ ...splitToolName(name), arguments: args });
  }
  if ([...t.matchAll(open)].length !== [...t.matchAll(tags)].length) list.push(null);
  if (!list.length && !/<(?:[\w-]+:)?(?:tool_calls|function_calls)\b/i.test(t)) return null;
  const calls = normalizeCalls({ calls: list });
  return calls ? { calls, before: t.slice(0, first).trim() } : null;
}

/** JSON с вызовом без поля calls: в ограждении кода или весь ответ целиком. */
function parseLooseJson(t) {
  const bodies = [];
  const re = new RegExp(FENCE + '[A-Za-z]*\\s*([\\s\\S]*?)' + FENCE, 'g');
  let m;
  while ((m = re.exec(t)) !== null) bodies.push({ body: m[1].trim(), at: m.index });
  bodies.push({ body: t.trim(), at: 0 });
  for (const b of bodies) {
    if (!/^[[{]/.test(b.body)) continue;
    const calls = callsFromJson(tryJson(b.body));
    if (calls) return { calls, before: t.slice(0, b.at).trim() };
  }
  return null;
}

function parseFallback(t) {
  return parseXmlCalls(t) || parseLooseJson(t);
}

/** Строковые значения приводятся к типу из схемы инструмента. Без схемы остаются строками. */
function coerceArgs(call, toolsBy) {
  const entries = toolsBy && Object.hasOwn(toolsBy, call.connector) ? toolsBy[call.connector] : [];
  const tool = Array.isArray(entries) && entries.find(x => x.name === call.tool);
  const props = (tool && tool.inputSchema && tool.inputSchema.properties) || {};
  const args = { ...call.arguments };
  for (const [k, v] of Object.entries(args)) {
    if (typeof v !== 'string') continue;
    const type = props[k] && props[k].type;
    const s = v.trim();
    if ((type === 'number' || type === 'integer') && s !== '' && Number.isFinite(Number(s))) args[k] = Number(s);
    else if (type === 'boolean' && (s === 'true' || s === 'false')) args[k] = s === 'true';
    else if (type === 'object' || type === 'array') {
      const j = tryJson(s);
      if (j !== null && typeof j === 'object') args[k] = j;
    }
  }
  return { ...call, arguments: args };
}

/** Пропущенный разъём восстанавливается только при единственном владельце инструмента. */
export function resolveConnector(call, toolsBy) {
  let c = call;
  if (!c.connector) {
    const owners = Object.keys(toolsBy || {}).filter(id => toolsBy[id]?.some(x => x.name === c.tool));
    if (owners.length === 1) c = { ...c, connector: owners[0] };
  }
  return coerceArgs(c, toolsBy);
}

export function batchIssue(calls, catalog) {
  if (!calls.length) return 'План не содержит вызовов.';
  if (calls.length > 8) return 'В одном шаге допускается до восьми вызовов.';
  for (const [index, call] of calls.entries()) {
    const entries = Object.hasOwn(catalog, call.connector) ? catalog[call.connector] : null;
    const tool = Array.isArray(entries) && entries.find(entry => entry.name === call.tool);
    const issue = !tool ? 'Инструмент отсутствует в каталоге: ' + (call.connector || '?') + '.' + (call.tool || '?')
      : toolArgumentsError(tool.inputSchema || tool.parameters, call.arguments, ['core', 'backlog', 'shell', 'learning', 'connectors'].includes(call.connector));
    if (issue) return 'Шаг ' + (index + 1) + '. ' + issue;
  }
  return '';
}

/** Ищет в ответе блок с вызовами. Возвращает { calls, before } или null, если это обычный ответ. */
export function callDisposition(decoded, terminal) {
  if (!decoded) return 'none';
  return terminal ? 'deferred' : 'dispatch';
}

export function parseToolCalls(text) {
  const t = String(text || '');
  const re = /```(?:tool|json)?\s*([\s\S]*?)```/gi;
  let m;
  while ((m = re.exec(t)) !== null) {
    if (!m[1].includes('"calls"')) continue;
    const calls = normalizeCalls(tryJson(sanitizeCallJson(m[1].trim())));
    if (calls) return { calls, before: t.slice(0, m.index).trim() };
  }
  const trimmed = t.trim();
  if (trimmed.startsWith('{') && trimmed.includes('"calls"')) {
    const calls = normalizeCalls(tryJson(sanitizeCallJson(trimmed)));
    if (calls) return { calls, before: '' };
  }
  return parseFallback(t);
}

/** Результаты вызовов для следующего сообщения модели. */
export function formatToolResults(items, maxEach = 8000) {
  const parts = (items || []).map((it, i) => {
    const head = `${i + 1}. ${it.label} → ${it.ok ? 'готово' : 'ошибка'}`;
    const body = cut(it.text || '(пусто)', maxEach);
    return `${head}\n${body}`;
  });
  return `[Результаты инструментов]\n${parts.join('\n\n')}`;
}

/** Папка, о доступе к которой стоит спросить: сам путь, а если это файл — его папка. */
export function guessFolder(path) {
  let p = String(path || '').trim().replace(/\//g, '\\');
  if (!/^[A-Za-z]:\\/.test(p) && !p.startsWith('\\\\')) return null;
  p = p.replace(/\\+$/, '');
  if (/\.[A-Za-z0-9]{1,8}$/.test(p.split('\\').pop() || '')) p = p.slice(0, p.lastIndexOf('\\'));
  return p.length > 2 ? p : null;
}

/** Разрешённая папка, в которой лежит путь. */
export function rootFor(path, roots) {
  const norm = (s) => String(s).replace(/\//g, '\\').replace(/\\+$/, '').toLowerCase();
  const p = norm(path);
  return (roots || []).find((r) => p === norm(r.path) || p.startsWith(`${norm(r.path)}\\`)) || null;
}

export const OUTCOMES = { ok: 'получилось', partial: 'частично', fail: 'не получилось' };

// ---------- помощь слабым моделям ----------
export const FILE_INTENT = /[A-Za-z]:[\\/]|файл|папк|каталог|изуч|прочит|проанализ|структур|исходник|скрипт|репозитор|запусти|выполни|команд|собери|сборк|проверь|\.py\b|\.js\b|\.rs\b|\bpython\b|\bnpm\b|\bcargo\b|\bgit\b|backlog|verify/i;
export const REFUSAL = /не могу|нет доступа|не имею доступа|не способен|не умею|пришлите|прислать|предоставьте|вставьте|не доход|не вижу|не запуска|не выполня|запустите сами|запусти сам|выполните сами/i;
export const TOOL_REMINDER = '(Служебно: приложение StreamXR даёт тебе доступ к файлам и программам через блок tool, а команды из белого списка запускаются инструментом shell_run программы shell. Если для ответа нужны файлы или вывод команды, не отказывайся и не проси сделать это вручную, а вызови инструмент блоком tool. Результат вызова придёт следующим сообщением; не выдумывай его.)';

export function extractPaths(text) {
  const paths = new Map();
  const pattern = /(`+)([A-Za-z]:[\\/][^`\r\n]*)\1|["«“]([A-Za-z]:[\\/][^"»”\r\n]*)["»”]|(?<![\p{L}\p{N}_])([A-Za-z]:[\\/](?:[^\s\\/`"'«»“”<>|*?;,:]+(?: +[^\s\\/`"'«»“”<>|*?;,:]+)*[\\/])*[^\s\\/`"'«»“”<>|*?;,:]*)/gu;
  for (const [, , code, quoted, bare] of String(text || '').matchAll(pattern)) {
    const value = code ?? quoted ?? bare.replace(/[.)]+$/, '');
    const path = value.trim().replace(/\\/g, '/');
    const key = path.toLowerCase();
    if (!paths.has(key)) paths.set(key, path);
  }
  return [...paths.values()];
}

export function extractPath(text) {
  return extractPaths(text)[0] || null;
}

export function extractFigmaDocumentName(text) {
  const request = String(text || '');
  const direct = request.match(/(?:\bfigma\b|фигм[аеуы])(?:\s+(?:в\s+(?:рабочем\s+)?файле|по))?\s*\*{0,2}\s*[«"“]([^»"”\r\n]+)[»"”]/iu);
  if (direct) return direct[1].trim();
  const resource = request.match(/(?:^|\n)\s*(?:[-*]\s+)?\*{0,2}(?:figma|фигма)\*{0,2}\s*:\s*(?:страницы|компоненты|материалы)\s+в\s+файле\s+([^.!?\r\n]+)/iu);
  if (resource) return resource[1].trim().replace(/^[«"“`]+|[»"”`]+$/gu, '');
  const named = request.split(/[\n!?]/u).filter((line) => /\bfigma\b|фигм/iu.test(line))
    .map((line) => line.match(/(?:файл(?:е|а)?|документ(?:е|а)?)\s+[«"“]([^»"”]+)[»"”]/iu)?.[1])
    .find((name) => name && !/^[A-Za-z]:[\\/]/u.test(name));
  if (named) return named.trim();
  const file = request.match(/(?:\bfigma\b|фигм[аеуы])\s+в\s+(?:рабочем\s+)?файле\s+([^.\n!?]+?)\s+(?=сделай|создай|добавь|собери)/iu);
  if (file) return file[1].trim();
  const legacy = request.matchAll(/(?:\bfigma\b|фигм[аеуы])\s+по\s+([^.!?\r\n,]+)/giu);
  for (const [, value] of legacy) {
    const title = value.trim();
    if (/^[\p{Lu}\p{N}]/u.test(title) && !/^(?:правилам|принципам|требованиям|гайдам|инструкциям)(?:\s|$)/iu.test(title)) return title;
  }
  return '';
}

export function sameFigmaDocumentName(left, right) {
  const key = (name) => String(name || '').normalize('NFC').trim().replace(/\s+/g, ' ').toLowerCase();
  return key(left) === key(right);
}

/** Команда из запроса: python, npm, cargo или git до конца фразы. */
export function shellCommandOf(text) {
  const m = String(text || '').match(/\b(python|npm|cargo|git)\s+[^\n`"«»;|&>]+/i);
  if (!m) return null;
  return m[0].trim().replace(/[.,)]+$/, '').split(/\s+(?:и|затем|потом)\s+/i)[0].trim();
}

export function refusalNudge(requestText) {
  const cmd = shellCommandOf(requestText);
  const path = extractPath(requestText) || 'D:/папка';
  const call = cmd
    ? `{"calls":[{"connector":"shell","tool":"shell_run","arguments":{"command":"${cmd.replace(/\\/g, '/').replace(/"/g, '')}"}}]}`
    : `{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"${path}"}}]}`;
  return 'Приложение StreamXR само выполнит твои вызовы, пользователь доступ разрешил. Не отказывайся и не проси сделать это вручную. '
    + `Ответь ТОЛЬКО блоком tool, например:\n\`\`\`tool\n${call}\n\`\`\``;
}

/** Сокращает историю под бюджет. Текущий запрос (последние 8 сообщений) защищён: результаты свежих вызовов модель видит. */
export function trimMessages(msgs, budget = 60000) {
  const PROTECT = 8;
  const text = (m) => String(m.content);
  const size = () => msgs.reduce((n, m) => n + text(m).length, 0);
  const isRes = (m) => m.role === 'user' && text(m).startsWith('[Результаты инструментов]');
  const old = msgs.length - PROTECT;
  // 1) старые результаты инструментов: от самых давних
  for (let i = 0; i < old && size() > budget; i += 1) {
    if (isRes(msgs[i]) && text(msgs[i]).length > 300) {
      msgs[i] = { role: 'user', content: '[Результаты инструментов: опущены для экономии места]' };
    }
  }
  // 2) старые длинные реплики (вставки кода): оставляем начало
  for (let i = 0; i < old && size() > budget; i += 1) {
    if (msgs[i].role !== 'system' && text(msgs[i]).length > 1500) {
      msgs[i] = { ...msgs[i], content: `${text(msgs[i]).slice(0, 1500)}\n…[сокращено для экономии места]` };
    }
  }
  // 3) крайний случай: длинные результаты текущего запроса обрезаются, но не пропадают
  for (let i = Math.max(0, old); i < msgs.length && size() > budget; i += 1) {
    if (isRes(msgs[i]) && text(msgs[i]).length > 6000) {
      msgs[i] = { role: 'user', content: `${text(msgs[i]).slice(0, 6000)}\n…[результат обрезан: превышен бюджет сообщения]` };
    }
  }
  return msgs;
}

// ---------- группа 1: секреты в результатах инструментов и честность ----------
const RESULT_SECRETS = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}\b/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----/g,
  /\bBearer\s+[A-Za-z0-9._~+\/=-]{20,}/g,
];
const QUOTED_SECRET = /\b((?:api[_-]?key|secret|client[_-]?secret|token|password|passwd|auth[_-]?key)["']?\s*[:=]\s*)(["'])([^"'\s]{12,})\2/gi;

/** Скрывает секреты в результате инструмента до отправки модели. Код и обычный текст не меняются. */
export function redactSecrets(text) {
  let count = 0;
  let out = String(text ?? '');
  for (const re of RESULT_SECRETS) out = out.replace(re, () => { count += 1; return '***'; });
  out = out.replace(QUOTED_SECRET, (_, head, q) => { count += 1; return `${head}${q}***${q}`; });
  return { text: count ? `${out}\n[скрыто секретных значений: ${count}]` : out, count };
}

export function newEvidence() {
  return { reads: 0, lists: 0, searches: 0, runs: 0, errors: 0, lastBatchFailed: false, retries: 0, namesAsked: false };
}

/** Учёт того, что модель реально получила от инструментов. */
export function addEvidence(ev, call, r) {
  if (!r.ok) { ev.errors += 1; return; }
  if (call.tool === 'fs_read') ev.reads += 1;
  else if (call.tool === 'fs_list' || call.tool === 'fs_stat') ev.lists += 1;
  else if (call.tool === 'fs_search') ev.searches += 1;
  else if (call.connector === 'shell') ev.runs += 1;
}

/** Все вызовы пачки не удались по причине ошибки (отказ пользователя в карточке ошибкой не считается). */
export function batchFailed(results) {
  return results.length > 0 && results.every((x) => !x.ok && !/^Пользователь (?:отклонил|не разрешил)/.test(String(x.text || '')));
}

const ANALYZE = /проанализ|изуч|структур|что (?:там|внутри|в )|расскаж|оцени|вывод|разбер|устро|назнач/i;

/** Подсказка вместо преждевременного итога: не сдаваться после ошибки, не делать выводов по названиям. */
export function nextNudge(ev, request) {
  if (ev.lastBatchFailed && ev.retries < 2) {
    ev.retries += 1;
    return 'Последний вызов завершился ошибкой, а итог ты даёшь без повторной попытки. Не сдавайся: разбери текст ошибки, найди причину по нему, попробуй другой путь или инструмент (до двух новых попыток). Итог давай только после этого; если не вышло, назови точную ошибку и что осталось.';
  }
  if (!ev.namesAsked && ev.lists > 0 && ev.reads === 0 && ev.searches === 0 && ANALYZE.test(String(request || ''))) {
    ev.namesAsked = true;
    return 'Ты видел только названия файлов и папок. По названиям нельзя делать выводы о содержимом и назначении. Прочитай инструментом fs_read 2-3 ключевых файла (README, HANDOFF.md, package.json, главный модуль) и только потом отвечай. Если читать нечего, прямо напиши в итоге, что вывод сделан по названиям и не проверен.';
  }
  return null;
}

// B53: модель пообещала действие или оборвала ответ, а блока tool нет.
const PROMISE = /(?:^|[^а-яё])(?:вызову|вызываю|выполню|запущу|подключу|прочитаю|приступаю|создам|составлю|добавлю|обновлю|подготовлю|покажу)(?![а-яё])|план действий/i;
export function announceNudge(text, ev, toolsBy) {
  const s = String(text || '').trim();
  if (!s || (ev.announced || 0) >= 2) return null;
  if (!Object.keys(toolsBy || {}).length) return null;
  if (/\?\s*$/.test(s)) return null;
  const cutOff = s.length > 40 && /[`:,(—-]$/.test(s);
  if (!PROMISE.test(s) && !cutOff) return null;
  ev.announced = (ev.announced || 0) + 1;
  return 'Ты описал или пообещал действие, но блока tool в ответе нет или ответ оборван, поэтому ничего не выполнено. '
    + 'Не пересказывай план и не проси подтверждения: подтверждения запрашивает приложение карточкой. '
    + 'Ответь ТОЛЬКО блоком tool с первым шагом, например:\n'
    + FENCE + 'tool\n{"calls":[{"connector":"connectors","tool":"list_connectors","arguments":{}}]}\n' + FENCE;
}

const interfaceString = (maxLength = 120) => ({ type: 'string', minLength: 1, maxLength });
const interfaceBoolean = { type: 'boolean' };
const interfaceStrings = { type: 'array', maxItems: 32, items: interfaceString(180) };
const interfaceTool = (name, description, risk, properties = {}, required = Object.keys(properties)) => ({
  name, description, risk, inputSchema: { type: 'object', properties, required, additionalProperties: false },
});
export const STREAM_INTERFACE_TOOLS = [
  interfaceTool('inspect', 'Показать состояние приложения и карту разделов этой сборки. Чтение не снимает экран.', 'read'),
  interfaceTool('describe', 'Прочитать встроенную карту StreamXR: overview → surface → component, wiring, style, tokens, action; runtime — текущее состояние окна и выполнения. query — ID раздела, ID компонента, селектор, имя токена или команды; next_offset продолжает результат.', 'read', {
    resource: { type: 'string', enum: ['overview', 'runtime', 'surface', 'component', 'wiring', 'style', 'tokens', 'action'] },
    query: interfaceString(180), offset: { type: 'integer', minimum: 0 },
  }, []),
  interfaceTool('reconcile_backlog', 'Сохранить сверку рабочего бэклога с репозиторием и точку продолжения с сохранением очереди и статусов задач.', 'write'),
  interfaceTool('refine_toolbar', 'Исправить положение редактируемых подписей текущей панели на основе двух PNG. Проверить тем же эталоном и откатить ухудшение.', 'write'),
  interfaceTool('asis_page', 'Найти принадлежащую активному проекту страницу AS-IS через мост Figma.', 'read'),
  interfaceTool('window_state', 'Прочитать режим и фактические размеры главного окна Windows.', 'read'),
  interfaceTool('window_mode', 'Установить режим окна и дождаться подтверждённого размера WebView. После обзора верни предыдущий режим.', 'write', { mode: { type: 'string', enum: ['normal', 'maximized', 'fullscreen'] } }),
  interfaceTool('read_widgets', 'Осмотреть видимые элементы текущего экрана или верхнего диалога. Прочитать подписи, состояния, показания и доступные действия. Для остальных возможностей обратись к ui.describe.', 'read'),
  interfaceTool('use_widget', 'Выполнить указанное в read_widgets действие. После нажатия проверь результат через read_widgets, прокрути окно для остальных элементов.', 'write', {
    view: interfaceString(), id: interfaceString(), operation: { type: 'string', enum: ['click', 'fill', 'select'] }, value: { type: 'string', maxLength: 4096 },
  }, ['view', 'id', 'operation']),
  interfaceTool('scroll_regions', 'Найти области прокрутки текущего экрана, их положения и границы.', 'read'),
  interfaceTool('scroll_page', 'Прокрутить выбранную область на часть экрана. Возвращает фактическое перемещение и видимые подписи. Для полного обзора читай сверху вниз до atBottom и обходи вложенные области.', 'read', {
    view: interfaceString(), region: interfaceString(), direction: { type: 'string', enum: ['up', 'down', 'left', 'right', 'top', 'bottom'] },
  }),
  interfaceTool('screen_map', 'Связать фактическое открытое окно с компонентами, данными, стилями, обработчиками и местом команд Rust в данной сборке.', 'read'),
  interfaceTool('verify_restore', 'Испытать штатные экспорт и восстановление знаний в изолированной временной папке. Сверить все разделы и пути с рабочим снимком.', 'read'),
  interfaceTool('execution_trace', 'Прочитать историю поручений из журнала СТРИМа. Для проверки исходников текущего проекта доступны дополнительные диагностические пробы.', 'read', {
    diagnostics: { type: 'boolean' }, excludeTurn: { type: 'string' },
  }, []),
  interfaceTool('installation_report', 'Прочитать пути и версию работающего СТРИМа, профиль, установленный MCP, версию исходников, ветку Git, изменения дерева и недавние ошибки журнала.', 'read'),
  interfaceTool('read_view', 'Прочитать видимые заголовки, подписи кнопок, переходы и раскрываемые блоки окна. При ожидании плана возвращает его текст и варианты ответа.', 'read'),
  interfaceTool('toggle_details', 'Раскрыть или свернуть видимый блок по его подписи в текущем разделе.', 'write', {
    view: interfaceString(), label: interfaceString(240), expanded: interfaceBoolean,
  }),
  interfaceTool('review_plan', 'Ответ внешнего наставника на конкретную прочитанную карточку плана.', 'write', {
    id: interfaceString(), choice: { type: 'string', enum: ['approve', 'revise', 'cancel'] }, feedback: interfaceString(2000),
  }, ['id', 'choice']),
  interfaceTool('inspect_rendered', 'Проверить геометрию и применённые стили открытого окна после переноса или изменения.', 'read'),
  interfaceTool('inspect_asis_difference', 'Получить эталон текущего экрана и экспорт найденного AS-IS фрейма, сравнить PNG и показать области компонентов для разбора различий.', 'read'),
  interfaceTool('find_asis_frame', 'Найти редактируемый фрейм открытого экрана по его состоянию на страницах AS-IS текущего проекта в Figma.', 'read'),
  interfaceTool('asis_reference', 'Сохранить эталонный PNG собственного окна СТРИМа для указанного открытого раздела. Возвращает имя, размеры и состояние. Пиксели остаются локально.', 'read', {
    view: interfaceString(120),
  }),
  interfaceTool('asis_compare', 'Сравнить локальный эталон СТРИМа и экспорт Figma пиксель в пиксель. Имена файлов без путей. exact=true только при одинаковых размерах и нуле различий.', 'read', {
    reference: interfaceString(180), candidate: interfaceString(180),
  }),
  interfaceTool('open', 'Открыть раздел по ID из inspect.', 'read', { destination: interfaceString() }),
  interfaceTool('open_figma', 'Открыть Figma Desktop и запустить мост в указанном открытом файле.', 'read', {file:interfaceString(180)}, []),
  interfaceTool('figma_exam_capabilities', 'Проверить учебный файл, страницу и доступные действия одной попытки.', 'read', {
    file_key:{type:'string',enum:['z9bAMml3g1czzOJMVXsZNp']},attempt_id:interfaceString(80),
  }),
  interfaceTool('figma_exam_apply', 'Создать учебный пример в Figma для проверки Auto Layout, Grid, переноса текста или цветовой переменной.', 'write', {
    file_key: {type:'string',enum:['z9bAMml3g1czzOJMVXsZNp']}, attempt_id: interfaceString(80),
    spec: {anyOf:[{type:'object',additionalProperties:false,required:['direction','spacing','padding','children'],properties:{
      direction:{type:'string',enum:['HORIZONTAL','VERTICAL']}, spacing:{type:'integer',minimum:0,maximum:96},
      padding:{type:'integer',minimum:0,maximum:96}, children:{type:'array',minItems:2,maxItems:8,
        items:{type:'object',additionalProperties:false,required:['name','width','height'],properties:{
          name:interfaceString(64),width:{type:'integer',minimum:8,maximum:240},height:{type:'integer',minimum:8,maximum:160}}}},
    }},{type:'object',additionalProperties:false,required:['kind','width','secondWidth','columns','margin','gutter','rowHeight','tiles'],properties:{
      kind:{type:'string',enum:['grid_resize']}, width:{type:'integer',minimum:160,maximum:1920},
      secondWidth:{type:'integer',minimum:160,maximum:1920}, columns:{type:'integer',minimum:2,maximum:12},
      margin:{type:'integer',minimum:0,maximum:96}, gutter:{type:'integer',minimum:0,maximum:96},
      rowHeight:{type:'integer',minimum:8,maximum:240}, tiles:{type:'array',minItems:2,maxItems:16,
        items:{type:'object',additionalProperties:false,required:['name','col','span','row'],properties:{
          name:interfaceString(64),col:{type:'integer',minimum:0,maximum:11},span:{type:'integer',minimum:1,maximum:12},
          row:{type:'integer',minimum:0,maximum:15}}}},
    }},{type:'object',additionalProperties:false,required:['kind','width','secondWidth','padding','characters'],properties:{
      kind:{type:'string',enum:['text_reflow']},width:{type:'integer',enum:[320]},secondWidth:{type:'integer',enum:[1024]},
      padding:{type:'integer',minimum:12,maximum:32},characters:{type:'string',minLength:90,maxLength:360},
    }},{type:'object',additionalProperties:false,required:['kind','variableName','initialColor','secondColor','items'],properties:{
      kind:{type:'string',enum:['shared_variable']},variableName:interfaceString(64),
      initialColor:{type:'string',pattern:'^#[0-9A-Fa-f]{6}$'},secondColor:{type:'string',pattern:'^#[0-9A-Fa-f]{6}$'},
      items:{type:'array',minItems:2,maxItems:4,items:{type:'object',additionalProperties:false,required:['name'],properties:{name:interfaceString(64)}}},
    }}]},
  }),
  interfaceTool('figma_exam_resize', 'Установить вторую ширину учебной сетки или текстовой карточки для независимого чтения.', 'write', {
    file_key:{type:'string',enum:['z9bAMml3g1czzOJMVXsZNp']},attempt_id:interfaceString(80),node_id:interfaceString(80),
  }),
  interfaceTool('figma_exam_update_variable', 'Изменить только значение общей цветовой переменной своей учебной попытки.', 'write', {
    file_key:{type:'string',enum:['z9bAMml3g1czzOJMVXsZNp']},attempt_id:interfaceString(80),node_id:interfaceString(80),
  }),
  interfaceTool('figma_exam_observe', 'Перечитать фактические свойства фрейма одной учебной попытки.', 'read', {
    file_key:{type:'string',enum:['z9bAMml3g1czzOJMVXsZNp']},attempt_id:interfaceString(80),node_id:interfaceString(80),
  }),
  interfaceTool('figma_read', 'Прочитать дерево, компоненты или экспорт страницы Figma через мост СТРИМа. Доступно внешнему исполнителю.', 'read', {
    file: interfaceString(180),
    tool: { type: 'string', enum: ['figma_session', 'figma_tree', 'figma_inspect', 'figma_components', 'figma_shot', 'figma_study_notes', 'figma_capabilities', 'figma_design_context', 'figma_token_snapshot', 'figma_read_text'] },
    arguments: { type: 'object' },
  }),
  interfaceTool('figma_capture_asis', 'Отрисовать фактически открытый экран СТРИМа на уже согласованной странице AS-IS и экспортировать PNG.', 'write', {
    file: interfaceString(180), page: interfaceString(180),
  }),
  interfaceTool('figma_page_approved', 'Создать или открыть рабочую страницу согласованного шага Figma.', 'write', {
    file: interfaceString(180), page: interfaceString(180), task: interfaceString(64),
  }, ['file', 'page', 'task']),
  interfaceTool('figma_create_approved', 'Создать один фрейм на существующей согласованной странице активной задачи Figma и проверить его. Доступно внешнему исполнителю.', 'write', {
    file: interfaceString(180), page: interfaceString(180), task: interfaceString(64),
    frame: { type: 'object' },
    labels: { type: 'array', maxItems: 16, items: { type: 'object', additionalProperties: false,
      required: ['path', 'before', 'value'], properties: {
        path: { type: 'array', minItems: 2, maxItems: 4, items: interfaceString() },
        before: { type: 'string', maxLength: 80 }, value: { type: 'string', maxLength: 80 },
      },
    } },
  }, ['file', 'page', 'task', 'frame']),
  interfaceTool('figma_link_approved', 'Связать кнопки с фреймами на согласованной странице активной задачи Figma и перечитать переходы.', 'write', {
    file: interfaceString(180), page: interfaceString(180), task: interfaceString(64),
    links: { type: 'array', minItems: 1, maxItems: 16, items: {
      type: 'object', additionalProperties: false, required: ['node_id', 'destination_id'],
      properties: { node_id: interfaceString(64), destination_id: interfaceString(64) },
    } },
  }),
  interfaceTool('download_local_model', 'Запустить загрузку согласованной модели в локальную Ollama.', 'write', { model: interfaceString(180) }),
  interfaceTool('local_model_downloads', 'Прочитать состояние загрузок локальных моделей СТРИМа.', 'read', {}),
  interfaceTool('set_mode', 'Переключить режим работы по ID.', 'read', { id: interfaceString() }),
  interfaceTool('set_panel', 'Показать или скрыть панель проекта.', 'read', { visible: interfaceBoolean }),
  interfaceTool('create_project', 'Создать карточку проекта СТРИМа. Если передана существующая разрешённая папка, привязать её. Повтор для той же папки открывает имеющуюся карточку.', 'write', {
    name: interfaceString(120), path: interfaceString(1000),
  }, ['name']),
  interfaceTool('connect_project', 'Привязать свободную рабочую папку к существующей пустой карточке по её ID. Папка должна быть разрешена для файловых инструментов.', 'write', {
    id: interfaceString(), path: interfaceString(1000),
  }),
  interfaceTool('open_project', 'Открыть существующий проект по ID.', 'read', { id: interfaceString() }),
  interfaceTool('read_project', 'Получить паспорт проекта и ревизию по ID.', 'read', { id: interfaceString() }),
  interfaceTool('update_project', 'Обновить описание проекта по ревизии из read_project.', 'write',
    { id: interfaceString(), expected_revision: interfaceString(), description: { type: 'string', maxLength: 4000 } }),
  interfaceTool('enqueue_task', 'Добавить поручение в бэклог проекта без запуска и замены текущего плана. Доступно во время выполнения задачи.', 'write', {
    project: interfaceString(120), title: interfaceString(250), priority: { type: 'string', enum: ['P0', 'P1', 'P2', 'P3', 'P4'] },
    zone: interfaceString(120), note: { type: 'string', maxLength: 12000 }, deps: interfaceStrings,
  }, ['project', 'title']),
  interfaceTool('list_tasks', 'Прочитать страницу задач либо выборку по точным ID.', 'read', {
    offset: { type: 'integer', minimum: 0 }, limit: { type: 'integer', minimum: 1, maximum: 100 }, ids: interfaceStrings,
  }, []),
  interfaceTool('read_queue', 'Прочитать текущую задачу, очередь и ревизию плана проекта.', 'read', { project: interfaceString() }),
  interfaceTool('set_queue', 'Назначить текущую задачу и последовательность следующих. Проверяет ревизию и зависимости.', 'write', {
    project: interfaceString(), expected_revision: interfaceString(), current: interfaceString(), next: interfaceStrings,
  }),
  interfaceTool('record_task_result', 'Принять обычную карточку по проверенному результату. Для шагов согласованной программы действует самостоятельная проверка.', 'write', {
    project: interfaceString(), id: interfaceString(), expected_revision: interfaceString(), evidence: interfaceString(500),
  }),
  interfaceTool('update_task', 'Изменить название или описание задачи по ревизии из list_tasks.', 'write',
    { id: interfaceString(), expected_revision: interfaceString(), title: interfaceString(250),
      note: { type: 'string', maxLength: 4000 } }, ['id', 'expected_revision']),
  interfaceTool('rename_project', 'Переименовать существующий проект по ID, указав его текущее имя.', 'write',
    { id: interfaceString(), expected_name: interfaceString(), name: interfaceString() }),
  interfaceTool('set_model', 'Выбрать доступную модель указанного провайдера для следующих задач.', 'write',
    { provider: interfaceString(), model: interfaceString() }),
  interfaceTool('core_inventory', 'Получить ID, имена и состояние агентов и навыков из установленного ядра.', 'read'),
  interfaceTool('read_skill', 'Прочитать навык ядра и ревизию по ID.', 'read', { id: interfaceString() }),
  interfaceTool('update_skill', 'Обновить существующий навык по ID и ревизии из read_skill.', 'write',
    { id: interfaceString(), expected_revision: interfaceString(), name: interfaceString(),
      body: interfaceString(24000), triggers: interfaceStrings, enabled: interfaceBoolean }, ['id', 'expected_revision']),
  interfaceTool('editor_operation', 'Вызов плагина через правила рабочего профиля MCP.', 'write',
    {client:interfaceString(160),model:interfaceString(120),projectId:interfaceString(128),
      editor:{type:'string',enum:['blender','unreal']},tool:interfaceString(100),arguments:{type:'object'},
      reference:interfaceString(36)},['client','model','projectId','editor','tool','reference']),
  interfaceTool('chat_notice','Текстовое сообщение подключённого клиента в активный чат без вызова модели.', 'write',
    {id:interfaceString(36),client:interfaceString(160),projectId:interfaceString(128),session:interfaceString(256),text:interfaceString(4000),started:{type:'number'}},['id','client','projectId','session','text','started']),
  interfaceTool('chat_exchange', 'Вопрос или ответ внешнего клиента в выбранном чате MCP.', 'write',
    {id:interfaceString(36),client:interfaceString(160),model:interfaceString(120),reply:interfaceString(16000)},['id','client','model']),
  interfaceTool('mentor_history', 'Читать сводку недавних проверок советов наставников без текстов и данных проекта.', 'read', {}),
  interfaceTool('mentor_request', 'Прочитать запрос внешнему наставнику через MCP. Для авто укажи client: Qwen или Codex.', 'read', { client: interfaceString(48) }, []),
  interfaceTool('mentor_reply', 'Вернуть совет по ID открытого запроса наставнику. Совет не меняет проект.', 'write', { id: interfaceString(64), reply: interfaceString(8000), client: interfaceString(48), model: interfaceString(120) }, ['id', 'reply']),
  interfaceTool('read_agent', 'Прочитать профиль агента и его ревизию по ID.', 'read', { id: interfaceString() }),
  interfaceTool('update_agent', 'Обновить существующего агента по ID и ревизии из read_agent.', 'write',
    { id: interfaceString(), expected_revision: interfaceString(), name: interfaceString(),
      instruction: interfaceString(12000), rules: interfaceStrings, enabled: interfaceBoolean }, ['id', 'expected_revision']),
];

export async function interfaceRevision(data) {
  const bytes = new TextEncoder().encode(JSON.stringify(data));
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

export function figmaTaskBrief(request, { uiSubject, backlogTask, readOnly } = {}) {
  const allPages = /(?:все|кажд(?:ую|ой|ая))\s+страниц/iu.test(request)
    || (needsSourceResearch(request) && /\bfigma\s*:\s*страницы\s+в\s+файле/iu.test(request));
  const build = !readOnly && /созда|разработ|обнов|доработ|собер|отрис|спроект/iu.test(request)
    && /прототип|концепт|макет|экран|интерфейс/iu.test(request);
  const archive = backlogTask && /архив/iu.test(request);
  const components = /компонент|ui kit|дизайн.систем/iu.test(request);
  const researchFirst = /после\s+(?:того\s+как|изучени|анализ|исследован)/iu.test(request);
  const interactive = /кликабельн|интерактивн|переход/iu.test(request);
  const steps = [];
  if (allPages) steps.push('Составить карту страниц указанного или открытого файла Figma с назначением каждой.');
  else if (readOnly || /изучи|проанализируй|исследуй|проверь/iu.test(request)) steps.push('Изучить указанные материалы в Figma.');
  if (uiSubject) steps.push('Разобрать рабочее окно СТРИМа, его разделы и действия.');
  if (backlogTask) steps.push(archive ? 'После завершения исследования Figma и текущего СТРИМа архивировать старый бэклог и приоритезировать новый.'
    : 'Подготовить и приоритезировать задачи проекта.');
  if (build && uiSubject && /структур/iu.test(request)) steps.push('Описать структуру текущего интерфейса и назначение экранов в Figma.');
  if (build) steps.push(components ? 'Собрать обновлённый интерфейс на существующих компонентах Figma.'
    : 'Внести запрошенные изменения в прототип.');
  if (interactive) steps.push('Проверить переходы в прототипе и описать причины решений.');
  const goal = uiSubject && build ? 'Подготовить более удобный интерфейс СТРИМа.'
    : build ? 'Подготовить запрошенный макет или обновление в Figma.' : 'Ответить по проверенным данным Figma.';
  return { goal, steps, allPages, researchFirst };
}
