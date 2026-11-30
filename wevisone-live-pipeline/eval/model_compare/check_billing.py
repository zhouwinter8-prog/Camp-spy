import asyncio,datetime,json
from pathlib import Path
from modal.client import _Client
from modal_proto import api_pb2
from google.protobuf.timestamp_pb2 import Timestamp
from google.protobuf.json_format import MessageToDict
H=Path(__file__).resolve().parent
async def main():
 c=await _Client.from_env();now=datetime.datetime.now(datetime.timezone.utc);a=Timestamp();a.FromDatetime(now.replace(hour=0,minute=0,second=0,microsecond=0));b=Timestamp();b.FromDatetime(now+datetime.timedelta(days=1))
 rows=[MessageToDict(x,preserving_proto_field_name=True) async for x in c.stub.WorkspaceBillingReport.unary_stream(api_pb2.WorkspaceBillingReportRequest(start_timestamp=a,end_timestamp=b,resolution='d'))]
 ids=[json.loads(p.read_text())['app_id'] for p in (H/'raw').glob('*/modal-app.json')];ids+=([r['app_id'] for r in json.loads((H/'final-apps.json').read_text()) if r.get('description')=='irisview-model-compare'] if (H/'final-apps.json').exists() else []);ids=list(set(ids));vid=json.loads(next((H/'raw').glob('*/modal-app.json')).read_text())['volume_id'];selected=[r for r in rows if any(i in json.dumps(r) for i in ids+[vid])]
 (H/'billing-all.json').write_text(json.dumps(dict(at=now.isoformat(),app_ids=ids,volume_id=vid,matched_rows=selected,workspace_rows=rows,matched_cost_usd=sum(float(r.get('cost',0)) for r in selected)),indent=2))
 for folder in (H/'raw').iterdir():
  p=folder/'modal-app.json'
  if p.exists():
   aid=json.loads(p.read_text())['app_id'];rs=[r for r in rows if aid in json.dumps(r)];(folder/'billing.json').write_text(json.dumps(dict(rows=rs,app_cost_usd=sum(float(r.get('cost',0)) for r in rs)),indent=2))
asyncio.run(asyncio.wait_for(main(),40))
