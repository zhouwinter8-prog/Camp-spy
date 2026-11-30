import { mkdir, rename, writeFile } from 'node:fs/promises';
import { createWriteStream, existsSync, readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
const root = new URL('../datasets/empatheticdialogues/', import.meta.url);
await mkdir(root, { recursive: true });
const file = new URL('empatheticdialogues.tar.gz', root);
const sha = '56f234d77b7dd1f005fd365bb17769cfe346c3c84295b69bc069c8ccb83be03d';
function valid() { return existsSync(file) && createHash('sha256').update(readFileSync(file)).digest('hex') === sha; }
if (!valid()) {
  const r = await fetch('https://dl.fbaipublicfiles.com/parlai/empatheticdialogues/empatheticdialogues.tar.gz', { signal: AbortSignal.timeout(90000) });
  if (!r.ok) throw new Error('Dataset HTTP ' + r.status);
  await pipeline(Readable.fromWeb(r.body), createWriteStream(new URL('download.part', root)));
  await rename(new URL('download.part', root), file);
  if (!valid()) throw new Error('Archive checksum mismatch');
}
const license = await fetch('https://api.github.com/repos/facebookresearch/EmpatheticDialogues/contents/LICENSE?ref=main', { signal: AbortSignal.timeout(20000) });
if (!license.ok) throw new Error('License HTTP ' + license.status);
const licenseData = await license.json();
await writeFile(new URL('LICENSE', root), Buffer.from(licenseData.content, 'base64'));
console.log('Official dataset and CC BY-NC 4.0 license ready; archive SHA256 verified.');
