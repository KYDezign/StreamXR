export const endpoint = 'http://127.0.0.1:8766/mcp';

// Reference only. Clients that cannot expand environment variables should use stdio.
export const localAuth = { Authorization: 'Bearer ${STREAMXR_MCP_BEARER}' };

export function configFor(transport, script) {
  if (!['streamableHttp', 'sse', 'stdio'].includes(transport)) throw Error('Неизвестный транспорт');
  if (transport === 'stdio' && !script) throw Error('В этой установке отсутствует скрипт STDIO.');
  const streamxr = transport === 'stdio' ? {command:'node', args:[script]} : {type:transport, url:endpoint, headers:localAuth};
  return JSON.stringify({mcpServers:{streamxr}}, null, 2);
}

export function transportFromJson(text, script) {
  let root;
  try {root = JSON.parse(text);} catch {throw Error('Проверьте синтаксис JSON.');}
  const cfg = root?.mcpServers?.streamxr;
  if (!cfg || Object.keys(root).length !== 1 || Object.keys(root.mcpServers).length !== 1)
    throw Error('Нужен один сервер mcpServers.streamxr.');
  const type = cfg.type ?? (cfg.command ? 'stdio' : 'streamableHttp');
  const expected = JSON.parse(configFor(type, script)).mcpServers.streamxr;
  const canonical = {...cfg, type};
  if (type === 'stdio') delete canonical.type;
  else if (!Object.hasOwn(canonical, 'headers')) canonical.headers = localAuth; // pre-auth profiles store only a transport
  if (Object.keys(canonical).length !== Object.keys(expected).length ||
      Object.entries(expected).some(([k,v]) => JSON.stringify(canonical[k]) !== JSON.stringify(v)))
    throw Error('Допустим только локальный мост СТРИМа без дополнительных параметров. Сверьтесь с примером.');
  return type;
}

