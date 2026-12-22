const enc = new TextEncoder();
const dec = new TextDecoder('utf-8', { fatal:true });
const context = enc.encode('StreamXR/skill-exchange/1');
const iterations = 600000;
const b64 = bytes => Array.from(new Uint8Array(bytes), n => String.fromCharCode(n)).join('');
const encode = bytes => btoa(b64(bytes));
const decode = value => Uint8Array.from(atob(value), ch => ch.charCodeAt(0));
const digest = async data => [...new Uint8Array(await crypto.subtle.digest('SHA-256', data))].map(n=>n.toString(16).padStart(2,'0')).join('');

export function newDevice() {
  return crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},false,['sign','verify']);
}

export async function deviceFingerprint(key) {
  return digest(await crypto.subtle.exportKey('spki',key));
}

async function encryptionKey(passphrase, salt) {
  if (typeof passphrase !== 'string' || passphrase.length < 12 || passphrase.length > 256) throw Error('Нужна фраза от 12 до 256 символов.');
  const base = await crypto.subtle.importKey('raw',enc.encode(passphrase),'PBKDF2',false,['deriveKey']);
  return crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',iterations,salt},base,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);
}

function cleanRule(rule) {
  const {id,name,method,triggers} = rule || {};
  if (typeof id !== 'string' || !/^[\p{L}\p{N}_.-]{1,120}$/u.test(id) || typeof name !== 'string' || !name.trim() || name.length>160 ||
      typeof method !== 'string' || !method.trim() || method.length>16000 || !Array.isArray(triggers) || triggers.length>20 ||
      triggers.some(v => typeof v !== 'string' || !v.trim() || v.length>100)) throw Error('Неподдерживаемые поля правила.');
  return { id, name:name.trim(), method:method.trim(), triggers: [...new Set(triggers)] };
}

export async function packSkill(rule, keys, passphrase) {
  const bytes=enc.encode(JSON.stringify(cleanRule(rule)));
  const signature=await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},keys.privateKey,bytes);
  const envelope={rule:encode(bytes),key:encode(await crypto.subtle.exportKey('spki',keys.publicKey)),signature:encode(signature)};
  const salt=crypto.getRandomValues(new Uint8Array(16)), iv=crypto.getRandomValues(new Uint8Array(12));
  const key=await encryptionKey(passphrase,salt);
  const data=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:context},key,enc.encode(JSON.stringify(envelope)));
  return {format:'streamxr.skill.v1',salt:encode(salt),iv:encode(iv),data:encode(data)};
}

export async function unpackSkill(packet, passphrase) {
  if (packet?.format!=='streamxr.skill.v1' || typeof packet.data!=='string' || packet.data.length>160000 ||
      typeof packet.salt!=='string' || packet.salt.length!==24 || typeof packet.iv!=='string' || packet.iv.length!==16) throw Error('Формат или размер пакета не поддерживается.');
  const iv=decode(packet.iv),salt=decode(packet.salt);
  if (iv.length!==12 || salt.length!==16) throw Error('Повреждены параметры пакета.');
  const key=await encryptionKey(passphrase,salt);
  let envelope;
  try { envelope=JSON.parse(dec.decode(await crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:context},key,decode(packet.data)))); }
  catch { throw Error('Пакет повреждён или фраза не совпала.'); }
  const publicKey=await crypto.subtle.importKey('spki',decode(envelope.key),{name:'ECDSA',namedCurve:'P-256'},true,['verify']);
  const data=decode(envelope.rule);
  if (!await crypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},publicKey,decode(envelope.signature),data)) throw Error('Подпись устройства не подтверждена.');
  return { rule:cleanRule(JSON.parse(dec.decode(data))), fingerprint:await deviceFingerprint(publicKey), revision:await digest(data) };
}

let device;
export function localDevice() {
  if (!device) device = readDevice().catch(e => {device=null;throw e;});
  return device;
}
async function readDevice() {
  const generated=await newDevice();
  const db=await new Promise((resolve,reject)=>{
    const req=indexedDB.open('streamxr-skill-exchange',1);
    req.onupgradeneeded=()=>req.result.createObjectStore('identity');
    req.onsuccess=()=>resolve(req.result); req.onerror=()=>reject(req.error);
  });
  try {
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction('identity','readwrite'), table=tx.objectStore('identity');
      let pair; const req=table.get('device');
      req.onsuccess=()=>{ pair=req.result || generated; if(!req.result)table.add(pair,'device'); };
      tx.oncomplete=()=>resolve(pair); tx.onabort=()=>reject(tx.error || Error('Не удалось сохранить ключ устройства.'));
    });
  } finally {db.close();}
}