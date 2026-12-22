// Список работ общий с Python. Роль ограничивает предмет шага, права остаются у ядра.
import directory from '../../ontology/roy_team.json' with { type: 'json' };
import commands from '../../ontology/commands.json' with { type: 'json' };

import {profileId as agentId, reviewerFor} from './royResponsibilities.js';
const known = new Set(Object.keys(directory.roles).map(agentId));

// Как в semantics.binding, Figma объявляет свои источники отдельно от commands.json.
const figmaRead = new Set(['figma_tree','figma_components','figma_token_snapshot','figma_shot','figma_session']);

export function readSources(names) {
  if (!Array.isArray(names) || !names.length || new Set(names).size !== names.length ||
      names.some(name => {
        if (typeof name !== 'string') return true;
        if (!Object.hasOwn(commands, name)) return !figmaRead.has(name);
        const command = commands[name];
        return command.write !== false || !command.capability;
      })) throw Error('Для этого шага не подтверждены инструменты чтения.');
  return Object.freeze([...names]);
}

export function workTypes() {
  return Object.keys(directory.work_types);
}

export function teamCatalog() {
  return Object.entries(directory.work_types).map(([id, work]) =>
    id + ' · ' + work.subject + ' → ' + work.deliverable
  ).join('\n');
}

function enabledIds(agents) {
  if (!Array.isArray(agents)) throw new Error('Нет реестра профилей СТРИМа.');
  const enabled = new Set();
  const seen = new Set();
  for (const agent of agents) {
    if (!known.has(agent?.id)) continue;
    if (seen.has(agent.id)) throw new Error('В реестре повторяется идентификатор профиля Роя.');
    seen.add(agent.id);
    if (agent.enabled === true) enabled.add(agent.id);
  }
  return enabled;
}

export function selectTeam(workType, agents, fixed) {
  if (directory.schema !== 1 || typeof workType !== 'string' || !Object.hasOwn(directory.work_types, workType)) {
    throw new Error('Неизвестный тип работы Роя.');
  }
  const enabled = enabledIds(agents);
  const work = directory.work_types[workType];
  let foundExecutor = false;
  for (const key of work.roles) {
    const executor = agentId(key);
    if (!enabled.has(executor) || (fixed && fixed.executor!==executor)) continue;
    const profile = directory.roles[key];
    const competence = [profile, ...(profile.specialties ?? [])].find(item => item.skill === work.skill);
    if (!competence) continue;
    foundExecutor = true;
    const candidates = [competence.reviewer, ...work.other_reviewers]
      .map(agentId).filter(id => enabled.has(id) && (!fixed || fixed.reviewer===id));
    const reviewer = reviewerFor(executor,candidates);
    if (reviewer) return { executor, reviewer, workType, skill: work.skill };
  }
  throw new Error(foundExecutor
    ? 'Нет отдельного включённого проверяющего для этого шага.'
    : 'Нет включённого специалиста с необходимой компетенцией.');
}
