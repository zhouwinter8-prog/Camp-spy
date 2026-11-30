"""Refresh app-specific costs for all attempts, without starting any containers."""
import asyncio
import json
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from assistant.cloud.budget import billing
HERE=ROOT/'eval/voice'

async def main():
    final=json.loads((HERE/'results.json').read_text())
    ids=['ap-kwAyboBK8H0pGuxrTOdVJi',
         json.loads((HERE/'attempt-cold-timeout/modal-app.json').read_text())['vision_id'],
         json.loads((HERE/'modal-app.json').read_text())['vision_id']]
    snapshots=[]
    for i,app_id in enumerate(ids,1):
        snapshots.append(await billing(HERE,app_id,f'billing-vision-attempt-{i}.json'))
    asr=await billing(HERE,'ap-JuED6FHl1wV6zItV3JEVtJ','billing-asr-final.json')
    baseline=json.loads((HERE/'attempt-startup/billing-asr-before.json').read_text())
    asr_delta=asr['app_cost_usd']-baseline['app_cost_usd']
    total=sum(s['app_cost_usd'] for s in snapshots)+asr_delta
    ledger=dict(retrieved_at=time.time(),cap_usd=.5,vision_apps=ids,
        vision_costs=[s['app_cost_usd'] for s in snapshots],asr_baseline_usd=baseline['app_cost_usd'],
        asr_final_usd=asr['app_cost_usd'],asr_all_attempts_delta_usd=asr_delta,
        all_attempts_metered_usd=total,within_cap=0<=total<=.5,
        billed_cost_usd=float(asr['summary']['billed_cost']),metering_may_lag=True,
        conservative_cumulative_reservation_usd=.486)
    (HERE/'billing-total.json').write_text(json.dumps(ledger,indent=2)+'\n')
    print(json.dumps(ledger))

if __name__=='__main__':
    asyncio.run(asyncio.wait_for(main(),50))
