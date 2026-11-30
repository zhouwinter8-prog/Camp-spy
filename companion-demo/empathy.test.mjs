import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath } from 'node:url';
import { createEmpathyLibrary, retrievalTerms } from './empathy.mjs';

test('Chinese lexical bridge handles longer negative phrases first and strips query syntax', () => {
  const terms = retrievalTerms('今天不开心，同学不带我一起玩');
  assert.ok(terms.includes('sad')); assert.ok(!terms.includes('joyful')); assert.ok(!terms.includes('happy'));
  assert.ok(retrievalTerms('" OR * NOT (DROP TABLE)').every(x => /^[a-z]+$/.test(x)));
});
test('missing dataset gracefully reports unavailable and leaves prompts unchanged', () => {
  const library = createEmpathyLibrary(new URL('./datasets/missing-dataset/', import.meta.url));
  assert.equal(library.status().available, false); assert.deepEqual(library.search('我很难过'), []); assert.equal(library.prompt([]), ''); library.close();
});
const library = createEmpathyLibrary();
test('configured official train examples are retrieved, bounded, deduplicated and attributed', { skip: !library.status().available }, () => {
  try {
    assert.equal(library.status().emotions, 32); assert.equal(library.status().weightTraining, false);
    const examples = library.search('我很孤独，同学没有带我一起玩', 3);
    assert.ok(examples.length > 0 && examples.length <= 3);
    assert.equal(new Set(examples.map(e => e.conv_id)).size, examples.length);
    assert.ok(examples.every(e => e.split === 'train' && e.turn === 2 && !e.user.includes('_comma_')));
    assert.ok(library.prompt(examples).includes('不是用户经历')); assert.ok(library.prompt(examples).includes('EmpatheticDialogues/train'));
    assert.deepEqual(library.search('量子位纠缠叠加矩阵'), []);
    assert.doesNotThrow(() => library.search('" OR * NOT (DROP TABLE)', 2));
    const manifest = JSON.parse(readFileSync(new URL('./datasets/empatheticdialogues/manifest.json', import.meta.url)));
    assert.equal(manifest.split_overlap, 0);
    assert.equal(Object.values(manifest.splits).reduce((s, x) => s + x.conversations, 0), 24850);
    const db = new DatabaseSync(fileURLToPath(new URL('./datasets/empatheticdialogues/examples.sqlite', import.meta.url)), { readOnly: true });
    try { assert.equal(db.prepare('SELECT DISTINCT split FROM examples').all().length, 1); assert.equal(db.prepare('SELECT COUNT(*) AS n FROM examples').get().n, manifest.runtime_examples); } finally { db.close(); }
  } finally { library.close(); }
});
