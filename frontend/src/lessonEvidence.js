export function selectLessonEvidence(report, id) {
  if (!Array.isArray(report?.lessons)) throw new Error('Журнал учебных работ недоступен.');
  if (typeof id !== 'string' || !id.trim()) throw new Error('Укажите ID учебной попытки.');

  const matches = report.lessons.filter(lesson => lesson?.id === id.trim());
  if (!matches.length) throw new Error('Учебная попытка с этим ID не найдена.');
  if (matches.length > 1) throw new Error('В журнале несколько работ с этим ID.');

  const [lesson] = matches;
  const frames = Array.isArray(lesson.frames) ? lesson.frames.filter(frame => frame != null).map(frame => ({
    stage: frame.stage,
    width: frame.width,
    height: frame.height,
    layoutMode: frame.layoutMode,
    padding: frame.padding,
    spacing: frame.spacing,
  })) : [];
  return {
    id: lesson.id,
    fileKey: lesson.fileKey ?? null,
    nodeId: lesson.nodeId ?? null,
    verifiedNode: lesson.verifiedNode === true,
    state: lesson.state,
    revision: lesson.revision,
    reviewStatus: lesson.review?.status ?? null,
    frames,
  };
}
