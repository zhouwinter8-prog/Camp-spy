from assistant.config import CONFIG
'One shared Qwen3-VL reads crops and classifies text.'
import re
from assistant.understanding.text_classifier import confirmation_supported

def normalize_reading(labels, classification, raw='', kind='text'):
    text = classification.get('canonical_name') or ' '.join((s.strip() for s in labels if s.strip()))
    cat = classification.get('category', '未知')
    if cat == '未知' and classification.get('classification_certain', classification.get('vote_agreement', True)) is False:
        cat = classification.get('candidate_category', '未知')
    reflection=bool(classification.get('reflection',False))
    return dict(confirmable=False,canonical_name=text,category=cat,status='uncertain',confidence=classification.get('confidence',0),reflection=reflection,direction='未知',evidence=dict(ocr_labels=labels,ocr_raw=raw,classification=classification),reason='unfiltered perception evidence; reminder policy decides')

def read_batch(engine, jobs):
    import time
    from assistant.understanding.qwen import OCR_PROMPT, reading
    readings, calls = [], []
    for job in jobs:
        started = time.time()
        response = engine.image_call(job['jpeg'], OCR_PROMPT, min(64, CONFIG['models']['max_new_tokens']))
        labels = reading(response['raw'])
        readings.append(dict(track_id=job['track_id'], kind=job.get('kind','text'), role='ocr', labels=labels, text=' '.join(labels), raw=response['raw'], prompt=OCR_PROMPT))
        calls.append(dict(task='visual_transcription',batch_size=1,started_at=started,finished_at=time.time(),gpu_seconds=response['gpu_seconds'],precise_gpu_seconds=response['gpu_seconds'],icon_question_gpu_seconds=0.,responses=[response['raw']]))
    return dict(readings=readings,calls=calls,gpu_seconds=sum(call['gpu_seconds'] for call in calls))

def infer_batch(engine, jobs, classifier):
    return gpu_batch(engine, jobs, [], classifier)

def gpu_batch(engine, jobs, texts, classifier):
    r = read_batch(engine, jobs) if jobs else dict(readings=[], calls=[], gpu_seconds=0.0)
    c = classifier.classify([a['text'] for a in r['readings']] + texts)
    n = len(r['readings'])
    r['results'] = []
    r['icon_results'] = []
    for a, v in zip(r['readings'], c['results'][:n]):
        entity = normalize_reading(a['labels'], v, a['raw'], a['kind'])
        entity['evidence'].update(role=a.get('role', 'ocr'), board_id=a.get('board_id'), prompt=a['prompt'])
        result = dict(track_id=a['track_id'], entity=entity, board_id=a.get('board_id'))
        r['icon_results' if a.get('role') == 'board_icon' else 'results'].append(result)
    for result in r['results']:
        result['entity']['evidence']['icon_entities'] = [a['entity'] for a in r['icon_results'] if a['track_id'] == result['track_id']]
    r['coarse_results'] = c['results'][n:]
    r['calls'] += c['calls']
    r['gpu_seconds'] += c['gpu_seconds']
    return r
