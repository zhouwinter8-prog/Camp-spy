import asyncio,datetime,json
from pathlib import Path
from google.protobuf.timestamp_pb2 import Timestamp
from google.protobuf.json_format import MessageToDict
from modal.client import _Client
from modal_proto import api_pb2
HERE=Path(__file__).parent
async def main():
 c=await _Client.from_env();now=datetime.datetime.now(datetime.timezone.utc);a=Timestamp();b=Timestamp();a.FromDatetime(now.replace(hour=0,minute=0,second=0,microsecond=0));b.FromDatetime(now+datetime.timedelta(days=1))
 ids=[json.loads((HERE/'modal-app.json').read_text())['app_id'],'ap-oEWsaYUbPfsym9Rh6omDLW']
 rows=[MessageToDict(r,preserving_proto_field_name=True) async for r in c.stub.WorkspaceBillingReport.unary_stream(api_pb2.WorkspaceBillingReportRequest(start_timestamp=a,end_timestamp=b,resolution='d',app_ids=ids))]
 (HERE/'billing.json').write_text(json.dumps(dict(retrieved_at=now.isoformat(),app_ids=ids,rows=rows,total_usd=sum(float(r.get('cost',0)) for r in rows)),indent=2))
 print('billing saved',len(rows))
asyncio.run(asyncio.wait_for(main(),50))
