// Group adjacent receipts only. Transcript indices remain the anchors for search and ratings.
export function chatBlocks(messages) {
  const blocks = [];
  const turns = new Map();
  let question;
  messages.forEach((message, index) => {
    if (message.role === 'user') question = message;
    const diagnostic = message.role === 'system' && message.turnId &&
      (['route','context'].includes(message.diagnostic) || /^СТРИМ: (?:задача «[^»]+» · агенты: |опыт найден локально \(|роль «[^»]+» выбрана локальной моделью )/u.test(message.content));
    if (diagnostic) {
      let block = turns.get(message.turnId);
      if (!block) {
        block = { index, notes: [], question };
        turns.set(message.turnId, block);
        blocks.push(block);
      }
      block.notes.push({message,index});
      return;
    }
    if (message.role === 'assistant' && !message.mcpSource && !message.noticeClient) {
      const block = turns.get(message.turnId);
      if (block && !block.answer) block.answer = message;
      else if (message.phases?.length || (message.meta && question && !question.mcpChat)) {
        blocks.push({index, notes:[], answer:message, question});
      }
    }
    const previous = blocks.at(-1);
    if (message.role === 'tool' && previous?.commands && previous.turnId === message.turnId) {
      previous.commands.push(message);
    } else if (message.role === 'tool') {
      blocks.push({ index, commands: [message], turnId: message.turnId });
    } else {
      blocks.push({ index, message });
    }
  });
  return blocks;
}

export function revealMessage(node) {
  const group = node?.closest('details.chat-work');
  if (group) group.open = true;
  node?.scrollIntoView({ block: 'center' });
}
