#!/usr/bin/env node
'use strict';
const { spawn } = require('child_process');
const TARGET = require('path').resolve(__dirname, '..', 'streamxr_mcp_server.js');
const child = spawn(process.execPath, [TARGET], { stdio: 'inherit', windowsHide: true });
child.on('error', (e) => { console.error('[streamxr-mcp] ' + String(e)); process.exit(1); });
child.on('exit', (code, signal) => process.exit(code === null ? (signal ? 1 : 0) : code));
for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
  try { process.on(sig, () => { try { child.kill(sig); } catch {} }); } catch {}
}
