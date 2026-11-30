import { mkdir, readFile, writeFile, rename } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const endpoint = process.env.HF_ENDPOINT || 'https://huggingface.co';
const repo = 'qiuhuachuan/PsyDial-D4';
const revision = '0ceef5ac19fb8174baa6be31ce1b2637711cb4c2';
const sha256 = '29bfa723645f3c7213d00e34042c164545b27629487253fa6ebec97c7f3638b9';
const root = new URL('../datasets/psydial/', import.meta.url); await mkdir(root, { recursive: true });
const file = new URL('PsyDial-D4.json', root);
let valid = false;
try { valid = createHash('sha256').update(await readFile(file)).digest('hex') === sha256; } catch {}
if (!valid) {
  const url = `${endpoint}/datasets/${repo}/resolve/${revision}/PsyDial-D4.json?download=true`;
  const size = 35544509, chunkSize = 1024 * 1024;
  const chunks = [];
  for (let start = 0; start < size; start += chunkSize * 4) {
    const batch = await Promise.all(Array.from({ length: 4 }, (_, n) => start + n * chunkSize).filter(offset => offset < size).map(async offset => {
      const end = Math.min(size - 1, offset + chunkSize - 1);
      let last;
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          const response = await fetch(url, { headers: { Range: `bytes=${offset}-${end}` }, signal: AbortSignal.timeout(30000) });
          if (response.status !== 206) throw new Error(`Range HTTP ${response.status}`);
          if (response.headers.get('content-range') !== `bytes ${offset}-${end}/${size}`) throw new Error('Unexpected byte range');
          const part = Buffer.from(await response.arrayBuffer());
          if (part.length !== end - offset + 1) throw new Error('Incomplete byte range');
          return part;
        } catch(error) { last = error; }
      }
      throw last;
    }));
    chunks.push(...batch); console.log(`PsyDial: ${Math.min(size, start + chunkSize * 4)}/${size} bytes`);
  }
  const data = Buffer.concat(chunks);
  if (createHash('sha256').update(data).digest('hex') !== sha256) throw new Error('Dataset checksum mismatch');
  await writeFile(new URL('download.part', root), data); await rename(new URL('download.part', root), file);
}
const card = await fetch(`${endpoint}/datasets/${repo}/raw/${revision}/README.md`, { signal: AbortSignal.timeout(30000) });
if (!card.ok) throw new Error('Dataset card unavailable');
await writeFile(new URL('DATASET-CARD.md', root), await card.text());
const license = await fetch('https://raw.githubusercontent.com/qiuhuachuan/PsyDial/main/LICENSE', { signal: AbortSignal.timeout(30000) });
if (!license.ok) throw new Error('Repository license unavailable');
await writeFile(new URL('REPOSITORY-LICENSE', root), await license.text());
await writeFile(new URL('source.json', root), JSON.stringify({ repo, revision, sha256, downloadedAt: new Date().toISOString(), endpoint, datasetLicense: 'Apache-2.0 (dataset card)', repositoryLicense: 'CC0-1.0 (GitHub repository)', purpose: 'local long-dialogue preparation and evaluation; not model weight training' }, null, 2));
console.log('PsyDial D4 ready · pinned revision and SHA256 verified');
