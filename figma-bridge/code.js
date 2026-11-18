// StreamXR Bridge — исполняет команды моста внутри Figma.
figma.showUI(__html__, { visible: false, width: 1, height: 1 });

figma.ui.onmessage = async (msg) => {
  if (!msg || !msg.id || !msg.cmd) return;
  try {
    const data = await run(msg.cmd.tool, msg.cmd.args || {});
    figma.ui.postMessage({ id: msg.id, ok: true, data: data });
  } catch (e) {
    figma.ui.postMessage({ id: msg.id, ok: false, data: String(e && e.message ? e.message : e) });
  }
};

async function nodeById(id) {
  if (figma.getNodeByIdAsync) return await figma.getNodeByIdAsync(String(id));
  return figma.getNodeById(String(id));
}

function brief(n) {
  return {
    id: n.id, name: n.name, type: n.type,
    x: Math.round(n.x || 0), y: Math.round(n.y || 0),
    w: Math.round(n.width || 0), h: Math.round(n.height || 0)
  };
}

async function run(tool, args) {
  if (tool === 'figma_tree') {
    const pages = figma.root.children.map(function (p) { return { id: p.id, name: p.name }; });
    const cur = figma.currentPage;
    return {
      file: figma.root.name,
      page: cur.name,
      pages: pages,
      nodes: cur.children.map(brief)
    };
  }
  if (tool === 'figma_info') {
    return {
      file: figma.root.name,
      page: figma.currentPage.name,
      selection: figma.currentPage.selection.map(brief)
    };
  }
  if (tool === 'figma_shot') {
    let node = null;
    if (args.node_id) node = await nodeById(args.node_id);
    else node = figma.currentPage.selection[0];
    if (!node) throw new Error('Нет выделения и не задан node_id');
    if (typeof node.exportAsync !== 'function') throw new Error('Узел не поддерживает экспорт');
    const scale = Number(args.scale) || 1;
    const bytes = await node.exportAsync({ format: 'PNG', constraint: { type: 'SCALE', value: scale } });
    return { name: node.name || 'frame', bytes: Array.from(bytes) };
  }
  throw new Error('Неизвестный инструмент: ' + tool);
}
