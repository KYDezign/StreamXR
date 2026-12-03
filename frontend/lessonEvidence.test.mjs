import test from 'node:test';
import assert from 'node:assert/strict';
import { selectLessonEvidence } from './src/lessonEvidence.js';
import { mentionsFigmaEditor } from './src/pipeline.js';

test('keeps the two measured frames and independent verdict for exactly one attempt', () => {
  const frames = [{ stage: 'initial', width: 320, height: 400 }, { stage: 'resized', width: 1024, height: 400 }];
  const card = { id: 'sample', fileKey: 'training', nodeId: '12:7', frames, verifiedNode: true, review: { status: 'passed' } };
  const result = selectLessonEvidence({ lessons: [card] }, 'sample');
  assert.deepEqual(result.frames.map(({ stage, width, height }) => ({ stage, width, height })), frames);
  assert.equal(result.nodeId, '12:7');
  assert.equal(result.reviewStatus, 'passed');
  assert.equal(result.verifiedNode, true);
  assert.equal(selectLessonEvidence({ lessons: [{ ...card, verifiedNode: 'false', review: null }] }, 'sample').verifiedNode, false);
});
test('distinguishes unavailable reports, invalid IDs, missing attempts and ambiguous IDs', () => {
  assert.throws(() => selectLessonEvidence(null, 'sample'), /недоступен/);
  assert.throws(() => selectLessonEvidence({ lessons: [] }, '  '), /Укажите ID/);
  assert.throws(() => selectLessonEvidence({ lessons: [] }, 'absent'), /не найдена/);
  assert.throws(() => selectLessonEvidence({ lessons: [{ id: 'same' }, { id: 'same' }] }, 'same'), /несколько/);
});

test('source filenames do not open an editor during a repository task', () => {
  assert.equal(mentionsFigmaEditor('Исправь FigmaCourseProgress.jsx и learning/figma-course-input.json'), false);
  assert.equal(mentionsFigmaEditor('Исправь FigmaCourseProgress.jsx и сверь экран в Фигме'), true);
  assert.equal(mentionsFigmaEditor('Прочитай https://www.figma.com/design/key/Page'), true);
});
