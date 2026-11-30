import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
const root = new URL('./datasets/psydial/', import.meta.url);
const manifest = JSON.parse(readFileSync(new URL('manifest.json', root), 'utf8'));
assert.equal(createHash('sha256').update(readFileSync(new URL('PsyDial-D4.json', root))).digest('hex'), manifest.sourceSHA256);
const ids = new Set(), groups = new Map(); let total = 0;
for (const split of ['train', 'valid', 'test']) {
  const rows = readFileSync(new URL(split + '.jsonl', root), 'utf8').trim().split('\n').map(line => JSON.parse(line));
  assert.equal(rows.length, manifest.splits[split]); total += rows.length;
  for (const row of rows) {
    assert.ok(!ids.has(row.id)); ids.add(row.id);
    if (groups.has(row.group)) assert.equal(groups.get(row.group), split);
    groups.set(row.group, split);
    assert.equal(row.messages.length % 2, 0);
    row.messages.forEach((m, i) => { assert.equal(m.role, i % 2 ? 'assistant' : 'user'); assert.ok(m.content.trim()); });
  }
}
assert.equal(total, manifest.dialogues); assert.equal(manifest.weightTraining, false);
console.log(JSON.stringify({ checksum: 'PASS', splitDisjoint: 'PASS', openingGroupDisjoint: 'PASS', systemRolesRemoved: 'PASS', roleAlternation: 'PASS', dialogues: total, splits: manifest.splits }, null, 2));
