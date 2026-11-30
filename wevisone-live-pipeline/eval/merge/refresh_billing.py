import sys,json,asyncio,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));H=ROOT/'eval/merge';D=H/'billing-final';D.mkdir(exist_ok=True)
from assistant.cloud.budget import billing
async def main():
 apps=json.loads((H/'apps-final-own.json').read_text())
 results=[]
 for a in apps:
  try:results.append(await billing(D,a['app_id'],a['app_id']+'.json'))
  except Exception as exc:results.append(exc)
 errors=[str(r) for r in results if isinstance(r,Exception)]
 total=sum(r.get('app_cost_usd',0) for r in results if not isinstance(r,Exception) and r['app_id']!='ap-JuED6FHl1wV6zItV3JEVtJ')
 asr=next(r for r in results if not isinstance(r,Exception) and r['app_id']=='ap-JuED6FHl1wV6zItV3JEVtJ')
 baseline=json.loads((H/'voice-initial/billing-asr-before.json').read_text())['app_cost_usd']
 total+=asr['app_cost_usd']-baseline
 r=dict(at=time.time(),cap_usd=1.5,total_metered_usd=total,asr_baseline=baseline,asr_after=asr['app_cost_usd'],asr_increment=asr['app_cost_usd']-baseline,apps=[dict(app_id=x['app_id'],cost_usd=x.get('app_cost_usd')) for x in results if not isinstance(x,Exception)],errors=errors)
 (H/'billing-final-summary.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
asyncio.run(asyncio.wait_for(main(),50))
