
import { ARSENAL_VERSION, abilities, evidenceFields } from './arsenalCatalog.js';

export const LEVELS = ['Основа', 'Junior', 'Middle', 'Senior', 'Lead / Expert'];
export const LEVEL_MEANING = ['Доказательства пока собираются', 'Выполняет по образцу под ревью',
  'Работает самостоятельно в готовой системе', 'Ведёт задачу от решения до приёмки',
  'Задаёт стандарт и подтверждает его применение'];

const CORE = ['A1', 'A3', 'A4', 'A5', 'B1', 'B2', 'B6', 'N3'];
const INDUSTRIAL_CORE = ['D1', 'E1', 'E4', 'F1', 'F2', 'N2'];
const GROUPS = ['A', 'B', 'C', 'D', 'E', 'F', 'N', 'G', 'H'];
export const PROFILES = [
  { id: 'middle', label: 'Middle', targets: ['22222', '222222', '221', '111', '1111', '111', '111', '22', '22'] },
  { id: 'senior-dashboard', label: 'Senior · дашборды', targets: ['33333', '333223', '332', '111', '1111', '222', '222', '22', '32'] },
  { id: 'senior-plant', label: 'Senior · НПЗ и ЦДС', targets: ['32333', '333232', '332', '333', '3333', '332', '233', '22', '32'], industrial: true },
  { id: 'lead', label: 'Lead / Expert', targets: ['43444', '444334', '444', '333', '4344', '444', '444', '33', '33'] },
];

function targetFor(profile, id) {
  return Number(profile.targets[GROUPS.indexOf(id[0])]?.[Number(id.slice(1)) - 1] || 0);
}

export function evidenceFor(ability, records) {
  return records.filter((record) => record?.abilityId === ability.id
    && record.arsenalVersion === ARSENAL_VERSION && record.criterion === ability.check
    && record.outcome === 'passed' && Number.isInteger(record.level) && record.level >= 1 && record.level <= 4
    && evidenceFields.every((field) => typeof record[field] === 'string' && record[field].trim()))
    .sort((a, b) => b.level - a.level || b.verifiedAt.localeCompare(a.verifiedAt));
}

export function describeScope(profileId, records, agentId) {
  const profile = PROFILES.find((item) => item.id === profileId) || PROFILES[0];
  const items = abilities.filter((ability) => ability.scope === 'active' || (ability.id === 'N2' && profile.industrial))
    .filter((ability) => !agentId || ability.role === agentId).map((ability) => {
      const row = evidenceFor(ability, records).find((record) => !agentId || record.agentId === agentId);
      return { ...ability, target: targetFor(profile, ability.id), level: row?.level || 0, proof: row };
    });
  const principal = new Set(profile.industrial ? [...CORE, ...INDUSTRIAL_CORE] : CORE);
  const required = agentId ? items : items.filter((item) => principal.has(item.id));
  const assessed = items.filter((item) => item.level > 0).length;
  const level = required.length > 0 ? Math.min(...required.map((item) => item.level)) : null;
  const total = items.reduce((sum, item) => sum + item.target, 0);
  const observed = items.reduce((sum, item) => sum + Math.min(item.target, item.level), 0);
  const coverage = total ? Math.floor(observed / total * 100) : null;
  const gaps = items.filter((item) => item.target - item.level >= 2).length;
  const verdict = !total ? '' : coverage < 60 ? 'Фундамент' : gaps || coverage < 80
    ? 'В развитии' : coverage < 95 ? 'Почти готов' : 'Подтверждён';
  const next = required.filter((item) => item.level < item.target)
    .sort((a, b) => (b.target - b.level) - (a.target - a.level)).at(0);
  return { items, assessed, required, level, coverage, gaps, verdict, next };
}

export function reviewStats(attempts) {
  return attempts.reduce((out, row) => ({
    correct: out.correct + row.replies, total: out.total + row.total,
    rounds: out.rounds + 1,
  }), { correct: 0, total: 0, rounds: 0 });
}
