import { abilities } from './arsenalCatalog.js';
import { evidenceFor } from './maturity.js';

export const STREAM = 'stream:all';
export const FIGMA_LEARNER = 'course:figma';
const DAY = 86400000;
const isoDay = value => new Date(value).toISOString().slice(0, 10);
const ms = value => typeof value === 'number' ? value : Date.parse(value);

export function learningPeriod(days, clock = Date.now()) {
  const end = Date.parse(isoDay(clock) + 'T00:00:00Z');
  return Array.from({length:days}, (_,i) => isoDay(end-(days-1-i)*DAY));
}

function emptySeries(dates) {
  return dates.map(date => ({ date, firstVerified:0, reconfirmed:0, revisionRequested:0, correct:0, incorrect:0 }));
}

function proofCatalog(records, selected, dates) {
  const daily = emptySeries(dates);
  const indexed = new Map(daily.map(day => [day.date,day]));
  const skills = [];
  const tools = new Map();
  const firstToolDate = new Map();
  for (const ability of abilities) {
    const rows = evidenceFor(ability,records)
      .filter(row => (selected === STREAM || row.agentId === selected) && Number.isFinite(ms(row.verifiedAt)))
      .sort((a,b) => ms(a.verifiedAt)-ms(b.verifiedAt));
    const seen = new Set();
    let skill;
    for (const row of rows) {
      const key = JSON.stringify([row.agentId || '',row.projectId,row.inputRevision,row.artifact,row.level,row.verifiedAt]);
      if (seen.has(key)) continue;
      const isFirst = seen.size === 0;
      seen.add(key);
      if (row.toolVersion && (!firstToolDate.has(row.toolVersion) || ms(row.verifiedAt) < ms(firstToolDate.get(row.toolVersion)))) firstToolDate.set(row.toolVersion,row.verifiedAt);
      const day = indexed.get(isoDay(ms(row.verifiedAt)));
      if (!day) continue;
      const kind = isFirst ? 'firstVerified' : 'reconfirmed';
      day[kind]++;
      if (!skill) skill = {id:ability.id,title:ability.title,firstVerified:0,reconfirmed:0,approved:0,tools:[],latestProof:{}};
      skill[kind]++;
      skill.approved++;
      if (row.toolVersion) {
        tools.set(row.toolVersion,(tools.get(row.toolVersion) || 0)+1);
        const tool = skill.tools.find(item => item.title === row.toolVersion);
        if (tool) tool.count++;
        else skill.tools.push({id:row.toolVersion,title:row.toolVersion,count:1});
      }
      skill.latestProof = { verifiedAt:row.verifiedAt, artifact:row.artifact, observation:row.observation };
    }
    if (skill) skills.push(skill);
  }
  return {daily, skills, tools:[...tools].map(([id,count])=>({id,title:id,count,firstVerifiedAt:firstToolDate.get(id)}))};
}

export function makeTrends({ activity, records = [], control, scope, days, clock = Date.now() }) {
  const dates = learningPeriod(days,clock);
  const window = activity?.windows?.[String(days)];
  const actors = window?.actors || [];
  const course = scope === STREAM ? window :
    actors.find(actor => actor.id === scope) ?? (scope === FIGMA_LEARNER && actors.length === 0 ? window : null);
  const selectedCourse = course && scope !== STREAM && actors.length === 1 && actors[0].id === scope
    ? {...window, ...course} : course;
  const daily = emptySeries(dates);
  const byDay = new Map(daily.map(day => [day.date,day]));
  const skills = selectedCourse?.techniques?.map(skill => ({...skill,source:'figma'})) || [];
  for (const entry of selectedCourse?.daily || []) {
    const day = byDay.get(entry.date);
    if (day) for (const key of ['firstVerified','reconfirmed','revisionRequested']) day[key] += entry[key] || 0;
  }
  const arsenal = proofCatalog(records,scope,dates);
  for (const [i,day] of arsenal.daily.entries()) {
    daily[i].firstVerified += day.firstVerified;
    daily[i].reconfirmed += day.reconfirmed;
  }
  for (const skill of arsenal.skills) skills.push({...skill,source:'arsenal'});
  const theorySubjects = [];
  const seenRounds = new Set();
  for (const item of control?.items || []) {
    let correct = 0, total = 0, rounds = 0;
    for (const round of item.attempts || []) {
      if (scope !== STREAM && round.actor !== scope) continue;
      if (!Number.isFinite(round.at) || !Number.isInteger(round.replies) || !Number.isInteger(round.total)
          || round.total < 1 || round.replies < 0 || round.replies > round.total) continue;
      const key = JSON.stringify([item.id,round.actor || '',round.at]);
      if (seenRounds.has(key)) continue;
      seenRounds.add(key);
      const day = byDay.get(isoDay(round.at));
      if (!day) continue;
      day.correct += round.replies;
      day.incorrect += round.total-round.replies;
      correct += round.replies;
      total += round.total;
      rounds++;
    }
    if (rounds) theorySubjects.push({id:item.id,title:item.title,correct,total,rounds});
  }
  const totals = daily.reduce((sum,day) => {
    for (const key of Object.keys(sum)) sum[key] += day[key] || 0;
    return sum;
  }, {firstVerified:0,reconfirmed:0,revisionRequested:0,correct:0,incorrect:0});
  const tools = [...(selectedCourse?.tools || []),...arsenal.tools].filter(tool=>tool.count>0)
    .map(tool=>({...tool,isNew:Number.isFinite(ms(tool.firstVerifiedAt)) && byDay.has(isoDay(ms(tool.firstVerifiedAt)))}))
    .sort((a,b)=>b.count-a.count || a.title.localeCompare(b.title,'ru'));
  return {daily,totals,skills,theorySubjects,tools,
    unclassified:selectedCourse?.totals?.unclassifiedApproved ?? selectedCourse?.unclassifiedApproved ?? 0,
    observed:activity?.asOf};
}
