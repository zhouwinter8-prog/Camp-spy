import json,subprocess,hashlib,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];H=ROOT/'eval/merge';remote='/Users/huxingyu/Downloads/随行助手-合并实测'
files=[(ROOT/'runtime/merge-guangzhou-15/simulator-inference.mp4','广州-1.5倍放慢-完整40秒.mp4'),(ROOT/'runtime/merge-mall/simulator-inference.mp4','mall-完整9秒.mp4')]
for name in ['REPORT.md','native-ready.png','native-name-confirm.png','native-restroom-late.png','native-mall.png','guangzhou-mid.png','guangzhou-metrics.json','mall-metrics.json','offline-summary.json','billing-final-summary.json','unit.log','freeze-equality.json','original-buffer-cleanup.json','focus-policy-replay.json']:
 files.append((H/name,name))
manifest=[dict(local=str(p),remote=remote+'/'+name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size) for p,name in files]
log=[]
for p,name in files[:2]:
 r=subprocess.run(['scp','-o','BatchMode=yes','-o','ConnectTimeout=8',str(p),'macbook-jump:'+remote+'/'+name],capture_output=True,text=True,timeout=55);log.append(dict(file=name,returncode=r.returncode,stderr=r.stderr));r.check_returncode();print('uploaded',name,flush=True)
r=subprocess.run(['scp','-o','BatchMode=yes','-o','ConnectTimeout=8',*[str(p) for p,n in files[2:]],'macbook-jump:'+remote+'/'],capture_output=True,text=True,timeout=55);log.append(dict(file='reports and screenshots',returncode=r.returncode,stderr=r.stderr));r.check_returncode()
code='import sys,json,hashlib,pathlib; rows=json.load(sys.stdin); print(json.dumps([dict(path=r["remote"],match=hashlib.sha256(pathlib.Path(r["remote"]).read_bytes()).hexdigest()==r["sha256"]) for r in rows],ensure_ascii=False))'
import shlex
r=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=8','macbook-jump','python3 -c '+shlex.quote(code)],input=json.dumps(manifest),capture_output=True,text=True,timeout=30);r.check_returncode();checks=json.loads(r.stdout)
receipt=dict(at=time.time(),directory=remote,files=manifest,checks=checks,all_verified=all(x['match'] for x in checks),transfers=log)
(H/'delivery.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2));assert receipt['all_verified'];print('all verified',len(checks),flush=True)
subprocess.run(['scp','-o','BatchMode=yes','-o','ConnectTimeout=8',str(H/'delivery.json'),'macbook-jump:'+remote+'/delivery.json'],check=True,timeout=30)
