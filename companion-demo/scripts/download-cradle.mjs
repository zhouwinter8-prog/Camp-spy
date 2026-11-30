import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const repo = 'SungJoo/Cradle-Dialogue', revision = 'ca3fecea97cf4aab39bddbcd1db241bf97a68a8d';
const root = new URL('../datasets/cradle/', import.meta.url); await mkdir(root, { recursive: true });
const files = [
  ['train', 4840286, '88a84fa8b49ca2d30c1eb3712da1b63a6369e1ce11a70b0e570b30236b07ba26'],
  ['validation', 668591, '3aa4c11740150e74758042e24f19f70608db5e187ad7cf81c4ae82b3a12afb45'],
  ['test', 1042132, '05a2763fa9b48f96cd4f7aa384d37dff33153124731c1b2b84e5e08c8412fb02']
];
for (const [split, size, hash] of files) {
  const target = new URL(split + '.parquet', root); let ready = false;
  try { ready = createHash('sha256').update(await readFile(target)).digest('hex') === hash; } catch {}
  if (!ready) {
    const parts = [];
    for (let start = 0; start < size; start += 524288) {
      const end = Math.min(size - 1, start + 524288 - 1);
      const response = await fetch(`https://huggingface.co/datasets/${repo}/resolve/${revision}/data/${split}-00000-of-00001.parquet?download=true`, { headers: { Range: `bytes=${start}-${end}` }, signal: AbortSignal.timeout(30000) });
      if (response.status !== 206 || response.headers.get('content-range') !== `bytes ${start}-${end}/${size}`) throw new Error('Unexpected dataset range');
      parts.push(Buffer.from(await response.arrayBuffer()));
    }
    const data = Buffer.concat(parts); if (createHash('sha256').update(data).digest('hex') !== hash) throw new Error('Dataset checksum mismatch');
    await writeFile(target, data);
  }
  console.log(`${split}: verified`);
}
for (const name of ['README.md', 'LICENSE', 'NOTICE']) {
  const r = await fetch(`https://huggingface.co/datasets/${repo}/raw/${revision}/${name}`, { signal: AbortSignal.timeout(20000) });
  if (!r.ok) throw new Error('Source document unavailable'); await writeFile(new URL(name, root), await r.text());
}
await writeFile(new URL('source.json', root), JSON.stringify({ repo, revision, license: 'Apache-2.0', files: files.map(([split, bytes, sha256]) => ({ split, bytes, sha256 })), downloadedAt: new Date().toISOString(), weightTraining: false }, null, 2));
console.log('CRADLE source, license, NOTICE and official splits ready');
