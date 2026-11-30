"""One capacity estimator using saved work and current configuration. No models."""
import argparse,json
from pathlib import Path
from assistant.config import CONFIG
from eval.report import gpu_split

def estimate(baseline,icon_diagnostic):
    previous=gpu_split(baseline)
    icon=json.loads(icon_diagnostic.read_text())
    questions=sum(c['finished_at']-c['started_at'] for c in icon['calls'] if c['task']=='visual_transcription')
    split=dict(precise=previous['precise'],icon_questions=questions,
               blind=previous['blind'] if CONFIG['icons']['blind_enabled'] else 0.,classification=previous['classification'])
    measured=sum(split.values())
    total=measured*CONFIG['budget']['preflight_margin']
    return dict(passes=total<CONFIG['budget']['gpu_limit_s'],estimated_gpu_seconds=total,
                measured_workload_gpu_seconds=measured,split=split,threshold=CONFIG['budget']['gpu_limit_s'],
                uncertainty_multiplier=CONFIG['budget']['preflight_margin'],
                inputs=dict(baseline=str(baseline),icon_diagnostic=str(icon_diagnostic)),
                assumptions=['Same single-vote models, input and taxonomy definitions; retain previous precise/classification load.','All saved icon slots charged; no speculative early-completion savings.'])

def estimate_ground(baseline,diagnostic):
    import statistics
    previous=gpu_split(baseline)
    records=json.loads(diagnostic.read_text())
    costs=[r['result']['gpu_seconds'] for r in records if r['positive_window'] and r['triggered']]
    if not costs:raise ValueError('No measured board-triggered costs')
    mean=statistics.mean(costs)
    # Old CPU split questions disappear; preserve all A2 reading/classifier cost.
    text=previous['precise']+previous['classification']
    margin=CONFIG['budget']['preflight_margin'];limit=CONFIG['budget']['gpu_limit_s']
    scenarios=[dict(requests=n,ground_gpu_seconds=n*mean,measured_workload_gpu_seconds=text+n*mean,estimated_gpu_seconds=(text+n*mean)*margin) for n in (7,10)]
    upper=scenarios[-1]
    return dict(passes=upper['estimated_gpu_seconds']<limit,estimated_gpu_seconds=upper['estimated_gpu_seconds'],measured_workload_gpu_seconds=upper['measured_workload_gpu_seconds'],threshold=limit,uncertainty_multiplier=margin,split=dict(precise=previous['precise'],classification=previous['classification'],board_ground=upper['ground_gpu_seconds']),measured_ground_mean_s=mean,measured_ground_min_s=min(costs),measured_ground_max_s=max(costs),measured_ground_frames=len(costs),scenarios=scenarios,removed_cpu_icon_gpu_seconds=previous['icon_questions'],inputs=dict(baseline=str(baseline),ground_diagnostic=str(diagnostic)),assumptions=['RESTORE-GROUND planning range: 7-10 full-frame ground+verification requests; use upper scenario.','Use measured mean across ALL triggered positive-window frames, not only short successful frames.','Retain configured 20% preflight margin and all A2 precise/classification cost.','Latest-frame coalescing may save work; do not assume exact success-frame selection or savings before live execution.'])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path)
    diagnostics=p.add_mutually_exclusive_group(required=True)
    diagnostics.add_argument('--icon-diagnostic',type=Path)
    diagnostics.add_argument('--ground-diagnostic',type=Path)
    diagnostics.add_argument('--merged-workload',type=Path)
    p.add_argument('--merged-offline',type=Path)
    p.add_argument('--merged-classification',type=Path)
    p.add_argument('--slowdown',type=float,default=1.0)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    if a.merged_workload:
        if not a.merged_offline or not a.merged_classification:p.error('merged workload requires offline and classification evidence')
        r=estimate_merged(a.merged_workload,a.merged_offline,a.merged_classification,a.slowdown)
    else:
        if not a.baseline:p.error('baseline required for historical estimators')
        r=estimate_ground(a.baseline,a.ground_diagnostic) if a.ground_diagnostic else estimate(a.baseline,a.icon_diagnostic)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if not r['passes']:raise SystemExit(2)

def estimate_merged(workload_path, offline_path, classification_path, scale=1.0):
    """Single shared model service demand; use measured calls, never old WeVis timings."""
    import statistics
    workload=json.loads(Path(workload_path).read_text())
    rows=json.loads(Path(offline_path).read_text())
    extra=json.loads(Path(classification_path).read_text())['result']
    from assistant.understanding.text_classifier import text_key
    costs={}
    for result in [r['result'] for r in rows if r['section']=='C']+[extra]:
        for c in result['calls']:
            costs[text_key(c['text'])]=c.get('wall_seconds',c['gpu_seconds'])
    missing=[t for t in workload['texts'] if t not in costs]
    if missing:raise ValueError('Unmeasured classifications: '+str(missing))
    precise=statistics.median(r['result']['gpu_seconds'] for r in rows if r['section']=='B_crop')*workload['precision_tracks']
    board=statistics.mean(r['result']['gpu_seconds'] for r in rows if r['section']=='A2')*workload.get('candidate_board_regions',workload['candidate_board_frames'])
    # Total GPU service is conservative on admitted work, with additional per-batch processing/RPC allowance.
    classification=sum(costs[t] for t in workload['texts'])
    dispatch=(workload['precision_tracks']+workload.get('candidate_board_regions',workload['candidate_board_frames'])+(len(workload['texts'])+3)//4)*.05
    split=dict(precise=precise,classification=classification,board=board,dispatch_allowance=dispatch)
    total=sum(split.values())*CONFIG['budget']['preflight_margin']
    threshold=min(CONFIG['budget']['gpu_limit_s'],CONFIG['input']['duration_s']*scale*CONFIG['scheduler']['gpu_seconds_per_minute']/60)
    small=json.loads(Path(workload['source']).read_text())
    cpu=statistics.median(r['seconds'] for r in small['ocr'] if r['config']=='1920' and r['source']=='main')
    interval=CONFIG['input']['frame_interval_s']*scale
    return dict(passes=total<threshold and cpu<interval,estimated_gpu_seconds=total,threshold=threshold,scale=scale,split=split,cpu_scan_median_s=cpu,input_interval_s=interval,cpu_passes=cpu<interval,uncertainty_multiplier=CONFIG['budget']['preflight_margin'],workload=workload,assumptions=['Shared serial model: no assumed batch acceleration; every admitted text charged once, every task-relevant low-confidence track once.','All current-board candidate frames charged using mean over ALL frozen positive/negative A2 costs; no success-frame selection savings.','50ms dispatch allowance per image request / batch of four classifications, plus 20% uncertainty.','GPU threshold is min(configured ceiling, configured 54 GPU-seconds/minute over paced input); CPU must sustain frame interval.','1920/4-core saved OCR is a planning measurement, not a new live result.'])

if __name__=='__main__':main()
