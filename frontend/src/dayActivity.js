export function localDay(clock) {
  const start = new Date(clock);
  start.setHours(0, 0, 0, 0);
  const end = new Date(start);
  end.setDate(end.getDate() + 1);
  return { start: +start, end: +end };
}

export function isToolReply(event) {
  return event.kind === 'work_call_finish' || event.editorReadback === true;
}

export function dayActivity(events, start, end) {
  const buckets = [];
  const hour = 3600000;
  for (let at = start; at < end; at += hour) buckets.push({ at, count: 0 });
  const tasks = new Set();
  let verified = 0, practices = 0, actions = 0;
  for (const event of events) {
    if (!(event.at >= start && event.at < end)) continue;
    if (event.kind === 'request' && event.task) tasks.add(event.task);
    if (event.kind === 'verification' && event.status === 'verified') verified++;
    if (event.kind === 'practice_verified') practices++;
    if (isToolReply(event)) {
      actions++;
      buckets[Math.floor((event.at-start)/hour)].count++;
    }
  }
  return { tasks: tasks.size, actions, verified, practices, buckets };
}
