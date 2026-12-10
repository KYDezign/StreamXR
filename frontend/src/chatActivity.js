// Group adjacent receipts only. Transcript indices remain the anchors for search and ratings.
export function chatBlocks(messages) {
  const blocks = [];
  messages.forEach((message, index) => {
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
