"""Inspect both platform variants and signed-mode metadata without installing."""
import hashlib,json,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=root/'live-assistant-hud.fuiapp'
with zipfile.ZipFile(p) as z:
 manifest=json.loads(z.read('manifest.json'))
 trust=json.loads(z.read('META-INF/trust.json'))
 assert manifest['versionCode']==10
 assert trust['mode']=='debug-unsigned'
 assert manifest['capabilities']==['input.audio','input.navigation','input.text']
 configs=[n for n in z.namelist() if n.endswith('hud/config.js')]
 assert len(configs)==2
 for n in configs:assert '18765' in z.read(n).decode() and '18766' not in z.read(n).decode()
 for n in z.namelist():
  if n.endswith('/index.js'):assert 'HUD_VOICE_AVAILABILITY' not in z.read(n).decode()
 result=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),configs=configs,manifest='manifest.json',versionCode=10,bridge=18765,trustMode=trust['mode'],probe_absent=True)
 (root/'dev/package-verified.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(result,ensure_ascii=False))
