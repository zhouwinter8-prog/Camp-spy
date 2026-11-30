import pathlib,json,shutil,subprocess,datetime,hashlib
P=pathlib.Path(__file__).parent;D=P/'delivery';D.mkdir(exist_ok=True);cfg=json.loads((P/'config.json').read_text())
def transfer(args, **kwargs):
 try:return subprocess.run(args, **kwargs)
 except subprocess.TimeoutExpired as exc:return subprocess.CompletedProcess(args,124,'',f'timeout after {exc.timeout}s; no retry')
images=[f'annotated-{target}-4-{ts}.jpg' for target,times in cfg['evidence_by_target'].items() for ts in times]+['evidence-4-a2-contact-exact.jpg','evidence-4-detector-contact.jpg','evidence-4-negative-detections.jpg','evidence-4-board-contact.jpg','evidence-4-native-contact.jpg']
for fp in list(P.glob('*.json'))+list(P.glob('*.py'))+[P/x for x in ['REPORT.md','README.md','BUDGET.md','TASK.md']]+[P/x for x in images]:
 if not fp.exists():continue
 if fp.name.startswith('billing_'):
  rows=json.loads(fp.read_text());(D/fp.name).write_text(json.dumps([x for x in rows if x.get('description') in ['irisview-small-models','irisview-small-models-cache']],ensure_ascii=False,indent=2))
 else:shutil.copy2(fp,D/fp.name)
files=[f for f in D.iterdir() if f.is_file()];manifest={f.name:{'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in files};(D/'MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2));total=sum(f.stat().st_size for f in P.rglob('*') if f.is_file());assert total<50_000_000,f'Local artifacts exceed 50MB: {total}'
receipt={'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'target':'macbook-jump:~/Downloads/小模型识别测试/','local_total_bytes':total,'delivery_bytes':sum(f.stat().st_size for f in D.iterdir() if f.is_file()),'attempts':1}
mkdir=transfer(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','macbook-jump','mkdir -p ~/Downloads/小模型识别测试'],text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
if mkdir.returncode:
 receipt.update(status='unreachable',error=mkdir.stderr.strip());copy=None
else:
 copy=transfer(['scp','-o','BatchMode=yes','-o','ConnectTimeout=10','-r',str(D)+'/.','macbook-jump:Downloads/小模型识别测试/'],text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
 receipt.update(status='copied' if copy.returncode==0 else 'copy_failed',error=copy.stderr.strip() if copy.returncode else '')
(P/'delivery_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
# Rebuild the local report with the actual transfer outcome, then sync only that final report and receipt after a successful initial copy.
subprocess.run(['python3',str(P/'analyze.py')],check=True);subprocess.run(['python3',str(P/'finish_report.py')],check=True);shutil.copy2(P/'REPORT.md',D/'REPORT.md');shutil.copy2(P/'delivery_receipt.json',D/'delivery_receipt.json')
manifest={f.name:{'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in D.iterdir() if f.is_file() and f.name!='MANIFEST.json'}
(D/'MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
if receipt['status']=='copied':
 sync=transfer(['scp','-o','BatchMode=yes','-o','ConnectTimeout=10',str(P/'REPORT.md'),str(P/'delivery_receipt.json'),str(D/'MANIFEST.json'),'macbook-jump:Downloads/小模型识别测试/'],text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
 if sync.returncode:
  receipt['final_sync_error']=sync.stderr.strip();(P/'delivery_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
print(json.dumps(receipt,ensure_ascii=False))
