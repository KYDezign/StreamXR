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

test('reports the measured caption separately from its card at both widths', () => {
  const frame = (width, height, stage, children) => ({ kind: 'text_reflow', stage, width, height, children });
  const caption = (width, height) => ({ id: '14:31', type: 'TEXT', characters: 'Подпись', width, height });
  const frames = [
    frame(320, 152, 'initial', [caption(288, 120)]),
    frame(1024, 80, 'resized', [caption(992, 48)]),
    frame(320, 152, 'initial', []),
  ];
  const result = selectLessonEvidence({ lessons: [{ id: 'text', frames }] }, 'text');
  assert.deepEqual(result.frames.map(f => f.height), [152, 80, 152]);
  assert.deepEqual(result.frames.map(f => f.textLayers.map(t => [t.id, t.width, t.height])),
    [[['14:31', 288, 120]], [['14:31', 992, 48]], []]);
});

test('source filenames do not open an editor during a repository task', () => {
  assert.equal(mentionsFigmaEditor('Исправь FigmaCourseProgress.jsx и learning/figma-course-input.json'), false);
  assert.equal(mentionsFigmaEditor('Исправь FigmaCourseProgress.jsx и сверь экран в Фигме'), true);
  assert.equal(mentionsFigmaEditor('Прочитай https://www.figma.com/design/key/Page'), true);
});
