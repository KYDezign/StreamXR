// Обычный чат с моделью, у которой есть инструменты. Цикл: ответ модели → вызовы → результаты → ответ.
// Чтение внутри разрешённых папок идёт сразу, доступ к новой папке и любые изменения подтверждает пользователь.
// Каждый обмен пишется в журнал: так СТРИМ учится на запросах и их исходах.
import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import {
  sanitizeRequest, detectTargets, foldJournal, findSimilar, experienceBlock, summarizeTools,
  buildSystem, parseToolCalls, formatToolResults, riskOf, guessFolder, rootFor,
  FILE_INTENT, REFUSAL, TOOL_REMINDER, refusalNudge, trimMessages,
} from './pipeline';
import { prepareWithStream } from './streamLayer';

const MAX_ITER = 10;
const short = (s, n) => (String(s).length > n ? `${String(s).slice(0, n)}…` : String(s));

function describeCall(call) {
  const a = call.arguments || {};
  if (call.connector === 'files') {
    if (call.tool === 'fs_edit') return `Файл: ${a.path}\nЗаменить:\n${short(a.old, 400)}\nНа:\n${short(a.new, 400)}`;
    if (call.tool === 'fs_write') return `Файл: ${a.path}${a.overwrite ? ' (перезапись, копия сохранится)' : ' (новый)'}\n${short(a.content, 400)}`;
    return `${call.tool}: ${a.path}`;
  }
  return `${call.connector}.${call.tool}\n${short(JSON.stringify(a), 500)}`;
}

function callLabel(call) {
  const a = call.arguments || {};
  const target = a.path || a.query || '';
  return `${call.connector}.${call.tool}${target ? ` ${short(target, 80)}` : ''}`;
}

const SHELL_TOOLS = [{
  name: 'shell_run',
  description: 'Запускает команду из белого списка в папке проекта. Разрешено: python verify_python.py, python check_project.py, python backlog.py, python -m py_compile, git status, git log, git diff, cargo check. Символы |, >, &, ;, --output и перевод строки запрещены.',
}];

async function loadTools() {
  const out = {};
  out.shell = SHELL_TOOLS;
  try { out.files = await invoke('fs_tools'); } catch { /* нет файлового коннектора */ }
  try {
    for (const id of await invoke('mcp_status')) {
      try { out[id] = await invoke('mcp_tools', { id }); } catch { /* пропускаем */ }
    }
  } catch { /* нет MCP */ }
  return out;
}

export function useAgent({ provider, model, providerLabel, projectName, modeLabel }) {
  const [events, setEvents] = useState([]);
  const [asks, setAsks] = useState({});
  const [journalPath, setJournalPath] = useState('');
  const resolvers = useRef({});

  useEffect(() => {
    invoke('journal_read', { limit: 2000 }).then(setEvents).catch(() => {});
    invoke('journal_info').then(setJournalPath).catch(() => {});
  }, []);

  async function log(taskId, type, data) {
    const event = { taskId, type, t: Date.now(), ...data };
    setEvents((e) => [...e, event]);
    try { await invoke('journal_append', { event }); } catch { /* журнал не должен ломать работу */ }
  }

  /** Вопрос пользователю прямо в чате. Возвращает id выбранной кнопки. */
  function askUser(spec, append) {
    const id = `a${Date.now()}${Math.floor(Math.random() * 1000)}`;
    setAsks((a) => ({ ...a, [id]: { ...spec, id, choice: null } }));
    append({ role: 'ask', askId: id });
    return new Promise((resolve) => { resolvers.current[id] = resolve; });
  }

  function answer(id, choice) {
    setAsks((a) => ({ ...a, [id]: { ...a[id], choice } }));
    const r = resolvers.current[id];
    delete resolvers.current[id];
    if (r) r(choice);
  }

  async function invokeCall(call) {
    if (call.connector === 'shell') {
      return invoke('shell_run', { command: String(call.arguments?.command || '') });
    }
    return call.connector === 'files'
      ? invoke('fs_call', { tool: call.tool, arguments: call.arguments })
      : invoke('mcp_call', { id: call.connector, tool: call.tool, arguments: call.arguments });
  }

  /** Выполняет один вызов с нужными разрешениями. Возвращает { ok, text }. */
  async function runCall(call, toolsBy, append, turnId) {
    const label = callLabel(call);
    const list = toolsBy[call.connector];
    if (!list) return { label, ok: false, text: `Программа «${call.connector}» не подключена.` };
    if (!list.some((t) => t.name === call.tool)) return { label, ok: false, text: `В программе «${call.connector}» нет инструмента «${call.tool}».` };

    const risk = riskOf(call.connector, call.tool);
    if (risk !== 'read') {
      const choice = await askUser({
        title: risk === 'destructive'
          ? 'Модель хочет удалить'
          : risk === 'exec' ? 'Модель хочет выполнить команду' : 'Модель хочет изменить',
        detail: `${call.connector === 'shell' ? 'Команда: ' + (call.arguments?.command || '') + '\n\n' : ''}${describeCall(call)}${call.connector === 'files' ? '\n\nЕсли папка открыта только для чтения, она будет открыта для записи.' : ''}`,
        danger: risk === 'destructive',
        options: [{ id: 'yes', label: 'Разрешить' }, { id: 'no', label: 'Отклонить' }],
      }, append);
      await log(turnId, 'decision', { kind: choice === 'yes' ? 'approve' : 'reject', note: label });
      if (choice !== 'yes') return { label, ok: false, text: 'Пользователь отклонил это действие.' };
    }

    const attempt = async () => {
      try { return { ok: true, text: await invokeCall(call) }; } catch (e) { return { ok: false, text: String(e) }; }
    };
    let res = await attempt();

    if (!res.ok && call.connector === 'files') {
      if (/вне разрешённых|не выдан/.test(res.text)) {
        const folder = guessFolder(call.arguments.path);
        if (!folder) return { label, ok: false, text: `${res.text} Укажите полный путь вида D:/папка.` };
        const choice = await askUser({
          title: 'Разрешить изучить папку?',
          detail: folder,
          options: [{ id: 'read', label: 'Только читать' }, { id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }],
        }, append);
        await log(turnId, 'decision', { kind: choice === 'no' ? 'reject' : 'approve', note: `доступ к папке` });
        if (choice === 'no') return { label, ok: false, text: 'Пользователь не разрешил доступ к этой папке.' };
        try {
          await invoke('fs_root_add', { path: folder, write: choice === 'write' });
          res = await attempt();
        } catch (e) {
          res = { ok: false, text: String(e) };
        }
      } else if (/только для чтения/.test(res.text) && risk !== 'read') {
        try {
          const roots = await invoke('fs_roots_get');
          const root = rootFor(call.arguments.path, roots);
          if (root) {
            await invoke('fs_root_set_write', { path: root.path, write: true });
            res = await attempt();
          }
        } catch (e) {
          res = { ok: false, text: String(e) };
        }
      }
    }
    return { label, ok: res.ok, text: res.text };
  }

  /** Один запрос пользователя: цикл «модель → инструменты → модель», пока не будет обычного ответа. */
  async function run({ payload, text, append }) {
    const turnId = `t${Date.now()}`;
    const command = provider === 'router' ? 'router_chat' : 'gigachat_chat';
    const { clean, redacted } = sanitizeRequest(text);
    if (redacted > 0) append({ role: 'system', content: `Из запроса убрано секретных данных: ${redacted}.` });

    const toolsBy = await loadTools();
    const roots = await invoke('fs_roots_get').catch(() => []);
    const sum = summarizeTools(toolsBy, detectTargets(clean));
    const known = foldJournal(events);
    const prep = await prepareWithStream({ text: clean, cases: known, lexical: findSimilar(clean, known) });
    if (prep.notes.length) append({ role: 'system', content: `СТРИМ: ${prep.notes.join('; ')}.` });
    const system = buildSystem({ toolsText: sum.text, experience: prep.experience, roleText: prep.roleText, project: projectName, mode: modeLabel, roots, request: clean });

    const msgs = [{ role: 'system', content: system }, ...payload];
    for (let i = msgs.length - 1; i >= 0; i -= 1) {
      if (msgs[i].role === 'user') {
        msgs[i] = { role: 'user', content: FILE_INTENT.test(clean) ? `${clean}\n\n${TOOL_REMINDER}` : clean };
        break;
      }
    }
    await log(turnId, 'request', { text: clean, project: projectName || '' });

    let lastModel = model;
    let nudged = false;
    let emptyRetried = false;
    for (let iter = 0; iter <= MAX_ITER; iter += 1) {
      let reply;
      try {
        reply = await invoke(command, { messages: trimMessages(msgs), model });
      } catch (error) {
        append({ role: 'assistant', content: `Запрос к провайдеру завершился ошибкой: ${String(error)}. Продолжение остановлено; уже выполненные действия не отменены. Проверьте подключение и повторите запрос.`, meta: `${providerLabel} · ${lastModel}`, turnId });
        return;
      }
      if (!String(reply?.text || '').trim()) {
        if (!emptyRetried && iter < MAX_ITER) {
          emptyRetried = true;
          append({ role: 'system', content: 'Провайдер вернул пустой ответ. Выполняется одна повторная попытка; её токены могут тарифицироваться.' });
          msgs.push({ role: 'user', content: 'Предыдущий ответ был пустым. Продолжи по уже полученным результатам, не повторяя выполненные действия. Дай непустой ответ: итог либо наблюдаемая ошибка и следующий шаг.' });
          continue;
        }
        append({ role: 'assistant', content: 'Провайдер вернул пустой ответ; причина неизвестна. Автоматическое продолжение остановлено. Уже выполненные действия не отменены. Проверьте подключение или выберите другую модель и повторите запрос.', meta: `${providerLabel} · ${lastModel}`, turnId });
        return;
      }
      lastModel = reply.model || model;
      const parsed = iter < MAX_ITER ? parseToolCalls(reply.text) : null;
      if (!parsed && iter === 0 && !nudged && FILE_INTENT.test(clean) && REFUSAL.test(reply.text) && toolsBy.files) {
        // слабая модель отказалась от инструментов: один раз напоминаем, как их вызвать
        nudged = true;
        msgs.push({ role: 'assistant', content: reply.text });
        msgs.push({ role: 'user', content: refusalNudge(clean) });
        continue;
      }
      if (!parsed) {
        const stuck = parseToolCalls(reply.text);
        const finalText = stuck ? (stuck.before || 'Модель не смогла завершить ответ: исчерпан лимит вызовов.') : reply.text;
        append({ role: 'assistant', content: finalText || 'Модель не сформировала итог. Выполненные действия не отменены; следующий шаг — проверить журнал и продолжить с последнего подтверждённого результата.', meta: `${providerLabel} · ${lastModel}`, turnId });
        return;
      }

      await log(turnId, 'plan', { steps: parsed.calls.map((c) => ({ connector: c.connector, tool: c.tool, risk: riskOf(c.connector, c.tool) })) });
      const results = [];
      for (const call of parsed.calls) {
        const r = await runCall(call, toolsBy, append, turnId);
        results.push(r);
        append({ role: 'tool', content: `${r.label} — ${r.ok ? 'готово' : 'ошибка'}`, failed: !r.ok });
        await log(turnId, 'exec', { connector: call.connector, tool: call.tool, status: r.ok ? 'ok' : 'error' });
      }
      msgs.push({ role: 'assistant', content: reply.text });
      msgs.push({
        role: 'user',
        content: formatToolResults(results) + (iter + 1 >= MAX_ITER ? '\n\nЛимит вызовов исчерпан. Дай итоговый ответ по полученным данным без блока tool.' : ''),
      });
    }
  }

  function rate(turnId, outcome) {
    return log(turnId, 'outcome', { outcome, note: '' });
  }

  const cases = foldJournal(events);
  const stats = {
    total: cases.length,
    ok: cases.filter((c) => c.outcome === 'ok').length,
    partial: cases.filter((c) => c.outcome === 'partial').length,
    fail: cases.filter((c) => c.outcome === 'fail').length,
    withTools: cases.filter((c) => c.steps.length > 0).length,
  };

  return { asks, answer, run, rate, stats, journalPath };
}
