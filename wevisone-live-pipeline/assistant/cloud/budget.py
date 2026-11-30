"""Budget receipts and app-scoped read-only Modal billing. Run with Modal Python."""
import datetime
import json
from pathlib import Path

def budget(folder, phase, estimate, stop, **details):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    receipt = dict(phase=phase, estimated_seconds=estimate, estimated_cost_usd=details.pop('cost', [0.005, 0.03]), stop_conditions=stop, wall_limit_s=300, existing_credits_only=True, new_paid_options=False, **details)
    (folder / 'budget.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    return receipt

async def billing(folder, app_id=None, filename='billing.json'):
    from modal.client import _Client
    from modal_proto import api_pb2
    from google.protobuf.timestamp_pb2 import Timestamp
    from google.protobuf.json_format import MessageToDict
    c = await _Client.from_env()
    now = datetime.datetime.now(datetime.timezone.utc)
    a = Timestamp()
    a.FromDatetime(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0))
    b = Timestamp()
    b.FromDatetime(now + datetime.timedelta(days=1))
    summary = MessageToDict(await c.stub.WorkspaceBillingSummary(api_pb2.WorkspaceBillingSummaryRequest(start_timestamp=a)), preserving_proto_field_name=True)
    data = dict(retrieved_at=now.isoformat(), summary=summary, app_id=app_id)
    if app_id:
        data['rows'] = [MessageToDict(x, preserving_proto_field_name=True) async for x in c.stub.WorkspaceBillingReport.unary_stream(api_pb2.WorkspaceBillingReportRequest(start_timestamp=a, end_timestamp=b, resolution='d', app_ids=[app_id]))]
        data['app_cost_usd'] = sum((float(r['cost']) for r in data['rows']))
    Path(folder, filename).write_text(json.dumps(data, indent=2))
    return data
