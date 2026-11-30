"""Shared task-level cost ledger; each run reserves a conservative maximum first."""
import contextlib
import fcntl
import json
import time
from pathlib import Path

DEFAULT_LEDGER = Path(__file__).with_name('budget-agent2.json')
RATE = .001
RESERVE = .10
LIMIT = .50


@contextlib.contextmanager
def locked_ledger(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = json.loads(path.read_text()) if path.exists() else dict(cap_usd=LIMIT, runs=[])
        yield ledger
        path.write_text(json.dumps(ledger, indent=2))


def reserve_run(cases, output, ledger_path=DEFAULT_LEDGER):
    calls = sum(1 + len(case.get('prefix', [])) for case in cases)
    estimate = 45 + calls * 3
    with locked_ledger(ledger_path) as ledger:
        spent = sum(run.get('cost_usd', run['reserved_usd']) for run in ledger['runs'])
        remaining = min(LIMIT, ledger['cap_usd']) - spent
        rate = max(.0007, ledger.get('conservative_rate_usd_per_s', RATE))
        reserve = max(.03, ledger.get('cleanup_reserve_usd', RESERVE))
        wall = min(360, int((remaining - reserve) / rate))
        if wall < estimate:
            raise RuntimeError(f'budget insufficient: {calls} calls, {estimate}s estimate, {wall}s available')
        run_id = str(time.time_ns())
        receipt = dict(id=run_id, started=time.time(), output=str(output),
                       expected_calls=calls, estimated_runtime_s=estimate,
                       estimated_compute_usd=estimate * rate,
                       conservative_rate_usd_per_s=rate, reserve_usd=reserve,
                       hard_wall_s=wall, reserved_usd=wall * rate + reserve,
                       status='reserved', metering_cap_usd=LIMIT)
        ledger['runs'].append(receipt)
    return receipt


def settle(run_id, cost, stopped, ledger_path=DEFAULT_LEDGER):
    with locked_ledger(ledger_path) as ledger:
        run = next(run for run in ledger['runs'] if run['id'] == run_id)
        if cost is not None and stopped:
            run['cost_usd'] = cost
        run['status'] = 'stopped' if stopped else 'stop_unconfirmed'
        run['finished'] = time.time()
