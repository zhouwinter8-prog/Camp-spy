"""Real HTTP voice acceptance. Run with the existing Modal tool Python, no video."""
import asyncio
import datetime
import hashlib
import json
import os
import signal
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
HERE = ROOT / 'eval/merge/voice'
SOURCE = ROOT.parent / 'live-pipeline/runtime/unify-a2/live/memory.sqlite'
CLI = str(Path.home() / '.local/share/uv/tools/modal/bin/modal')
ASR_ID = 'ap-JuED6FHl1wV6zItV3JEVtJ'


def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def cli(*args):
    result = subprocess.run([CLI, *args], capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout) if '--json' in args else result.stdout


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def billing(app_id, filename):
    subprocess.run([sys.executable, str(ROOT / 'eval/voice/check_billing.py'), '--app', app_id,
                    '--out', str(HERE / filename)], check=True, timeout=50)
    return json.loads((HERE / filename).read_text())


def cleanup(active):
    app_id = active.get('vision_id')
    if app_id:
        (HERE / 'stop-vision.log').write_text(cli('app', 'stop', '--yes', app_id))
    # Keep the deployed ASR app; stop its idle containers only, never undeploy it.
    for row in cli('container', 'list', '--json'):
        if row['app_id'] == ASR_ID:
            (HERE / 'stop-asr.log').write_text(cli('container', 'stop', '--yes', row['container_id']))


def http(path, body=None):
    req = urllib.request.Request('http://127.0.0.1:18765' + path, data=body,
                                 headers={'Content-Type': 'application/octet-stream'})
    with urllib.request.urlopen(req, timeout=45) as response:
        return json.load(response)


def prepare(folder):
    folder.mkdir(parents=True)
    before = sha(SOURCE)
    src = sqlite3.connect('file:' + str(SOURCE) + '?mode=ro', uri=True)
    dst = sqlite3.connect(folder / 'memory.sqlite')
    src.backup(dst)
    original = dict(tasks=dst.execute('SELECT * FROM intents').fetchall(),
                    entities=dst.execute('SELECT COUNT(*) FROM entities').fetchone()[0],
                    entity_versions=dst.execute('SELECT COUNT(*) FROM entity_versions').fetchone()[0])
    # Test-only reset on the backup: retain all observation/evidence rows and sessions.
    for table in ('alerts', 'intent_history', 'intents', 'dialogue', 'agent_state',
                  'agent_suggestions', 'agent_notifications'):
        if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            dst.execute('DELETE FROM ' + table)
    dst.commit()
    dst.close()
    src.close()
    save('provenance.json', dict(source=str(SOURCE), source_sha256=before,
                               copy=str(folder / 'memory.sqlite'), original=original,
                               reset_only_on_copy=['alerts', 'intent_history', 'intents', 'dialogue', 'agent_*']))
    return before


class VisionBackend:
    """Only dialogue uses the existing Vision class; no extra CPU OCR warmup."""
    def __init__(self, engine):
        self.engine = engine
        self.calls = []

    def dialogue(self, payload):
        started = time.perf_counter()
        result = self.engine.dialogue.remote(payload)
        self.calls.append(dict(request_id=payload['request_id'], raw=result.get('raw'),
                               gpu_seconds=result.get('gpu_seconds'),
                               brain_rpc_ms=(time.perf_counter() - started)*1000))
        return result

    def close(self):
        pass


def record(pipeline, backend, index, mode, text, pcm=None, inject=False):
    from assistant.config import CONFIG
    calls_before = len(backend.calls)
    event_before = pipeline.memory.rows('SELECT COALESCE(MAX(id),0) AS id FROM events')[0]['id']
    state_before = http('/state')
    CONFIG['asr']['inject_failure'] = inject
    try:
        if mode == 'voice':
            start_reply = http('/voice/start', b'')
            # Simulated recording duration: ensure the asynchronous warmup has completed.
            for _ in range(350):
                if not pipeline.voice_input.warming:
                    break
                time.sleep(.1)
            if pipeline.voice_input.warming or pipeline.state['voice']['state'] == 'error':
                raise RuntimeError('ASR prewarm did not complete successfully')
            path, body = '/voice', pcm
        else:
            start_reply = None
            path, body = '/command', json.dumps(dict(text=text)).encode()
        started = time.perf_counter()
        reply = http(path, body)
        total_ms = (time.perf_counter()-started)*1000
        state = http('/state')
        events = pipeline.memory.rows("SELECT * FROM events WHERE id>? AND type='agent_result' ORDER BY id", (event_before,))
        events = [dict(row, payload=json.loads(row['payload'])) for row in events]
        calls = backend.calls[calls_before:]
        pending = pipeline.memory.rows("SELECT value FROM agent_state WHERE key='pending'")
        return dict(index=index, mode=mode, input=text, start_reply=start_reply, response=reply,
                    recognized=reply.get('text') if mode == 'voice' else None,
                    e2e_ms=total_ms, asr=reply.get('asr'), brain_calls=calls,
                    brain_rpc_ms=sum(row['brain_rpc_ms'] for row in calls),
                    brain_gpu_ms=sum((row['gpu_seconds'] or 0)*1000 for row in calls),
                    model_raw=[row['raw'] for row in calls],
                    final_actions=[row['payload']['actions'] for row in events],
                    agent_events=events, state_before=state_before, state=state,
                    pending=json.loads(pending[0]['value']) if pending else None,
                    tasks=pipeline.memory.rows("SELECT * FROM intents WHERE status='pending' ORDER BY id"))
    finally:
        CONFIG['asr']['inject_failure'] = False


def main():
    from assistant.config import CONFIG
    from assistant.input.server import Handler
    from assistant.pipeline import Pipeline
    if (HERE / 'results.json').exists():
        raise RuntimeError('Existing real results: inspect the budget and archive before any repeat')
    assert CONFIG['asr']['backend'] == 'modal'
    assert not CONFIG['asr']['inject_failure'] and not CONFIG['agent']['inject_failure']
    apps = cli('app', 'list', '--json')
    containers = cli('container', 'list', '--json')
    save('apps-before.json', apps)
    save('containers-before.json', containers)
    relevant = [row for row in apps if row['description'] in ('irisview-asr', 'irisview-live-inference')]
    if any(str(row['tasks']) != '0' for row in relevant):
        raise RuntimeError('Target apps busy; do not interfere')
    bill_before = billing(ASR_ID, 'billing-asr-before.json')
    summary = bill_before['summary']
    # Existing monthly free credits are $30; no purchase or recharge is authorized.
    used_credits = abs(float(summary['adjustments']['Credits']))
    if float(summary['billed_cost']) != 0 or used_credits + .2 > 30:
        raise RuntimeError('Cannot confirm sufficient existing free allowance')
    save('budget.json', dict(created_at=time.time(), cap_usd=.2, estimated_runtime_s=[150,220],
        estimated_compute_usd=[.05,.15], expected_brain_calls=16, expected_asr_calls=14,
        expected_warmup_and_fixtures_calls=2, conservative_combined_rate_usd_per_s=.0007,
        hard_wall_s=220, cleanup_reserve_usd=.02, reserved_usd=.174,
        prior_attempts_conservative_usd=.01416201, diagnostic_reserve_usd=0,
        existing_free_credits_usd=30, credits_used_before=used_credits,
        credits_remaining_lower_bound_usd=30-used_credits, personal_spending=0,
        stop_conditions=['220 s final-run watchdog', 'credit/billing error', 'unexpected container count',
                         'no automatic complete-evaluation retries']))
    folder = ROOT / 'runtime' / ('voice-' + time.strftime('%Y%m%d-%H%M%S')) / 'live'
    before_hash = prepare(folder)
    data = dict(started_at=time.time(), folder=str(folder), steps=[], latency=[])
    with sqlite3.connect('file:' + str(SOURCE) + '?mode=ro', uri=True) as source:
        source.row_factory = sqlite3.Row
        data['memory_entities'] = [dict(row) for row in source.execute('SELECT * FROM entities')]
    active = {}
    finished = threading.Event()
    pipeline = server = worker = serving = None
    def watchdog():
        if not finished.wait(210):
            try:
                cleanup(active)
            except Exception:
                (HERE / 'watchdog-error.log').write_text(traceback.format_exc())
    threading.Thread(target=watchdog, daemon=True).start()
    def deadline(*_):
        raise TimeoutError('voice validation exceeded 220 s remaining budget')
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(220)
    try:
        import modal
        asr = modal.Cls.from_name(CONFIG['asr']['app_name'], 'ASR')()
        cold = time.perf_counter()
        data['asr_diagnostics'] = asr.diagnostics.remote()
        data['asr_cold_ms'] = (time.perf_counter()-cold)*1000
        fixtures = asr.fixtures.remote()
        by_text = {row['expected']: row for row in fixtures if row.get('group') == 'clean'}
        data['fixtures'] = [{k:v for k,v in row.items() if k != 'pcm'} | dict(
            audio_s=len(row['pcm'])/32000, pcm_sha256=hashlib.sha256(row['pcm']).hexdigest())
            for row in fixtures if row.get('group') == 'clean']
        os.chdir(ROOT.parent)
        from assistant.cloud.modal_worker import app, Vision
        with app.run():
            active['vision_id'] = app.app_id
            save('modal-app.json', dict(vision_id=app.app_id, asr_id=ASR_ID))
            cold = time.perf_counter()
            engine = Vision()
            data['vision_warmup'] = engine.warmup.remote()
            data['vision_cold_ms'] = (time.perf_counter()-cold)*1000
            from eval.merge.focus import run as focus
            data['brain_focus'] = focus(engine.dialogue.remote)
            save('focus.json', data['brain_focus'])
            backend = VisionBackend(engine)
            pipeline = Pipeline(folder, seconds=300, backend=backend)
            server = ThreadingHTTPServer(('127.0.0.1', 18765), Handler)
            server.pipeline, server.source = pipeline, None
            worker = threading.Thread(target=pipeline.work, daemon=True)
            serving = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            serving.start()
            for _ in range(100):
                if getattr(pipeline, 'verifier_running', False):
                    break
                time.sleep(.05)
            if not getattr(pipeline, 'verifier_running', False):
                raise RuntimeError('bridge verifier did not start')
            steps = [('voice','找奶茶和厕所'), ('text','不要奶茶了，找咖啡'),
                     ('voice','不对，是奶茶'), ('voice','全部清空'), ('text','算了'),
                     ('voice','纯静音'), ('voice','识别失败注入'), ('voice','刚才看到什么')]
            for index, (mode, text) in enumerate(steps, 1):
                pcm = None
                if mode == 'voice':
                    pcm = bytes(96000) if index == 6 else by_text[
                        '找奶茶和厕所' if index == 7 else text]['pcm']
                row = record(pipeline, backend, index, mode, text, pcm, inject=index == 7)
                data['steps'].append(row)
                save('results.json', data)
                print(json.dumps(dict(step=index, recognized=row['recognized'],
                    reply=row['response'], tasks=[t['kind'] for t in row['tasks']],
                    model_raw=row['model_raw']), ensure_ascii=False), flush=True)
            original = by_text['找奶茶和厕所']['pcm']
            # Add trailing silence only; never truncate a spoken command.
            if len(original) > 112000:
                raise RuntimeError('selected latency fixture is longer than 3.5 seconds')
            pcm = original + bytes(max(0, 96000-len(original)))
            data['latency_fixture'] = dict(text='找奶茶和厕所', audio_s=len(pcm)/32000,
                pcm_sha256=hashlib.sha256(pcm).hexdigest(), trailing_silence_bytes=max(0,96000-len(original)))
            for index in range(1, 11):
                # Consecutive /voice calls: no warmup/start/state request between timed submissions.
                calls_before = len(backend.calls)
                started = time.perf_counter()
                reply = http('/voice', pcm)
                total_ms = (time.perf_counter()-started)*1000
                calls = backend.calls[calls_before:]
                row = dict(index=index, response=reply, e2e_ms=total_ms,
                    brain_rpc_ms=sum(c['brain_rpc_ms'] for c in calls),
                    brain_gpu_ms=sum((c['gpu_seconds'] or 0)*1000 for c in calls), brain_calls=calls)
                data['latency'].append(row)
                save('results.json', data)
                print('latency', index, round(total_ms,2), reply.get('error'), flush=True)
            data['latency_summary'] = {key:dict(median=statistics.median(row[key] for row in data['latency']),
                max=max(row[key] for row in data['latency'])) for key in ('e2e_ms','brain_rpc_ms','brain_gpu_ms')}
            for key in ('infer_ms','total_ms'):
                values = [row['response']['asr'][key] for row in data['latency']]
                data['latency_summary']['asr_'+key] = dict(median=statistics.median(values), max=max(values))
            data['final_state'] = http('/state')
            pipeline.stop()
            worker.join(5)
            save('brain-calls.json', backend.calls)
    except BaseException:
        data['failure'] = traceback.format_exc()
        raise
    finally:
        signal.alarm(0)
        if pipeline:
            pipeline.stop()
        if server:
            server.shutdown()
            server.server_close()
        if worker:
            worker.join(5)
        try:
            cleanup(active)
            for _ in range(12):
                containers = cli('container','list','--json')
                apps = cli('app','list','--json')
                remaining = [row for row in containers if row['app_id'] in (ASR_ID, active.get('vision_id'))]
                save('containers-after.json', containers)
                save('apps-after.json', apps)
                if not remaining:
                    data['containers_stopped'] = True
                    break
                time.sleep(2)
            data['asr_billing_after'] = billing(ASR_ID, 'billing-asr-after.json')
            if active.get('vision_id'):
                data['vision_billing_after'] = billing(active['vision_id'], 'billing-vision-after.json')
            data['asr_incremental_metered_usd'] = data['asr_billing_after']['app_cost_usd']-bill_before['app_cost_usd']
            data['metered_usd'] = data['asr_incremental_metered_usd']+data.get('vision_billing_after',{}).get('app_cost_usd',0)
        except Exception:
            data['cleanup_or_billing_error'] = traceback.format_exc()
        finished.set()
        data.update(finished_at=time.time(), wall_s=time.time()-data['started_at'],
                    source_sha256_after=sha(SOURCE), source_unchanged=before_hash==sha(SOURCE))
        save('results.json', data)
        print('FINAL', json.dumps({k:v for k,v in data.items() if k in (
            'failure','cleanup_or_billing_error','wall_s','metered_usd','containers_stopped','source_unchanged','latency_summary')}), flush=True)


if __name__ == '__main__':
    main()
