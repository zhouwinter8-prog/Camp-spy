import { mkdir, writeFile, rename, readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const sources = JSON.parse(await readFile(new URL('../music-sources.json', import.meta.url), 'utf8'));
const root = new URL('../data/music/', import.meta.url); await mkdir(root, { recursive: true });
const manifest = { fetchedAt: new Date().toISOString(), items: [] };
for (const source of sources) {
  const response = await fetch(source.download, { headers: { 'User-Agent': 'XiaobanCompanionDemo/1.0 (local educational audio catalog)' }, signal: AbortSignal.timeout(60000) });
  if (!response.ok) throw new Error(`${source.id}: HTTP ${response.status}`);
  const data = Buffer.from(await response.arrayBuffer());
  if (data.length > 10000000 || data.subarray(0, 4).toString() !== 'OggS') throw new Error('无效音频文件');
  const sha1 = createHash('sha1').update(data).digest('hex');
  if (source.sha1 && sha1 !== source.sha1) throw new Error(`${source.id}: checksum mismatch`);
  await writeFile(new URL(source.file + '.part', root), data); await rename(new URL(source.file + '.part', root), new URL(source.file, root));
  manifest.items.push({ ...source, bytes: data.length, sha1, sha256: createHash('sha256').update(data).digest('hex') });
  console.log(`${source.id}: ${data.length} bytes · ${source.license}`);
}
await writeFile(new URL('manifest.json', root), JSON.stringify(manifest, null, 2));
console.log('公开许可音频及来源记录已保存到 data/music/');
