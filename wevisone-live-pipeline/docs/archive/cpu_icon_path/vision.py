from assistant.config import CONFIG
'WeVisOne reads/localizes; a separate pure-text model supplies every category.'
import re
from assistant.understanding.text_classifier import confirmation_supported
from assistant.perception.board_icon import ICON_PROMPT
from assistant.perception.icon_split import split_icons, vlm_text_boxes

def normalize_reading(labels, classification, raw='', kind='text'):
    text = ' '.join((s.strip() for s in labels if s.strip()))
    cat = classification.get('category', '未知')
    if cat == '未知' and classification.get('classification_certain', classification.get('vote_agreement', True)) is False:
        cat = classification.get('candidate_category', '未知')
    reflection = bool(re.search('镜像|倒影|镜面|反转|mirror|reflection', text, re.I))
    known = bool(text) and cat != '未知' and (not reflection) and (not re.search('看不清|不确定|无法|没有|不是|不清楚|可能|unknown', text, re.I))
    return dict(confirmable=known and classification.get('classification_certain', classification.get('vote_agreement', True)) and confirmation_supported(text, cat, kind), canonical_name=text if known else '', category=cat, status='verified' if known else 'uncertain', confidence=classification.get('confidence', 0.0) if known else 0.0, reflection=reflection, direction='直行' if re.search('↑|向上|直行|向前|上箭头', text) else '右转' if re.search('→|向右|右转', text) else '左转' if re.search('←|向左|左转', text) else '未知', evidence=dict(ocr_labels=labels, ocr_raw=raw, classification=classification), reason='visual transcription + separate text classifier; no VLM shop-category question')

def read_batch(engine, jobs):
    import io
    import time
    from PIL import Image
    from wevisone_vl.prompts import build_prompt
    from wevisone_vl.visualization import parse_predictions
    jobs = [dict(j, role='board_icon' if j.get('icon_candidate') else 'ocr') for j in jobs]
    images = [Image.open(io.BytesIO(j['jpeg'])).convert('RGB') for j in jobs]
    prompts = [build_prompt('ocr', '', image_size=im.size) if j.get('kind') != 'object' else ICON_PROMPT for j, im in zip(jobs, images)]
    begin = time.time()
    raw = engine.predict_batch(images, task='freeform', prompt=prompts, max_new_tokens=CONFIG['models']['max_new_tokens'], temperature=0, repetition_penalty=CONFIG['models']['repetition_penalty'], decode_matting=False)
    end = time.time()
    readings = []
    for job, im, result, prompt in zip(jobs, images, raw, prompts):
        labels = list(parse_predictions(result.response, *im.size))
        if job.get('kind') == 'object' and (not labels):
            value = re.sub('<[^>]+>', '', result.response).strip()
            if value:
                labels = [value]
        readings.append(dict(track_id=job['track_id'], kind=job.get('kind', 'text'), role=job['role'], board_id=job.get('board_id'), labels=labels, text=' '.join(labels), raw=result.response, prompt=prompt))
    return dict(readings=readings, calls=[dict(task='visual_transcription', batch_size=len(jobs), started_at=begin, finished_at=end, prompts=prompts, responses=[r.response for r in raw], roles=[j['role'] for j in jobs], allocation='shared batch duration allocated by image slots; not independent timings', precise_gpu_seconds=(end - begin) * sum((j['role'] != 'board_icon' for j in jobs)) / len(jobs), icon_question_gpu_seconds=(end - begin) * sum((j['role'] == 'board_icon' for j in jobs)) / len(jobs))], gpu_seconds=end - begin)

def infer_batch(engine, jobs, classifier):
    return gpu_batch(engine, jobs, [], classifier)

def gpu_batch(engine, jobs, texts, classifier):
    r = read_batch(engine, jobs) if jobs else dict(readings=[], calls=[], gpu_seconds=0.0)
    candidates = []
    for job, reading in zip(jobs, r['readings']):
        if not job.get('icon_question'):
            continue
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(job['jpeg']))
        rows = vlm_text_boxes(reading['raw'], *im.size) + job.get('text_boxes', [])
        split = split_icons(job['jpeg'], rows, job.get('board_crop_box'))
        for index, candidate in enumerate(split['candidates']):
            candidates.append(dict(job, jpeg=candidate['jpeg'], kind='object', icon_candidate=True, candidate_index=index, icon_box=candidate['box']))
    if candidates:
        icons = read_batch(engine, candidates)
        r['readings'] += icons['readings']
        r['calls'] += icons['calls']
        r['gpu_seconds'] += icons['gpu_seconds']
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
