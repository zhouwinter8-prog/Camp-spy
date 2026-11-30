"""Budget-checked, repeatable Vision acceptance: --cases FILE --out FILE."""
import argparse
import asyncio
import datetime
import json
import os
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
from eval.agent.acceptance import HERE, load_cases, run, summary
from eval.agent.run_budget import DEFAULT_LEDGER, reserve_run, settle

CLI = str(Path.home() / '.local/share/uv/tools/modal/bin/modal')


def stop_app(app_id, folder):
    if not app_id:
        return False
    response = subprocess.run([CLI, 'app', 'stop', '--yes', app_id],
                              capture_output=True, text=True, timeout=20)
    (folder / 'stop.log').write_text(response.stdout + response.stderr)
    for _ in range(10):
        response = subprocess.run([CLI, 'app', 'list', '--json'],
                                  capture_output=True, text=True, timeout=15)
        rows = [row for row in json.loads(response.stdout) if row['app_id'] == app_id]
        (folder / 'apps-final.json').write_text(json.dumps(rows, indent=2))
        if rows and rows[0]['state'] == 'stopped' and str(rows[0]['tasks']) == '0':
            return True
        time.sleep(2)
    return False


async def billing(app_id, folder):
    from modal.client import _Client
    from modal_proto import api_pb2
    from google.protobuf.timestamp_pb2 import Timestamp
    from google.protobuf.json_format import MessageToDict
    client = await _Client.from_env()
    now = datetime.datetime.now(datetime.timezone.utc)
    start = Timestamp()
    end = Timestamp()
    start.FromDatetime(now.replace(hour=0, minute=0, second=0, microsecond=0))
    end.FromDatetime(now + datetime.timedelta(days=1))
    request = api_pb2.WorkspaceBillingReportRequest(
        start_timestamp=start, end_timestamp=end, resolution='d', app_ids=[app_id])
    rows = [MessageToDict(row, preserving_proto_field_name=True) async for row in
            client.stub.WorkspaceBillingReport.unary_stream(request)]
    cost = sum(float(row.get('cost', 0)) for row in rows)
    (folder / 'billing.json').write_text(json.dumps(dict(
        at=now.isoformat(), app_id=app_id, rows=rows, cost_usd=cost), indent=2))
    return cost


class RunDeadline(BaseException):
    pass


def watch_preemptions(app_id,folder,active):
    log=(folder/'platform.log').open('w')
    proc=subprocess.Popen([CLI,'app','logs',app_id,'--timestamps'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
    active['log_process']=proc
    active['platform_preemptions']=0
    for line in proc.stdout:
        log.write(line);log.flush()
        if 'Container terminated due to preemption.' in line:
            active['platform_preemptions']+=1
            (folder/'platform-preemptions.json').write_text(json.dumps(dict(count=active['platform_preemptions'],max_retries=2)))
            if active['platform_preemptions']>2:
                active['preemption_limit']=True
                stop_app(app_id,folder)
                break
    log.close()


def remote_run(arguments, folder, receipt, active):
    os.chdir(ROOT.parent)
    from assistant.cloud.modal_worker import app, Vision
    active['app'] = app
    with app.run():
        active['app_id'] = app.app_id
        (folder / 'modal-app.json').write_text(json.dumps(dict(app_id=app.app_id)))
        threading.Thread(target=watch_preemptions,args=(app.app_id,folder,active),daemon=True).start()
        engine = Vision()
        engine.warmup.remote()
        retries=[]
        def dialogue(payload):
            if active.get('preemption_limit'):raise RunDeadline('platform preemption retry limit')
            from eval.agent.reliability import retry_preemptions
            try:return retry_preemptions(engine.dialogue.remote,payload,retries)
            finally:(folder/'preemptions.json').write_text(json.dumps(retries,indent=2))
        results = run(dialogue, cases_path=arguments.cases, out_path=arguments.out)
        statistics = summary(results)
        statistics['client_preemption_retries']=len(retries)
        statistics['platform_preemption_retries']=active.get('platform_preemptions',0)
        (folder / 'summary.json').write_text(json.dumps(statistics, indent=2))
        print(json.dumps(statistics), flush=True)


def finish_run(arguments, folder, receipt, active):
    app_id = active.get('app_id') or getattr(active.get('app'), 'app_id', None)
    stopped = stop_app(app_id, folder) if app_id else False
    proc=active.get('log_process')
    if proc and proc.poll() is None:proc.terminate()
    cost = None
    try:
        if app_id:
            code='import asyncio;from assistant.cloud.budget import billing;asyncio.run(asyncio.wait_for(billing('+repr(str(folder))+','+repr(app_id)+'),20))'
            response=subprocess.run([sys.executable,'-B','-c',code],cwd=ROOT,capture_output=True,text=True,timeout=25)
            if response.returncode:raise RuntimeError(response.stderr)
            cost=json.loads((folder/'billing.json').read_text())['app_cost_usd']
    except Exception:
        (folder / 'billing-error.log').write_text(traceback.format_exc())
    settle(receipt['id'], cost, stopped, arguments.ledger)
    (folder / 'finished.json').write_text(json.dumps(dict(
        app_id=app_id, stopped=stopped, cost_usd=cost, at=time.time()), indent=2))


def main(arguments):
    arguments.cases = arguments.cases.resolve()
    arguments.out = arguments.out.resolve()
    arguments.ledger = arguments.ledger.resolve()
    cases = load_cases(arguments.cases)
    receipt = reserve_run(cases, arguments.out, arguments.ledger)
    folder = arguments.out.parent / (arguments.out.stem + '-run-' + receipt['id'])
    folder.mkdir(parents=True)
    (folder / 'budget.json').write_text(json.dumps(receipt, indent=2))
    active = {}
    finished = threading.Event()
    def watchdog():
        if not finished.wait(receipt['hard_wall_s']):
            stop_app(active.get('app_id'), folder)
    threading.Thread(target=watchdog, daemon=True).start()
    def timeout(*_):
        raise RunDeadline('acceptance budget wall limit')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(receipt['hard_wall_s'])
    try:
        remote_run(arguments, folder, receipt, active)
    finally:
        signal.alarm(0)
        try:
            finish_run(arguments, folder, receipt, active)
        finally:
            finished.set()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, default=HERE / 'cases.json')
    parser.add_argument('--out', type=Path, default=HERE / 'real-agent2.json')
    parser.add_argument('--ledger', type=Path, default=DEFAULT_LEDGER)
    main(parser.parse_args())
