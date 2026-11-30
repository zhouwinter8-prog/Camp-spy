"""Export first-party source only; never include runtime or personal data."""
import datetime,hashlib,json,os,pathlib,shutil,zipfile
root=pathlib.Path(__file__).resolve().parents[1]
stamp=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
destination=root.parent/'交付'/('companion-source-'+stamp)
stage=destination/'companion-demo'
stage.mkdir(parents=True,exist_ok=False)
files=[]
for path in root.iterdir():
    if path.is_file() and (path.suffix in {'.mjs','.md'} or path.name in {'package.json','package-lock.json','music-sources.json','.env.example','.gitignore','start.cmd'}):files.append(path)
for folder in ['public','scripts','docs','android-sdk','ios-sdk','miniprogram']:
    for path in (root/folder).rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts and path.suffix in {'.js','.mjs','.py','.txt','.json','.html','.css','.md','.kt','.swift','.wxml','.wxss'}:files.append(path)
secrets=[v.encode() for k,v in os.environ.items() if ('API_KEY' in k or k.endswith('_TOKEN')) and len(v)>15]
manifest=[]
for path in sorted(files):
    relative=path.relative_to(root);data=path.read_bytes()
    if any(secret in data for secret in secrets):raise RuntimeError('Credential found in export candidate: '+str(relative))
    target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    manifest.append({'path':relative.as_posix(),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
(stage/'SOURCE-MANIFEST.json').write_text(json.dumps({'snapshot':stamp,'files':manifest,'excluded':['.env','data','datasets','models','vendor','node_modules','screenshots','logs','.audit-emosoul']},ensure_ascii=False,indent=2),encoding='utf-8')
archive=destination/(destination.name+'.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as output:
    for path in sorted(stage.rglob('*')):
        if path.is_file():output.write(path,path.relative_to(destination).as_posix())
with zipfile.ZipFile(archive) as source:
    if source.testzip():raise RuntimeError('Archive CRC check failed')
digest=hashlib.sha256(archive.read_bytes()).hexdigest()
(destination/'SHA256SUMS.txt').write_text(digest+'  '+archive.name+'\n',encoding='utf-8')
for name in ['TECH-STACK.md','MIGRATION.md']:shutil.copy2(stage/name,destination/name)
print(json.dumps({'directory':str(destination),'archive':str(archive),'files':len(manifest),'bytes':archive.stat().st_size,'sha256':digest},ensure_ascii=False))
