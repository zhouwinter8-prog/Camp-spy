from pathlib import Path
exec(compile(Path(__file__).with_name('deliver.py').read_text().split('log=[]')[0],str(__file__),'exec'))
import shlex
r=subprocess.run(['scp','-o','BatchMode=yes','-o','ConnectTimeout=8',str(H/'original-buffer-cleanup.json'),str(H/'focus-policy-replay.json'),'macbook-jump:'+remote+'/'],capture_output=True,text=True,timeout=55);r.check_returncode()
code='import sys,json,hashlib,pathlib; rows=json.load(sys.stdin); print(json.dumps([dict(path=r["remote"],match=hashlib.sha256(pathlib.Path(r["remote"]).read_bytes()).hexdigest()==r["sha256"]) for r in rows],ensure_ascii=False))'
r=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=8','macbook-jump','python3 -c '+shlex.quote(code)],input=json.dumps(manifest),capture_output=True,text=True,timeout=30);r.check_returncode();checks=json.loads(r.stdout)
receipt=dict(at=time.time(),directory=remote,files=manifest,checks=checks,all_verified=all(x['match'] for x in checks),initial_transfer_note='Two videos uploaded; multi-file scp timed out after 55s with final two files missing. Only missing files retried, then every file hashed remotely.')
(H/'delivery.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2));assert receipt['all_verified'];print('all verified',len(checks),flush=True)
subprocess.run(['scp','-o','BatchMode=yes','-o','ConnectTimeout=8',str(H/'delivery.json'),'macbook-jump:'+remote+'/delivery.json'],check=True,timeout=30)
