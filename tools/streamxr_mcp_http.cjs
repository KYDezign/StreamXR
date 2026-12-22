// StreamXR · MCP-мост на 8766 (8765 остаётся за нативным мостом Figma).
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { spawn } = require('child_process');
const PORT = Number(process.env.SX_MCP_PORT || 8766);
const STDIO = path.join(__dirname, 'streamxr_mcp_server.js');
const installedProfile = process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs', 'StreamXR', 'data', 'profile');
const PROFILE = process.env.STREAMXR_DATA_DIR
  || (installedProfile && fs.existsSync(path.join(installedProfile, 'stream-core')) ? installedProfile : path.join(process.env.APPDATA || '', 'com.streamxr.desktop'));
const LOG = path.join(PROFILE, 'stream-core', 'mcp', 'mcp_http.log');
const SESSION = crypto.randomBytes(12).toString('hex');
const ring = [];
let child = null, buf = '', seq = 0, tools = [], initResult = null, born = Date.now();
const waiters = new Map();
const sseSessions = new Map();

function log(s) {
 const line = new Date().toISOString() + ' ' + s;
 ring.push(line);
 if (ring.length > 400) ring.shift();
 try {
 if (!fs.existsSync(path.dirname(LOG))) fs.mkdirSync(path.dirname(LOG), { recursive: true });
 if (fs.existsSync(LOG) && fs.statSync(LOG).size > 400000) fs.writeFileSync(LOG, '');
 fs.appendFileSync(LOG, line + '\n');
 } catch {}
}
function write(m) { if (child && child.stdin.writable) child.stdin.write(JSON.stringify(m) + '\n'); }
function ask(method, params, timeout) {
 const id = 'h' + (++seq);
 return new Promise((resolve) => {
 if (!child || !child.stdin.writable) return resolve({ error: { code: -32000, message: 'мост не запущен' } });
 const timer = setTimeout(() => { waiters.delete(id); log('TIMEOUT ' + method); resolve({ error: { code: -32001, message: 'таймаут моста' } }); }, timeout || 180000);
 waiters.set(id, { resolve, timer });
 write({ jsonrpc: '2.0', id, method, params });
 });
}
function fallbackInit() {
 return { protocolVersion: '2024-11-05', capabilities: { tools: {} }, serverInfo: { name: 'streamxr', version: '1' } };
}
function start() {
 child = spawn(process.execPath, [STDIO], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
 buf = ''; born = Date.now();
 child.stdout.setEncoding('utf8');
 child.stdout.on('data', (d) => {
 buf += d; let i;
 while ((i = buf.indexOf('\n')) >= 0) {
 const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
 if (!line) continue;
 let m; try { m = JSON.parse(line); } catch { continue; }
 const w = waiters.get(m.id);
 if (w) { waiters.delete(m.id); clearTimeout(w.timer); w.resolve(m); }
 }
 });
 child.stderr.on('data', (d) => log('CHILD-ERR ' + String(d).trim().slice(0, 240)));
 child.on('exit', (c) => {
 log('CHILD-EXIT ' + c);
 for (const [, w] of waiters) { clearTimeout(w.timer); w.resolve({ error: { code: -32000, message: 'мост перезапущен' } }); }
 waiters.clear(); initResult = null; tools = []; setTimeout(start, 1500);
 });
 ask('initialize', { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'streamxr-http', version: '1' } }, 25000)
 .then((r) => {
 initResult = (r && r.result) || fallbackInit();
 write({ jsonrpc: '2.0', method: 'notifications/initialized' });
 return ask('tools/list', {}, 25000);
 })
 .then((r) => { tools = (r && r.result && r.result.tools) || []; log('CHILD-TOOLS ' + tools.length); })
 .catch((e) => log('CHILD-INIT-FAIL ' + String(e)));
}

async function handle(msg) {
 const batch = Array.isArray(msg) ? msg : [msg];
 const out = [];
 for (const m of batch) {
 if (!m || typeof m !== 'object') continue;
 if (m.method && m.method.startsWith('notifications/')) continue;
 if (m.method === 'initialize') { out.push({ jsonrpc: '2.0', id: m.id, result: initResult || fallbackInit() }); continue; }
 if (m.method === 'ping') { out.push({ jsonrpc: '2.0', id: m.id, result: {} }); continue; }
 if (m.method === 'tools/call' && tools.some(tool => tool.name === m.params?.name)) log('CALL ' + m.params.name);
 const watching = m.method === 'tools/call' && m.params?.name === 'sx_watch';
    const limit = Number(m.params?.arguments?.deadline_seconds ?? 900);
    const r = await ask(m.method, m.params, watching && Number.isInteger(limit) && limit > 0 && limit <= 86400 ? (limit + 10) * 1000 : undefined);
 out.push({ jsonrpc: '2.0', id: m.id, ...(r.error ? { error: r.error } : { result: r.result }) });
 if (m.method === 'tools/list' && r.result) tools = r.result.tools || tools;
 }
 return out;
}
function headers(res) {
 res.setHeader('Cache-Control', 'no-store');
 res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization, Mcp-Session-Id, Accept, Last-Event-ID, MCP-Protocol-Version');
 res.setHeader('Access-Control-Allow-Methods', 'POST, GET, DELETE, OPTIONS');
 res.setHeader('Access-Control-Expose-Headers', 'Mcp-Session-Id');
 if (res.authenticated) res.setHeader('Mcp-Session-Id', SESSION);
}
function sendJson(res, code, obj) {
 const body = JSON.stringify(obj); headers(res);
 res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': Buffer.byteLength(body) });
 res.end(body);
}
function sendSseInline(res, list) {
 headers(res);
 res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache, no-transform', Connection: 'keep-alive', 'X-Accel-Buffering': 'no' });
 for (const o of list) res.write('event: message\ndata: ' + JSON.stringify(o) + '\n\n');
 res.end();
}
function body(req) {
 return new Promise((resolve) => {
 let raw = '';
 req.on('data', (c) => { raw += c; if (raw.length > 8e6) req.destroy(); });
 req.on('end', () => resolve(raw));
 });
}

function createBridge(digest, port, dispatch = handle) {
 if (typeof digest !== 'string' || !/^[a-f0-9]{64}$/i.test(digest)) throw Error('Missing local MCP verifier');
 const expected = Buffer.from(digest, 'hex');
 return http.createServer(async (req, res) => {
 const localPort = req.socket.localPort;
 if (port && localPort !== port) { res.writeHead(403); return res.end(); }
 const host = String(req.headers.host || '').toLowerCase();
 const origin = req.headers.origin;
 const localHosts = [`127.0.0.1:${localPort}`, `localhost:${localPort}`];
 if (!localHosts.includes(host) || (origin && !localHosts.some(local => origin === 'http://' + local))) {
   res.writeHead(403);
   return res.end();
 }
 if (origin) {
   res.setHeader('Access-Control-Allow-Origin', origin);
   res.setHeader('Vary', 'Origin');
 }
 if (req.method === 'OPTIONS') { headers(res); res.writeHead(204); return res.end(); }

 // Authenticate every HTTP exchange before reading the body, opening an SSE
 // stream or returning any details. Session IDs are routing hints, not keys.
 const auth = /^Bearer ([0-9a-f]{64})$/i.exec(req.headers.authorization || '');
 if (!auth || !crypto.timingSafeEqual(expected, crypto.createHash('sha256').update(auth[1], 'ascii').digest())) {
   res.setHeader('WWW-Authenticate', 'Bearer realm="StreamXR"');
   return sendJson(res, 401, { error: 'Unauthorized' });
 }
 res.authenticated = true;
 let u;
 try { u = new URL(req.url, 'http://127.0.0.1'); }
 catch { return sendJson(res, 400, { error: 'Invalid request' }); }
 const accept = String(req.headers.accept || '');
 log('REQ ' + req.method);

 if (u.pathname === '/health') return sendJson(res, 200, { ok: Boolean(initResult), tools: tools.length, names: tools.map((t) => t.name), uptimeSec: Math.round((Date.now() - born) / 1000) });
 if (u.pathname === '/log') return sendJson(res, 200, { lines: ring.slice(-120) });

 const isMcp = u.pathname === '/mcp' || u.pathname === '/sse' || u.pathname === '/';

 if (isMcp && req.method === 'GET') {
 const sid = crypto.randomBytes(8).toString('hex');
 headers(res);
 res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache, no-transform', Connection: 'keep-alive', 'X-Accel-Buffering': 'no' });
 res.write(': streamxr mcp open\n\n');
 sseSessions.set(sid, res);
 res.write('event: endpoint\ndata: http://127.0.0.1:' + localPort + '/messages?sessionId=' + sid + '\n\n');
 log('SSE-OPEN');
 const ping = setInterval(() => { try { res.write(': ping\n\n'); } catch {} }, 15000);
 req.on('close', () => { clearInterval(ping); sseSessions.delete(sid); log('SSE-CLOSE'); });
 return;
 }

 if (req.method === 'POST' && (u.pathname === '/messages' || isMcp)) {
 const sid = u.searchParams.get('sessionId') || '';
 const stream = sseSessions.get(sid);
 if (u.pathname === '/messages' && !stream) return sendJson(res, 404, { error: 'Unknown SSE session' });
 const raw = await body(req);
 let msg; try { msg = JSON.parse(raw); } catch { log('BAD-JSON'); return sendJson(res, 400, { jsonrpc: '2.0', id: null, error: { code: -32700, message: 'bad json' } }); }
 if ((Array.isArray(msg) ? msg : [msg]).some(m => !m || typeof m.method !== 'string')) return sendJson(res, 400, {error: 'Invalid RPC method'});
 const out = await dispatch(msg);
 if (stream) {
 headers(res); res.writeHead(202); res.end();
 for (const o of out) { try { stream.write('event: message\ndata: ' + JSON.stringify(o) + '\n\n'); } catch {} }
 log('-> sse-push ' + out.length);
 return;
 }
 if (!out.length) { headers(res); res.writeHead(202); res.end(); return; }
 if (accept.includes('text/event-stream')) { sendSseInline(res, out); log('-> sse-inline'); return; }
 sendJson(res, 200, Array.isArray(msg) ? out : out[0]);
 log('-> json ' + out.length);
 return;
 }

 if (isMcp && req.method === 'DELETE') { headers(res); res.writeHead(200); return res.end(); }
 sendJson(res, 404, { error: 'используй /mcp' });
});
}

module.exports = { createBridge };
if (require.main === module) {
const verifier = process.env.STREAMXR_MCP_BEARER_SHA256;
delete process.env.STREAMXR_MCP_BEARER_SHA256;
delete process.env.STREAMXR_MCP_BEARER;
const server = createBridge(verifier, PORT);
start();
process.on('exit', () => { if (child) child.kill(); });
const desktopPid = Number(process.env.STREAMXR_DESKTOP_PID || 0);
if (Number.isInteger(desktopPid) && desktopPid > 0) {
 const monitor = setInterval(() => {
   try { process.kill(desktopPid, 0); } catch { process.exit(0); }
 }, 1500);
 monitor.unref();
}

const listen = () => server.listen(PORT, '127.0.0.1', () => log('LISTEN ' + PORT));
let bindRetries = 0;
server.on('error', error => {
 if (error.code === 'EADDRINUSE' && desktopPid > 0 && bindRetries++ < 6) {
   setTimeout(listen, 2000);
   return;
 }
 log('LISTEN-ERROR ' + error.code);
 process.exitCode = 1;
 if (child) child.kill();
 process.exit();
});
listen();
}
