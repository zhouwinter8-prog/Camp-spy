"""Build a credential-free server/client source bundle, never runtime data."""
from pathlib import Path
import zipfile, hashlib, json, datetime

root = Path(__file__).resolve().parents[1]
stamp = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
out = root.parent / '交付'
out.mkdir(exist_ok=True)
archive = out / ('xiaoj-mini-deploy-' + stamp + '.zip')
files = [p for p in root.iterdir() if p.is_file() and (p.suffix in {'.mjs', '.md'} or p.name in {'package.json', 'package-lock.json', 'music-sources.json'})]
for folder in ['scripts', 'public', 'miniprogram', 'deploy']:
    for p in (root / folder).rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts and (p.suffix in {'.js', '.mjs', '.py', '.json', '.md', '.html', '.css', '.jpg', '.png', '.wxml', '.wxss', '.txt', '.service', '.example'}):
            files.append(p)
manifest = []
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in sorted(files):
        relative = p.relative_to(root).as_posix()
        assert not any(part in {'.trial', 'data', 'models', 'vendor', 'node_modules'} for part in p.relative_to(root).parts)
        assert p.name not in {'.env', 'runtime.env'}
        data = p.read_bytes()
        z.writestr('companion-demo/' + relative, data)
        manifest.append({'path': relative, 'sha256': hashlib.sha256(data).hexdigest()})
    z.writestr('SOURCE-MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix('.sha256').write_text(digest + '  ' + archive.name + '\n', encoding='utf-8')
print(json.dumps({'archive': str(archive), 'files': len(files), 'sha256': digest}, ensure_ascii=False))
