import test from 'node:test';
import assert from 'node:assert/strict';
import { readCsv, decodeCsvFile, validateDataset } from './src/workspaceCsv.mjs';

test('reads BOM, CRLF, localized decimal commas, escaped quotes and multiline cells', () => {
  const raw = '\uFEFF\nГруппа;Стоимость;Описание\r\nА;12,50;"Это ""две""\r\nстроки"\r\nБ;0;=1+2\r\n';
  assert.deepEqual(readCsv(raw), {
    columns:['Группа','Стоимость','Описание'], rows:[['А','12,50','Это "две"\r\nстроки'],['Б','0','=1+2']], delimiter:';'
  });
});

test('retains significant empty cells and single column files', () => {
  assert.deepEqual(readCsv('x\n""\n\nend').rows, [[''],['end']]);
  assert.deepEqual(readCsv('a\tb\n\t\n1\t').rows, [['',''],['1','']]);
  assert.deepEqual(readCsv('"a,b";x\n1;2').columns, ['a,b','x']);
});

test('rejects broken rows, duplicate headers, malformed quotes and unsupported separators', () => {
  for (const text of ['x,X\n1,2','x,y\n1','x\n"a','x\nab"','x\n"a"x',',y\n1,2','x,y\n1,2,3']) {
    assert.throws(() => readCsv(text), Error);
  }
  assert.throws(() => readCsv('x', '|'));
  assert.throws(() => validateDataset({columns:['x'],rows:[[7]]}));
  assert.throws(() => readCsv('x\n' + 'A'.repeat(4097)));
});

test('Windows-1251 text can be decoded explicitly and invalid UTF-8 is rejected', async () => {
  const file = new Blob([Uint8Array.from([0xc8,0xec,0xff,10,0xc0])]);
  await assert.rejects(decodeCsvFile(file));
  assert.deepEqual(readCsv(await decodeCsvFile(file,'windows-1251')).columns,['Имя']);
});
