"""Read-only three-way report. No replay inference."""
import json
import sys
import sqlite3
import statistics
import copy
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.diagnostics.two_stage import evaluate_two_stage
from eval.diagnostics.evaluate import coarse_match
truth = json.loads((ROOT / 'eval/ground_truth.draft.json').read_text())
truth['reminder_target_ids'] = ['yoshinoya', 'nayuki', 'restroom']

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
                if v and coarse_match(v[-1]['box'], tf['box']):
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

def main():
    folders = [ROOT / 'runtime/native-tasks/live', ROOT / 'runtime/slow15-fix/baseline', ROOT / 'runtime/slow15-fix/repaired']
    results = [measure(f, s) for f, s in zip(folders, [1, 1.5, 1.5])]
    out = ROOT / 'runtime/slow15-fix'
    (out / 'comparison.json').write_text(json.dumps(dict(status='draft truth', original=results[0], baseline=results[1], repaired=results[2]), ensure_ascii=False, indent=2))

    def num(v):
        return '未出现' if v is None else f'{v:.2f}'
    rows = []
    for idx, name in enumerate(['吉野家', '奶茶店（奈雪）', '厕所']):
        for stage, label in [('hint', '提示'), ('confirm', '确认')]:
            values = []
            for r in results:
                t = r['two_stage']['targets'][idx]
                a = t[stage]
                values.append(f"{num(a['latency_s'])} / {num(a['wall_latency_s'])}；离开前{('是' if a['before_departure'] else '否')}")
            rows.append((name + '→' + label, *values))
    for title, fn in [('三目标当前框高亮', lambda r: ' / '.join(('有' if t['current_frame_highlights'] else '未证实' for t in r['two_stage']['targets']))), ('错确认数', lambda r: str(r['two_stage']['wrong_confirmations'])), ('GPU 总秒', lambda r: num(r['gpu_seconds'])), ('GPU 精读 / 分类 / 图标', lambda r: '精读含内分类 ' + num(r['legacy_split']['precise_including_classifier']) + ' / 外分类 ' + num(r['legacy_split']['external_classifier']) + ' / ' + num(r['legacy_split']['icon']) if not r['gpu_split'] else ' / '.join((num(r['gpu_split'][k]) for k in ['precise', 'classification', 'icon']))), ('实时等待 p50 / p90（墙秒）', lambda r: f"{num(r['queue_wait']['p50'])} / {num(r['queue_wait']['p90'])}"), ('过期移出实时数', lambda r: str(r['expired'])), ('CPU扫描 / 输入帧', lambda r: f"{r['scans']} / {r['frames']}"), ('图标调用数', lambda r: str(r['icon_calls']))]:
        rows.append((title, *[fn(r) for r in results]))
    text = '# SLOW15-FIX 对照（草稿真值）\n\n延迟写作“源秒 / 墙钟秒”；未出现表示没有匹配的 HUD 回执。\n\n| 指标 | 原速上轮 | 放慢基线 | 放慢修复版 |\n|---|---|---|---|\n' + '\n'.join(('| ' + ' | '.join(row) + ' |' for row in rows))
    text += '\n\n注意：旧版队列等待只统计精读，修复版统计所有实时任务，不能直接视为同口径改善倍数；旧代码过期数为 0 表示未实施丢弃。高亮按当前帧位置与粗真值框匹配，未证实不等于绝对未显示。旧版慢速 HUD 源时间在报告中按墙钟÷1.5纠正。\n'
    f = folders[2] / 'text-evaluation.json'
    if f.exists():
        d = json.loads(f.read_text())
        a = d['cases']
        b = d['result']['results']
        n = d['dev_count']
        score = lambda lo, hi: sum((x['expected'] == y['category'] for x, y in zip(a[lo:hi], b[lo:hi])))
        text += f'\n文字分类：开发集 {score(0, n)}/{n}（历史 17/24），缓存留出文字 {score(n, len(a))}/{len(a) - n}。仅文字，没有跑留出视频；菜单每次随机，本次结果不代表统计稳定性。\n'
    (out / 'REPORT.md').write_text(text)
    print(text)
if __name__ == '__main__':
    main()
