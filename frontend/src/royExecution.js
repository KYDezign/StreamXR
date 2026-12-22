// Назначение описывает ожидаемую работу. Доступ проверяет ядро при каждом вызове.
import directory from '../../ontology/roy_team.json' with { type: 'json' };
import { selectTeam, teamCatalog, workTypes, readSources } from './royTeam.js';

import {assignmentLabel} from './royResponsibilities.js';

export const MAX_WORK_STEPS = 8;

function profile(id) {
  const key = id === 'roy' ? id : id.slice('roy-'.length);
  return directory.roles[key];
}

export function executionStep(workType, agents, skills = [], fixed) {
  const team = selectTeam(workType, agents, fixed);
  const work = directory.work_types[workType];
  const executor = profile(team.executor);
  const reviewer = profile(team.reviewer);
  const contract = [executor, ...(executor.specialties ?? [])].find(item => item.skill === team.skill);
  if (!contract) throw new Error('В профиле отсутствует компетенция для выбранной работы.');
  if (!Array.isArray(skills)) throw new Error('Не удалось прочитать список навыков СТРИМа.');
  if (skills.some(row => row?.id === team.skill && row.enabled === false)) {
    throw new Error('Навык «' + team.skill + '» отключён. Этот шаг недоступен.');
  }

  // Доверяем только описаниям из поставляемого справочника. Из живых реестров
  // берутся идентификаторы и признаки доступности, без имён и текстов инструкций.
  const label = executor.title;
  const reviewLabel = reviewer.title;
  const evidence = work.evidence ?? contract.evidence;
  const tools = readSources(work.tools ?? contract.tools);
  const instruction = [
    'Назначение Роя · ' + team.workType + '. Исполнитель · ' + assignmentLabel(team.executor) + ' (' + team.executor + ').',
    'Предмет · ' + work.subject + ' (' + work.subject_type + '). Операции · ' + work.operations.join(', ') + '.',
    'Методика ' + team.skill + ' · ' + (work.instruction ?? contract.result) + '.',
    'Ожидаемый результат · ' + work.deliverable + ' (' + work.result_type + ').',
    'Источники для чтения при наличии доступа · ' + tools.join(', ') + '.',
    'Отдельная проверка · ' + assignmentLabel(team.reviewer) + ' (' + team.reviewer + '). Свидетельства · ' + evidence + '.',
    work.restriction,
    'Только согласованный шаг в выбранном проекте. Назначение не выдаёт прав. '
      + 'При отсутствии доступа остановись. Не подтверждай действие без свидетельств и не принимай собственную работу.',
  ].join('\n');
  return { ...team, instruction, label, reviewLabel, evidence, tools, deliverable:work.deliverable };
}

export function executionPlan(workType, agents, skills = []) {
  const {tools, deliverable, ...assignment} = executionStep(workType, agents, skills);
  return assignment;
}

export function executionSchema() {
  return {
    type: 'object',
    properties: {
      decision: { type: 'string', enum: ['cancel', 'unclear', 'previous', 'current'] },
      steps: {type:'array', maxItems:MAX_WORK_STEPS, items:{
        type:'object', additionalProperties:false, required:['work_type','depends_on'],
        properties:{
          work_type:{type:'string',enum:workTypes()},
          depends_on:{type:'array',maxItems:MAX_WORK_STEPS-1,
            items:{type:'integer',minimum:1,maximum:MAX_WORK_STEPS-1}},
        },
      }},
    },
    required: ['decision', 'steps'],
    additionalProperties: false,
  };
}

export function classificationGuide() {
  return [
    'После выбора decision выдели в steps только запрошенные типы работ work_type по предмету, операции и результату.',
    'Для current классифицируй текущее поручение. Для previous классифицируй ранее выбранное поручение '
      + 'с учётом уточнений владельца. Простая просьба — один шаг. Разные результаты — до '+MAX_WORK_STEPS
      + ' шагов без повторения типов. Объединяй объекты одного типа. Не расширяй цель и соблюдай запреты.',
    'depends_on — номера только необходимых предыдущих шагов с единицы. Для первого и независимых шагов [].',
    'Смысл результата важнее названий программ и совпадений слов. Отличай описание будущей работы '
      + 'от её исполнения, осмотр от изменения, подготовку от приёмки.',
    'При неоднозначности или нехватке шагов выбери unclear. Для cancel и unclear верни пустой список steps.',
    'Не выбирай исполнителя, проверяющего или права. Допустимые типы работ и результаты',
    teamCatalog(),
  ].join('\n');
}
