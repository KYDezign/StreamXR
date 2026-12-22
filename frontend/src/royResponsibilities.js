// The same immutable profile partition is used by project chat, the MCP bridge and Roy's journal.
// No role can declare grants, tools or a provider here.
import directory from '../../ontology/roy_team.json' with {type:'json'};

const ids = ['coordinator','analyst','engineer','expert'];
const invalid = () => Error('Нарушена связь ролей и профилей Роя.');
export const profileId = key => key === 'roy' ? key : 'roy-' + key;
const keyOf = id => id === 'roy' ? id : typeof id === 'string' && id.startsWith('roy-') ? id.slice(4) : '';

export function indexResponsibilities(source) {
  const groups = source?.responsibilities;
  if (!groups || !source.roles || Object.keys(groups).length !== ids.length) throw invalid();
  const byProfile = new Map(), byRole = new Map();
  for (const id of ids) {
    const group = groups[id];
    if (!group || typeof group.title !== 'string' || !group.title.trim() ||
        typeof group.mission !== 'string' || !group.mission.trim() ||
        !Array.isArray(group.profiles) || !group.profiles.length) throw invalid();
    const profiles = group.profiles.map(key=>{
      if (typeof key !== 'string' || !Object.hasOwn(source.roles,key) ||
          byProfile.has(profileId(key)) || (key==='roy') !== (id==='coordinator')) throw invalid();
      const entry = Object.freeze({id:profileId(key), title:source.roles[key].title, role:id});
      byProfile.set(entry.id,entry);
      return entry;
    });
    byRole.set(id,Object.freeze({id,title:group.title,mission:group.mission,profiles:Object.freeze(profiles)}));
  }
  if (byProfile.size!==Object.keys(source.roles).length) throw invalid();
  return Object.freeze({
    groups:Object.freeze([...byRole.values()]),
    get:id=>byRole.get(id),
    profile:id=>byProfile.get(id),
  });
}

export const team = indexResponsibilities(directory);
export function assignmentLabel(id) {
  const profile = team.profile(id);
  if (!profile) throw invalid();
  const name = team.get(profile.role).title;
  return name===profile.title ? name : name+' · '+profile.title;
}

// A scene stage can use the coordinator profile to perform research.
// The responsibility of the running stage takes precedence over that profile's default.
export function stageGroup({responsibility,role,stage}) {
  const profile = team.profile(keyOf(role) ? role : profileId(role));
  return team.get(responsibility) || team.get(directory.scene_contracts?.find(c=>c.stages.includes(stage))?.responsibility)
    || team.get(profile?.role) || team.get(role);
}

export function stageLabel({responsibility,role,stage}) {
  const id = keyOf(role) ? role : profileId(role);
  const profile = team.profile(id);
  const current = stageGroup({responsibility,role,stage});
  if (current && current.id!==profile?.role) return current.title;
  if (profile) return assignmentLabel(id);
  return role==='researcher' ? 'Исследователь' : team.get(role)?.title || '';
}

export function reviewerFor(executor, candidates) {
  const owner = team.profile(executor);
  if (!owner || candidates.some(id=>!team.profile(id))) throw invalid();
  const alternatives = candidates.filter(id=>id!==executor);
  return alternatives.find(id=>team.profile(id).role!==owner.role) ?? alternatives[0];
}

// Only include the duties actually assigned. Profile IDs come from validated contracts.
export function dutiesFor(agents) {
  const used = new Set(agents);
  return team.groups.flatMap(group=>{
    const ids = group.profiles.filter(p=>used.has(p.id)).map(p=>p.id);
    return ids.length ? [group.title+' ('+ids.join(', ')+') — '+group.mission] : [];
  });
}
