import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, extname, relative, resolve } from 'node:path';
import { parseSync } from 'vite';
import postcss from 'postcss';

const virtualId = 'virtual:streamxr-ui-catalog';

export function buildUiCatalog(root, watch = () => {}) {
  const sources = new Map();
  const components = {};
  const styles = [];
  const fileName = (path) => relative(root, path).replaceAll('\\', '/');

  function visitFile(path, layers = []) {
    if (sources.has(path)) return;
    watch(path);
    const text = readFileSync(path, 'utf8');
    sources.set(path, text);
    const file = fileName(path);
    if (extname(path) === '.css') {
      const sheet = postcss.parse(text, { from: path });
      sheet.walkAtRules('import', rule => {
        const match = /^(?:url\(\s*)?['"](\.[^'"]+)['"]\s*\)?(?:\s+layer\(([\w.-]+)\))?$/u.exec(rule.params);
        if (match) visitFile(resolve(dirname(path), match[1]), match[2] ? [...layers, '@layer ' + match[2]] : layers);
      });
      sheet.walkRules((rule) => {
        if (/keyframes$/u.test(rule.parent.name || '')) return;
        const context = [];
        for (let parent = rule.parent; parent?.type === 'atrule'; parent = parent.parent) {
          context.unshift(`@${parent.name} ${parent.params}`);
        }
        styles.push({ file, selector: rule.selector, context: [...layers, ...context], declarations: rule.nodes
          .filter((node) => node.type === 'decl').map(({ prop, value, important }) => [prop, value, Boolean(important)]) });
      });
      return;
    }
    const { program, errors } = parseSync(path, text);
    if (errors.length) throw new Error(`${file}: ${errors[0].message}`);
    const imports = new Map();
    function* dependencies(node) {
      if (!node || typeof node !== 'object') return;
      if (node.type === 'ImportDeclaration' || node.type === 'ImportExpression') {
        if (typeof node.source?.value === 'string') yield node;
        return;
      }
      for (const child of Object.values(node)) yield* dependencies(child);
    }
    for (const entry of dependencies(program)) {
      const specifier = entry.source.value;
      if (!specifier.startsWith('.')) continue;
      const base = resolve(dirname(path), specifier);
      const target = (extname(base) ? [base] : ['.jsx', '.js', '.css'].map((ext) => base + ext))
        .find((candidate) => sources.has(candidate) || canRead(candidate));
      if (!target || !/\.(?:jsx?|css)$/u.test(target)) continue;
      visitFile(target);
      for (const binding of entry.specifiers || []) imports.set(binding.local.name, fileName(target));
    }
    if (extname(path) !== '.jsx') return;

    const code = (node) => node ? text.slice(node.start, node.end).replace(/\s+/gu, ' ').trim().slice(0, 240) : '';
    function describe(node) {
      if (node.type === 'JSXText') return code(node) || null;
      if (node.type === 'JSXFragment') return { element: 'fragment', children: node.children.map(describe).filter(Boolean) };
      if (node.type === 'JSXExpressionContainer') return describe(node.expression);
      if (node.type === 'ConditionalExpression') return { when: code(node.test), then: describe(node.consequent), otherwise: describe(node.alternate) };
      if (node.type === 'LogicalExpression') return { left: code(node.left), operator: node.operator, right: describe(node.right) };
      if (node.type === 'CallExpression' && node.callee.property?.name === 'map') {
        return { each: code(node.callee.object), children: findMarkup(node.arguments[0]) };
      }
      if (node.type !== 'JSXElement') return node.type === 'JSXEmptyExpression' ? null : { expression: code(node) };
      const opening = node.openingElement;
      const element = code(opening.name);
      const attrs = {};
      for (const prop of opening.attributes) {
        const key = prop.name && code(prop.name);
        if (!key || key === 'key' || key === 'ref') continue;
        const value = prop.value;
        attrs[key] = value?.type === 'Literal' ? value.value : value ? code(value.expression || value) : true;
      }
      return { element, ...(imports.has(element) ? { componentFile: imports.get(element) } : {}),
        ...(Object.keys(attrs).length ? { props: attrs } : {}), children: node.children.map(describe).filter(Boolean) };
    }

    function findMarkup(node) {
      if (!node || typeof node !== 'object') return [];
      if (node.type === 'JSXElement' || node.type === 'JSXFragment') return [describe(node)];
      return Object.values(node).flatMap((value) => Array.isArray(value) ? value.flatMap(findMarkup) : findMarkup(value));
    }

    for (const statement of program.body) {
      const declaration = statement.declaration || statement;
      const declarations = declaration.declarations || [declaration];
      for (const item of declarations) {
        const name = item.id?.name;
        if (!/^[A-Z]/u.test(name || '')) continue;
        const elements = findMarkup(item.body || item.init);
        if (!elements.length) continue;
        const dependencies = new Set();
        const classes = new Set();
        function collect(value) {
          if (!value || typeof value !== 'object') return;
          if (/^[A-Z]/u.test(value.element || '')) dependencies.add(value.element);
          if (value.props?.className) {
            for (const word of String(value.props.className).match(/[\w-]+/gu) || []) classes.add(word);
          }
          Object.values(value).forEach(collect);
        }
        collect(elements);
        const variants = {};
        const wiring = [];
        function callsIn(node) {
          if (!node || typeof node !== 'object') return [];
          const call = node.type === 'CallExpression' ? code(node.callee) : '';
          const args = call && /(?:^invoke$|^localStorage\.|^sessionStorage\.)/u.test(call) ? node.arguments : [];
          const label = args[0]?.type === 'Literal' ? `${call}(${code(args[0])})` : call;
          return [...(label ? [label] : []), ...Object.values(node).flatMap((value) =>
            Array.isArray(value) ? value.flatMap(callsIn) : callsIn(value))];
        }
        function findVariants(node) {
          if (!node || typeof node !== 'object') return;
          if (node.type === 'IfStatement' && findMarkup(node.consequent).length) {
            variants[code(node.test)] = findMarkup(node.consequent).map(({ element, props }) => [element, props?.className]);
          }
          Object.values(node).forEach((value) => Array.isArray(value) ? value.forEach(findVariants) : findVariants(value));
        }
        findVariants(item.body || item.init);
        for (const statement of (item.body || item.init?.body)?.body || []) {
          if (statement.type === 'FunctionDeclaration') {
            wiring.push({ handler: statement.id.name, calls: [...new Set(callsIn(statement.body))] });
          }
          for (const entry of statement.declarations || []) {
            if (entry.init?.type !== 'CallExpression') continue;
            const hook = code(entry.init.callee);
            if (['useState', 'useReducer', 'useMemo', 'useRef'].includes(hook)) {
              wiring.push({ binding: code(entry.id), hook, initial: code(entry.init.arguments[0]) });
            } else if (entry.id.type === 'Identifier') {
              wiring.push({ binding: entry.id.name, calls: [...new Set(callsIn(entry.init))] });
            }
          }
        }
        components[`${file}:${name}`] = { name, file, dependencies: [...dependencies], classes: [...classes], variants, elements, wiring };
      }
    }
  }

  visitFile(resolve(root, 'src/main.jsx'));
  for (const component of ['src/App.jsx:App', 'src/WorkObserver.jsx:WorkObserver']) {
    if (!components[component]) throw new Error('Каталог интерфейса не содержит ' + component);
  }
  for (const file of ['src/ds-tokens.css', 'src/StreamDesign.css', 'src/WorkObserver.css']) {
    if (!styles.some(rule => rule.file === file)) throw new Error('Каталог стилей не содержит ' + file);
  }
  const revision = createHash('sha256');
  for (const [path, text] of sources) revision.update(fileName(path)).update('\0').update(text).update('\0');
  const topologyPath = resolve(root, '../core/ui_topology.json');
  watch(topologyPath);
  const topologyText = readFileSync(topologyPath, 'utf8');
  revision.update(fileName(topologyPath)).update(topologyText);
  const topology = JSON.parse(topologyText);
  const rustCommands = {};
  const rustDir = resolve(root, 'src-tauri/src');
  function indexRust(dir) {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = resolve(dir, entry.name);
      if (entry.isDirectory()) { indexRust(path); continue; }
      if (!entry.isFile() || extname(path) !== '.rs') continue;
      watch(path);
      const text = readFileSync(path, 'utf8');
      revision.update(fileName(path)).update('\0').update(text).update('\0');
      for (const match of text.matchAll(/#\[tauri::command(?:\([^)]*\))?\]\s*(?:pub(?:\(crate\))?\s+)?(?:async\s+)?fn\s+(\w+)/gu)) {
        rustCommands[match[1]] = { file: fileName(path), line: text.slice(0, match.index).split('\n').length };
      }
    }
  }
  indexRust(rustDir);
  for (const form of topology.forms) {
    if (!rustCommands[form.command]) throw new Error('Неизвестная команда формы: ' + form.command);
  }
  return { rustCommands, revision: revision.digest('hex').slice(0, 16), components, styles };
}

function canRead(path) {
  try { readFileSync(path); return true; } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'EISDIR') return false;
    throw error;
  }
}

export default function streamUiCatalog() {
  let root;
  return {
    name: 'streamxr-ui-catalog',
    configResolved(config) { root = config.root; },
    resolveId(id) { if (id === virtualId) return `\0${id}`; },
    load(id) {
      if (id === `\0${virtualId}`) return `export default ${JSON.stringify(buildUiCatalog(root, (path) => this.addWatchFile(path)))}`;
    },
  };
}
