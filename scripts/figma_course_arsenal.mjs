// Project the local course and the existing assessments into read-only views for StreamXR.
import { readFileSync, writeFileSync, renameSync, unlinkSync, existsSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { randomUUID } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { summarizeFigmaCourse } from '../frontend/src/figmaCourseArsenal.js';

function readJson(path, fallback) {
  try { return JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/u, '')); }
  catch (error) { if (error.code === 'ENOENT') return fallback; throw error; }
}

function publish(path, content) {
  const temporary = path + '.' + randomUUID() + '.tmp';
  try { writeFileSync(temporary, content, { flag: 'wx' }); renameSync(temporary, path); }
  finally { if (existsSync(temporary)) unlinkSync(temporary); }
}

function markdown(report) {
  const { overall, topics, abilities, updatedAt, course } = report;
  const lines = ['# Обучение Figma и Арсенал', '', 'Срез на ' + updatedAt,
    'Целевой профиль Middle. Текущий уровень СТРИМа — ' + overall.label + '.',
    'Практика подтверждена по ' + overall.confirmed + ' из ' + overall.total + ' компетенций.',
    'Материалов с конспектом — ' + topics.length + '. Файлов Community обнаружено — ' + course.discovered + '.',
    'Сдано практических экзаменов курса — ' + course.mastered + '.', '', '## Компетенции'];
  for (const a of abilities) {
    lines.push('', a.id + ' · ' + a.title + ' — ' + (a.confirmed ? a.level : 'ожидает практической проверки'),
      'Материалов в курсе — ' + a.research + '. Критерий Арсенала — ' + a.practiceCriterion);
    if (a.proof) lines.push('Подтверждение — ' + a.proof.artifact);
  }
  if (topics.length) lines.push('', '## Последние учебные записи', ...topics.slice(0, 10).map(n =>
    '- ' + n.skill + ' · ' + (n.abilityIds.join(', ') || 'требуется классификация') + ' · ' + n.source));
  return lines.join('\n') + '\n';
}

const profile = process.argv[2];
if (!profile) throw new Error('Укажите каталог профиля StreamXR.');
const root = resolve(profile, 'stream-core');
if (!existsSync(join(root, 'agents.json'))) throw new Error('В профиле отсутствует реестр агентов StreamXR.');
const knowledge = join(root, 'knowledge', 'learning');
const folder = join(root, 'learning', 'figma-community');
const records = readJson(join(knowledge, 'arsenal-assessments.json'), []);
if (!Array.isArray(records)) throw new Error('Неверный формат реестра оценок Арсенала.');
const status = readJson(join(folder, 'status.json'), null);
if (!status?.counts) throw new Error('Нет сохранённого статуса обучения.');
const db = new DatabaseSync(join(folder, 'catalog.sqlite3'), { readOnly: true });
let notes;
try {
  db.exec('PRAGMA busy_timeout=3000');
  notes = db.prepare('SELECT n.source,s.title,n.skill,n.direction,n.exercise,n.criterion,n.created_at AS learnedAt FROM notes n JOIN sources s ON n.source=s.url ORDER BY n.created_at DESC,n.source').all();
} finally { db.close(); }
const report = summarizeFigmaCourse(notes, records);
report.updatedAt = new Date().toISOString();
report.course = { discovered: status.counts.discovered, mastered: status.counts.mastered,
  lastEvent: status.lastEvent, current: status.current, state: status.state, updatedAt: status.updatedAt, file: status.figmaFileUrl };
publish(join(folder, 'arsenal-progress.json'), JSON.stringify(report, null, 2));
publish(join(knowledge, 'figma-course.md'), markdown(report));
// Keep the in-app view compact even when the catalogue grows to thousands of items.
publish(join(knowledge, 'figma-course.json'), JSON.stringify({ ...report, totalTopics: notes.length, topics: report.topics.slice(0, 8) }));
