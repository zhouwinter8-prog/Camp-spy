"""Model-evidence normalization without any scene-specific brand dictionary."""
import json
import re
import unicodedata
from itertools import combinations
from pathlib import Path
TAXONOMY = json.loads(Path(__file__).with_name('taxonomy.json').read_text())
QUESTION = '请读出招牌文字，并说明是什么店或标识。若是镜像倒影请指出。'
ICON_QUESTION = '这是什么标识？请用一句话说明图标和方向。'

def clean(s):
    return re.sub('<[^>]*>', '', re.sub('<box>.*?(?:</box>|$)', '', s, flags=re.S)).strip(' ,\n')

def norm(s):
    return re.sub('[^\\w\\u4e00-\\u9fff]', '', unicodedata.normalize('NFKC', s).lower())

def normalize_entity(labels, answer, kind='text'):
    text = clean(answer)
    joined = ''.join(labels)
    base = dict(canonical_name='', category='未知', confidence=0.0, status='uncertain', reflection=False, direction='直行' if re.search('直行|向前|向上|前方|上箭头', text) else '右转' if re.search('右转|向右', text) else '左转' if re.search('左转|向左', text) else '未知', evidence=dict(ocr_labels=labels, answer=answer))
    if re.search('镜像|倒影|镜面|反转|mirror|reflection', text, re.I):
        return dict(base, reflection=True, reason='model identifies reflected lettering')
    if not text or re.search('看不清|不确定|无法|可能|似乎|不是|没有|并非|不清楚', text):
        return dict(base, reason='uncertain or negative visual answer')
    category = '未知'
    for cat in list(dict.fromkeys(['茶叶店', '药店', '咖啡店', '厕所标识', '出口标识', '地铁入口', '自动取款机', '充电设施', '奶茶店', '餐厅', '健身房', '美发店', '运动场馆', '导向标识', '广告牌'] + list(TAXONOMY))):
        if any((d.lower() in text.lower() for d in TAXONOMY[cat]['descriptors'])):
            category = cat
            break
    if category == '未知':
        return dict(base, reason='model did not establish a supported category')
    if kind == 'object' and category in ['厕所标识', '出口标识', '地铁入口', '自动取款机', '充电设施', '洗手设施']:
        return dict(base, canonical_name=category, category=category, confidence=0.85, status='verified', reason='neutral crop answer confirms functional object')
    candidates = [s for s in labels if len(norm(s)) >= 2 and norm(s) in norm(text)]
    for n in range(2, min(4, len(labels)) + 1):
        for parts in combinations(labels, n):
            combined = ''.join(parts)
            if len(norm(combined)) >= 3 and norm(combined) in norm(text):
                candidates.append(combined)
    if not candidates:
        return dict(base, category=category, reason='fresh OCR and neutral answer lack shared readable identity')
    name = max(candidates, key=lambda x: len(norm(x)))
    return dict(base, canonical_name=name, category=category, confidence=0.85, status='verified', reason='fresh official OCR and neutral answer agree')

def infer_batch(engine, jobs):
    import io
    import time
    from PIL import Image
    from wevisone_vl.prompts import build_prompt
    from wevisone_vl.visualization import parse_predictions
    images = [Image.open(io.BytesIO(j['jpeg'])).convert('RGB') for j in jobs]
    prompts = [build_prompt('ocr', '', image_size=im.size) for im in images]
    questions = [ICON_QUESTION if j.get('kind') == 'object' else QUESTION for j in jobs]
    started = time.time()
    raw = engine.predict_batch(images + images, task='freeform', prompt=prompts + questions, max_new_tokens=112, temperature=0, repetition_penalty=1.05, decode_matting=False)
    finished = time.time()
    ocr = raw[:len(jobs)]
    answers = raw[len(jobs):]
    calls = [dict(task='mixed_ocr_vqa', batch_size=len(jobs), model_batch_size=len(raw), started_at=started, finished_at=finished, prompts=prompts + questions, responses=[r.response for r in raw])]
    results = []
    for j, im, o, a in zip(jobs, images, ocr, answers):
        labels = list(parse_predictions(o.response, *im.size))
        entity = normalize_entity(labels, a.response, j.get('kind', 'text'))
        entity['evidence'].update(ocr_raw=o.response, ocr_prompt=o.prompt, answer_prompt=a.prompt)
        results.append(dict(track_id=j['track_id'], entity=entity))
    return dict(results=results, calls=calls, started_at=started, finished_at=finished, gpu_seconds=finished - started, batch_size=len(jobs), model='WeVisOne 4B BF16')
