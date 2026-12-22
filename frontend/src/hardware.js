// hardware.js — что за компьютер: процессор, память, видеокарта, диск.
// Основной источник — Rust-команда sxl_sysinfo (PowerShell: CIM + nvidia-smi).
// Если её нет, берём то, что даёт окно: ядра, память (округлённо), имя видеокарты через WebGL.
import { invoke } from '@tauri-apps/api/core';

const KEY = 'streamxr.hw';
const arr = (x) => (x == null ? [] : Array.isArray(x) ? x : [x]);
const GB = 1024 * 1024 * 1024;

function webglGpu() {
  try {
    const c = document.createElement('canvas');
    const gl = c.getContext('webgl') || c.getContext('experimental-webgl');
    const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
    return ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : '';
  } catch (e) { return ''; }
}

export function cachedHardware() {
  try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { return null; }
}

export function hardwareLine() {
  const h = cachedHardware();
  if (!h) return '';
  return 'КОМПЬЮТЕР ПОЛЬЗОВАТЕЛЯ: ' + [
    h.cpu && h.cpu + (h.cores ? ' (' + h.cores + ' ядер)' : ''),
    h.ramGb && 'ОЗУ ' + h.ramGb + ' ГБ',
    h.gpu && 'GPU ' + h.gpu + (h.vramGb ? ' ' + h.vramGb + ' ГБ видеопамяти' : ''),
  ].filter(Boolean).join(', ') + '. Не предлагай решений, которые на таком железе не потянет.';
}

export async function detectHardware() {
  const hw = {
    source: 'window', at: Date.now(), cpu: '', cores: navigator.hardwareConcurrency || 0, threads: navigator.hardwareConcurrency || 0,
    ramGb: navigator.deviceMemory || 0, freeRamGb: 0, gpu: webglGpu(), vendor: '', vramGb: 0, vramKnown: false,
    os: navigator.platform || '', modelsDrive: 'C', freeDiskGb: 0, disks: [], notes: [],
  };
  try {
    const raw = await invoke('sxl_sysinfo');
    const j = JSON.parse(String(raw).replace(/^\uFEFF/, ''));
    hw.source = 'system';
    hw.cpu = j.cpu || hw.cpu;
    hw.cores = j.cores || hw.cores;
    hw.threads = j.threads || hw.threads;
    hw.os = j.os || hw.os;
    hw.ramGb = j.ramKb ? Math.round((j.ramKb * 1024) / GB) : hw.ramGb;
    hw.freeRamGb = j.freeRamKb ? Math.round(((j.freeRamKb * 1024) / GB) * 10) / 10 : 0;
    // NVIDIA: nvidia-smi даёт точную видеопамять. Для AMD и Intel AdapterRAM врёт (потолок 4 ГБ), поэтому не верим ему.
    const nv = String(j.nvsmi || '').split(';').map((l) => l.split(',').map((x) => x.trim())).filter((p) => p.length >= 2 && Number(p[1]) > 0);
    if (nv.length) {
      const best = nv.sort((a, b) => Number(b[1]) - Number(a[1]))[0];
      hw.gpu = best[0];
      hw.vendor = 'nvidia';
      hw.vramGb = Math.round((Number(best[1]) / 1024) * 10) / 10;
      hw.vramKnown = true;
    } else {
      const g = arr(j.gpus).filter((x) => x && x.name && !/basic|remote|virtual|parsec/i.test(x.name));
      const pick = g.find((x) => /nvidia|radeon|amd|arc/i.test(x.name)) || g[0];
      if (pick) {
        hw.gpu = pick.name;
        hw.vendor = /nvidia/i.test(pick.name) ? 'nvidia' : /amd|radeon/i.test(pick.name) ? 'amd' : /intel/i.test(pick.name) ? 'intel' : '';
        hw.notes.push('Объём видеопамяти этой карты точно не определён (нет nvidia-smi). Подбор моделей идёт по оперативной памяти.');
      }
    }
    hw.disks = arr(j.disks).map((d) => ({ name: String(d.name), freeGb: Math.round(d.free / GB) }));
    const drive = j.models ? String(j.models).slice(0, 1).toUpperCase() : 'C';
    hw.modelsDrive = drive;
    const d = hw.disks.find((x) => x.name.toUpperCase() === drive) || hw.disks.find((x) => x.name.toUpperCase() === 'C');
    hw.freeDiskGb = d ? d.freeGb : 0;
  } catch (e) {
    hw.notes.push('Системные сведения недоступны (' + String(e).slice(0, 120) + '). Показано то, что видит окно: память округлена, видеопамять неизвестна.');
  }
  try { localStorage.setItem(KEY, JSON.stringify(hw)); } catch (e) { void e; }
  return hw;
}
