"""Read-only session metrics, using actual completion/display times."""
import argparse
import json
from pathlib import Path
import sqlite3
import statistics

def metrics(folder):
    db=sqlite3.connect(f'file:{folder / "memory.sqlite"}?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    events=[dict(r) for r in db.execute('SELECT * FROM events ORDER BY id')]
    results=[json.loads(e['payload']) for e in events if e['type']=='inference_complete']
    acks=[json.loads(e['payload']) for e in events if e['type']=='display_ack']
    latency=[r['available']-r['received'] for r in results]
    infer=[r['result']['finished_at']-r['result']['started_at'] for r in results]
    display=[]
    for ack in acks:
        match=next((r for r in results if r['frame_id']==ack.get('frame_id')),None)
        if match:display.append(ack['displayed_at']-match['available'])
    return dict(completed_frames=len(results),native_display_acks=len(acks),
                source_timestamps=[r['source_ts'] for r in results],
                frame_latency_s=latency,model_processing_s=infer,
                median_model_s=statistics.median(infer) if infer else None,
                bridge_to_native_s=display,
                model_calls=sum(len(r['result'].get('calls',[])) for r in results),
                errors=[json.loads(e['payload']) for e in events if e['type']=='inference_error'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_dir',type=Path);a=p.parse_args()
    print(json.dumps(metrics(a.run_dir),ensure_ascii=False,indent=2))
