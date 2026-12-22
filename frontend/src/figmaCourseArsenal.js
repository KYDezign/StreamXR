import rules from '../../streamxr/runtime/figma_course_rules.json' with { type: 'json' };
import { ARSENAL_VERSION } from './arsenalCatalog.js';
import { describeScope, LEVELS } from './maturity.js';

// A topic may span several rubric entries. Unmatched topics remain in the catalogue for review.
const courseTopics = rules.map(({ id, pattern }) => [id, new RegExp(pattern, 'iu')]);

export function summarizeFigmaCourse(notes, records, profileId = 'middle') {
  const scope = describeScope(profileId, records);
  const topics = notes.map(note => {
    const description = [note.skill, note.direction, note.title].filter(Boolean).join(' ');
    return { ...note, abilityIds: courseTopics.filter(([, pattern]) => pattern.test(description)).map(([id]) => id) };
  });
  const abilities = courseTopics.map(([id]) => {
    const item = scope.items.find(entry => entry.id === id);
    return { id, title: item.title, level: LEVELS[item.level], confirmed: Boolean(item.proof),
      target: LEVELS[item.target], practiceCriterion: item.check, agent: item.role,
      proof: item.proof ? { artifact: item.proof.artifact, observation: item.proof.observation,
        verifiedAt: item.proof.verifiedAt, agentId: item.proof.agentId || null } : null,
      research: topics.filter(note => note.abilityIds.includes(id)).length };
  });
  return { version: ARSENAL_VERSION, profileId,
    overall: { label: LEVELS[scope.level], confirmed: scope.assessed, total: scope.items.length, coverage: scope.coverage },
    abilities, topics, unclassified: topics.filter(note => !note.abilityIds.length).length };
}
