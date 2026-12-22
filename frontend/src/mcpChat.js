export const recommendedModels = client => {
  if (client === 'Qwen Code') return ['qwen3.8-max','qwen3.7-max','qwen4-max'];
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
    ...(Number.isFinite(source.time) && now>=source.time ? {responseMs:now-source.time}:{}),
    meta:'MCP · '+ticket.client+' · '+ticket.model, mcpSource:source.id};
  return {data:{id:source.id,status:'answered'},rows:rows.flatMap(m=>m===source ?
    [{...source,mcpChat:{...ticket,status:'answered',ended:now}},answer] : [m])};
}

export function transferPrompt(message,project) {
  const {client,model}=message.mcpChat;
  if(project?.path && project.id!=null) {
    const ticket=JSON.stringify({id:message.id,client,model});
    return 'В модели '+model+' вызови streamxr.sx_chat '+ticket+
      '. Выполни только указанное пользователем поручение через streamxr.sx_editor с полями '+
      JSON.stringify({projectId:String(project.id),client,model})+
      ' и editor, tool, arguments. Сначала проверь открытую сцену. При ожидании используй sx_result, не повторяй запись. '+
      'Все результаты и редактируемые исходники сохраняй только в папке проекта '+JSON.stringify(project.path)+
      ' без перезаписи. Для Blender укажи одинаковое arguments.name латиницей в blender_assembly, blender_save_copy и blender_export. Проверь sourceFile и файл .blend. Если операция недоступна, сообщи об этом. '+
      'Верни проверенные результаты и ID операций через sx_chat с теми же параметрами и полем reply.';
  }
  return 'В выбранной модели ' +model+' вызови инструмент streamxr.sx_chat с параметрами '+
    JSON.stringify({id:message.id,client,model})+
    '. Ответь на полученный вопрос и вызови sx_chat ещё раз с теми же полями и дополнительным полем reply с текстом ответа. Не выполняй других действий.';
}

