import { mkdir, writeFile, rename, stat } from 'node:fs/promises';
import { createWriteStream, createReadStream } from 'node:fs';
import { createHash } from 'node:crypto';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
const repository = 'Systran/faster-whisper-base';
const endpoint = (process.env.HF_ENDPOINT || 'https://huggingface.co').replace(/\/$/, '');
const root = new URL('../models/whisper-base/', import.meta.url);
await mkdir(root, { recursive: true });
async function request(url) {
  let error;
  for (let i = 0; i < 3; i++) {
    try { const r = await fetch(url, { signal: AbortSignal.timeout(120000) }); if (!r.ok) throw new Error('HTTP ' + r.status); return r; } catch(e) { error = e; }
  }
  throw error;
}
const metadata = await (await request(endpoint + '/api/models/' + repository + '?blobs=true')).json();
const wanted = ['config.json', 'model.bin', 'tokenizer.json', 'vocabulary.txt'];
const files = [];
for (const name of wanted) {
  const entry = metadata.siblings.find(x => x.rfilename === name);
  if (!entry) throw new Error('Missing model file: ' + name);
  const target = new URL(name, root); const expected = entry.lfs?.sha256;
  const hashFile = async () => { const hash = createHash('sha256'); for await (const chunk of createReadStream(target)) hash.update(chunk); return hash.digest('hex'); };
  let valid = false;
  try { valid = (await stat(target)).size === entry.size && (!expected || await hashFile() === expected); } catch {}
  if (!valid) {
    const r = await request(endpoint + '/' + repository + '/resolve/' + metadata.sha + '/' + name);
    await pipeline(Readable.fromWeb(r.body), createWriteStream(new URL(name + '.part', root)));
    await rename(new URL(name + '.part', root), target);
  }
  const digest = await hashFile();
  if (expected && digest !== expected) throw new Error('Model checksum mismatch: ' + name);
  files.push({ name, bytes: (await stat(target)).size, sha256: digest });
  console.log('Ready: ' + name);
}
await writeFile(new URL('manifest.json', root), JSON.stringify({ repository, endpoint, revision: metadata.sha, license: 'MIT', files }, null, 2));
console.log('Local multilingual Whisper base model ready.');
