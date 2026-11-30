"""Bounded cold warmup followed by a real transcription, before retrying the dialogue."""
import concurrent.futures
import json
import signal
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
HERE=ROOT/'eval/voice'
receipt=dict(estimated_runtime_s=25,hard_wall_s=45,reserved_compute_usd=.045,
             cumulative_previous_conservative_usd=.161,stop='45 s signal; finally stop ASR container')
(HERE/'diagnostic-budget.json').write_text(json.dumps(receipt,indent=2))
from assistant.input.asr_client import ASRClient
from eval.voice.run_modal import cli, ASR_ID

def timeout(*_):
    raise TimeoutError('45 s diagnostic limit')
signal.signal(signal.SIGALRM,timeout)
signal.alarm(45)
started=time.perf_counter();data={}
try:
    client=ASRClient()
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        warm=time.perf_counter()
        data['warmup']=pool.submit(client.warmup).result(timeout=32)
        data['warmup_ms']=(time.perf_counter()-warm)*1000
    import modal
    fixtures=modal.Cls.from_name('irisview-asr','ASR')().fixtures.remote()
    pcm=next(r['pcm'] for r in fixtures if r.get('expected')=='找奶茶和厕所' and r['group']=='clean')
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        data['transcription']=pool.submit(client.transcribe,pcm).result(timeout=10)
    data['passed']=not data['transcription']['error'] and bool(data['transcription']['text'])
finally:
    signal.alarm(0)
    for row in cli('container','list','--json'):
        if row['app_id']==ASR_ID:
            cli('container','stop','--yes',row['container_id'])
    data['wall_s']=time.perf_counter()-started
    (HERE/'diagnostic-asr.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
    print(json.dumps(data,ensure_ascii=False))
