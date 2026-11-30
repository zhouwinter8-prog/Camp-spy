"""Replay captured model outputs for all turns; no new interpretation or GPU calls."""
import argparse
import hashlib
import json
from pathlib import Path

from eval.agent.acceptance import run, summary, load_cases


def replay(cases_path, recorded_path, output_path):
    recorded = json.loads(Path(recorded_path).read_text())
    if len(recorded)!=len(load_cases(cases_path)):raise ValueError('incomplete recording cannot be scored as a complete replay')
    turns = iter(turn for result in recorded for turn in result['prefix'] + [result])
    last={}
    def primary(context):
        if context.get('mode')=='recall':return '{}'
        if context.get('mode')=='confirmation':return last.get('confirmation','{}')
        turn = next(turns)
        if turn['input'] != context['input']:
            raise ValueError('replay input mismatch')
        raw=turn['model_raw']
        if raw is None:raise RuntimeError('recorded model failure')
        try:envelope=json.loads(raw) if isinstance(raw,str) else raw
        except ValueError:envelope={}
        last.clear()
        if isinstance(envelope,dict) and 'primary' in envelope:
            last.update(envelope)
            return envelope['primary']
        if isinstance(envelope,dict) and 'analysis' not in envelope:
            route=turn.get('model_route') or {}
            ops=[]
            refs=[]
            for old in envelope.get('actions',[]):
                item=dict(old);op=item.pop('action')
                if op=='clarify':refs=item.pop('options',[]);op='none'
                if op=='query_memory':op='query';item.setdefault('kind','observations')
                for k in ('key','source_text'):item.pop(k,None)
                ops.append(dict(op=op,**item))
            return dict(analysis=dict(type=route.get('domain','task'),referents=refs or route.get('options',[]),ambiguous=bool(refs or route.get('ambiguous')),conflict=bool(route.get('conflict')),confidence=route.get('confidence',.9)),actions=ops)
        return raw
    cached=[]
    def brain(context):
        if context.get('validation_error'):
            if not cached:raise ValueError('no recorded repair output')
            return cached[-1]
        value=primary(context);cached.append(value);return value
    results = run(brain, cases_path=cases_path, out_path=output_path)
    try:
        next(turns)
        raise ValueError('unconsumed recorded turn')
    except StopIteration:
        pass
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--cases', type=Path, required=True)
    parser.add_argument('--recorded', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    arguments = parser.parse_args()
    print(json.dumps(summary(replay(arguments.cases, arguments.recorded, arguments.out))))
