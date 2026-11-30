"""One read-only multi-run report; draft truth, original HUD acknowledgments."""
import argparse,copy,json,sqlite3,statistics
from pathlib import Path
from assistant.config import ROOT,CONFIG
from eval.metrics.reminders import evaluate_two_stage
from eval.metrics.objects import coarse_match
truth=json.loads((ROOT/'eval/truth/ground_truth.draft.json').read_text())
truth['reminder_target_ids']=['yoshinoya','nayuki','restroom']
def stats(a):
    a = sorted(a)
    return dict(n=len(a), p50=statistics.median(a) if a else None, p90=a[min(len(a) - 1, round((len(a) - 1) * 0.9))] if a else None)

def measure(folder, scale):
    data = json.loads((folder / 'evaluation-export.json').read_text())
    data = copy.deepcopy(data)
    for a in data['alerts']:
        if a.get('hud_wall_s') is not None:
            a['hud_source_ts'] = a['hud_wall_s'] / scale
    r = evaluate_two_stage(data, truth)['two_stage']
    db = sqlite3.connect(f'file:{folder}/memory.sqlite?mode=ro', uri=True)
    events = [(k, json.loads(p)) for k, p in db.execute('select type,payload from events')]
    db.close()
    waits = [p['wait_s'] for k, p in events if k == 'gpu_dispatch' and p.get('channel') == 'realtime']
    scope = 'all realtime jobs'
    if not waits:
        waits = [p['wait_s'] for k, p in events if k == 'schedule_started']
        scope = 'precise only (old instrumentation)'
    tracks = {t['track_id']: t for t in data['tracks']}
    camera = [p for k, p in events if k == 'camera_displayed']
    highlights = {}
    for g in truth['objects']:
        if g['id'] not in truth['reminder_target_ids']:
            continue
        found = []
        for p in camera:
            ts = p.get('source_ts')
            if ts is None:
                continue
            tf = next((f for f in g['frames'] if abs(f['source_ts'] - ts) < 0.26), None)
            if not tf:
                continue
            for tid in p.get('highlight_ids', []):
                v = [v for v in tracks.get(tid, {}).get('views', []) if 0 <= ts - v['source_ts'] <= 1.5]
                if v and coarse_match(v[-1].get('board_box',v[-1]['box']), tf['box']):
                    found.append(ts)
        highlights[g['id']] = found
    for t in r['targets']:
        for stage in ['hint', 'confirm']:
            latency = t[stage]['latency_s']
            t[stage]['wall_latency_s'] = None if latency is None else latency * scale
        t['current_frame_highlights'] = highlights[t['id']]
    split = None
    legacy = dict(precise_including_classifier=sum((p.get('gpu_seconds', 0.0) for k, p in events if k == 'schedule_batch_complete')), icon=sum((p.get('gpu_seconds', 0.0) for k, p in events if k == 'grounding')))
    legacy['external_classifier'] = data['gpu_seconds'] - legacy['precise_including_classifier'] - legacy['icon']
    if (folder / 'gpu-service.json').exists():
        split = dict(precise=0.0, classification=0.0, icon=0.0, unattributed=0.0)
        for batch in json.loads((folder / 'gpu-service.json').read_text()):
            if 'objects' in batch:
                split['icon'] += batch['gpu_seconds']
                continue
            used = 0.0
            for call in batch.get('calls', []):
                cost = call.get('gpu_seconds', call.get('finished_at', 0) - call.get('started_at', 0))
                used += cost
                split['classification' if call['task'] == 'text_classification' else 'precise'] += cost
            split['unattributed'] += batch['gpu_seconds'] - used
    return dict(two_stage=r, gpu_seconds=data['gpu_seconds'], gpu_split=split, legacy_split=legacy, queue_wait=stats(waits), queue_scope=scope, expired=sum((k == 'realtime_expired' for k, p in events)), scans=sum((k == 'cpu_scan' for k, p in events)), frames=sum((k == 'frame_received' for k, p in events)), highlight_receipts=sum((bool(p.get('highlight_ids')) for p in camera)), camera_receipts=len(camera), icon_calls=sum((k == 'grounding' for k, p in events)))


def gpu_split(folder):
    split=dict(precise=0.,icon_questions=0.,blind=0.,board_ground=0.,classification=0.)
    for batch in json.loads((folder/'gpu-service.json').read_text()):
        if 'objects' in batch:
            split['board_ground' if 'candidates' in batch else 'blind']+=batch['gpu_seconds']
            continue
        for call in batch.get('calls',[]):
            if call['task']=='text_classification':
                split['classification']+=call['gpu_seconds']
            else:
                duration=call.get('finished_at',0)-call.get('started_at',0)
                split['precise']+=call.get('precise_gpu_seconds',duration)
                split['icon_questions']+=call.get('icon_question_gpu_seconds',0.)
    return split

def named_metrics(folder,scale):
    data=copy.deepcopy(json.loads((folder/'evaluation-export.json').read_text()))
    db=sqlite3.connect(f'file:{folder}/memory.sqlite?mode=ro',uri=True)
    rules={i:json.loads(rule) for i,rule in db.execute('select id,rule from intents')}
    db.close()
    from assistant.intents.matching import entity_matches
    changed=[]
    for a in data['alerts']:
        rule=rules.get(a.get('intent'),{})
        if rule.get('canonical_contains') and entity_matches(a,rule):
            target=next((g for g in truth['objects'] if entity_matches(dict(category=g['category'],canonical_name=g.get('canonical_name') or ''),rule)),None)
            if target and a['category']!=target['category']:
                changed.append(dict(alert_id=a['alert_id'],name=a['canonical_name'],predicted_category=a['category'],truth_category=target['category']))
                a['category']=target['category']
        if a.get('hud_wall_s') is not None:
            a['hud_source_ts']=a['hud_wall_s']/scale
    return evaluate_two_stage(data,truth)['two_stage'],changed

def compare(folders,scale):
    results={}
    for folder in folders:
        r=measure(folder,scale)
        r['gpu_split']=gpu_split(folder)
        r['name_task_metrics'],r['name_task_category_errors']=named_metrics(folder,scale)
        results[str(folder)]=r
    return dict(truth='draft',slowdown=scale,runs=results,
                accounting='Shared visual batch costs split by image slots; not separate independent timings. Name-task metrics ignore classifier category only for literal name intent matches; strict historical metrics retained separately.')

def markdown(result):
    runs=list(result['runs'].items())
    lines=['# 多轮对比（草稿真值）','','| 指标 | '+' | '.join(Path(p).parent.name+'/'+Path(p).name for p,_ in runs)+' |',
           '|---|'+'---:|'*len(runs)]
    def num(v):return '无' if v is None else f'{v:.2f}'
    for index,label in enumerate(['吉野家','奈雪','厕所']):
        for stage,title in [('hint','提示'),('confirm','确认')]:
            values=[]
            for _,r in runs:
                s=r['name_task_metrics']['targets'][index][stage]
                v=s['at'];values.append(num(v)+' / '+num(None if v is None else v*result['slowdown']))
            lines.append('| '+label+title+'（源秒/墙钟秒） | '+' | '.join(values)+' |')
        lines.append('| '+label+'确认在离开前 | '+' | '.join('是' if r['name_task_metrics']['targets'][index]['confirm']['before_departure'] else '否' for _,r in runs)+' |')
        lines.append('| '+label+'当前框高亮回执数 | '+' | '.join(str(len(r['two_stage']['targets'][index]['current_frame_highlights'])) for _,r in runs)+' |')
    lines.append('| 错确认（名称任务口径） | '+' | '.join(str(r['name_task_metrics']['wrong_confirmations']) for _,r in runs)+' |')
    lines.append('| 错确认（旧类别严格口径） | '+' | '.join(str(r['two_stage']['wrong_confirmations']) for _,r in runs)+' |')
    lines.append('| GPU总秒 | '+' | '.join(num(r['gpu_seconds']) for _,r in runs)+' |')
    for key,label in [('precise','精读'),('icon_questions','图标问句'),('blind','盲扫'),('board_ground','导向定位与核验'),('classification','分类')]:
        lines.append('| '+label+'GPU秒 | '+' | '.join(num(r['gpu_split'][key]) for _,r in runs)+' |')
    lines.append('| 等待p50/p90墙钟秒 | '+' | '.join(num(r['queue_wait']['p50'])+' / '+num(r['queue_wait']['p90']) for _,r in runs)+' |')
    return '\n'.join(lines)+'\n'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',nargs='+',type=Path)
    p.add_argument('--slowdown',type=float,default=CONFIG['input']['slowdown'])
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    result=compare([f.resolve() for f in a.runs],a.slowdown)
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (a.out/'comparison.md').write_text(markdown(result))
    print(a.out/'comparison.md')
if __name__=='__main__':main()
