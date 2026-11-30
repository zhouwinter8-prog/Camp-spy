import asyncio,json,sys
from pathlib import Path
from assistant.cloud.budget import billing
H=Path(__file__).parent
async def main():
 apps=[json.loads((H/'measure-app.json').read_text())['app_id']]
 for name in ['fix1-guangzhou-15','fix1-guangzhou-final','fix1-guangzhou-complete','fix1-guangzhou-verified','fix1-mall']:
  p=H.parents[2]/'runtime'/name/'modal-app.json'
  if p.exists():apps.append(json.loads(p.read_text())['app_id'])
 rows=[]
 for app in apps:
  r=await asyncio.wait_for(billing(H,app,app+'-billing.json'),20)
  rows.append(dict(app_id=app,cost_usd=r['app_cost_usd']))
 result=dict(cap_usd=1,total_metered_usd=sum(r['cost_usd'] for r in rows),apps=rows)
 (H/'billing-total.json').write_text(json.dumps(result,indent=2));print(result)
asyncio.run(asyncio.wait_for(main(),65))
