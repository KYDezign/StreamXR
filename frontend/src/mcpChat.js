export const recommendedModels = client => {
  if (client === 'Qwen') return ['Qwen3.8-Max','Qwen3.7','Qwen4-Max'];
  return [];
};

export function chatExchange(rows, args, now, mask) {
  const source = rows.find(m => m.role === 'user' && m.id === args.id && m.mcpChat);
  const ticket = source?.mcpChat;
  if (!ticket || ticket.client !== args.client || ticket.model !== args.model)
    throw Error('Проверьте открытый чат, ID, клиента и модель.');
  if (ticket.status !== 'pending' || now >= ticket.expires)
    throw Error('Вопрос закрыт или срок ожидания истёк.');
  if (args.reply === undefined) return {data:{id:source.id,question:source.content,model:ticket.model}};
  const text = mask('assistant',args.reply.trim());
  if (!text?.trim()) throw Error('Получен пустой ответ.');
  const answer = {id:crypto.randomUUID(),role:'assistant',content:text,time:now,
    meta:'MCP · '+ticket.client+' · '+ticket.model, mcpSource:source.id};
  return {data:{id:source.id,status:'answered'},rows:rows.flatMap(m=>m===source ?
    [{...source,mcpChat:{...ticket,status:'answered'}},answer] : [m])};
}

export function transferPrompt(message) {
  const {client,model}=message.mcpChat;
  return 'В выбранной модели '+model+' вызови инструмент streamxr.sx_chat с параметрами '+
    JSON.stringify({id:message.id,client,model})+
    '. Ответь на полученный вопрос и вызови sx_chat ещё раз с теми же полями и дополнительным полем reply с текстом ответа. Не выполняй других действий.';
}

