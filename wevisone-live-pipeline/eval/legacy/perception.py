"""OCR proposes candidates; independent crop OCR and neutral answers verify."""
import re

def clean(raw):
    return re.sub('<[^>]*>', '', raw).strip()

def restroom_text(text):
    return bool(re.search('厕|廁|洗手|卫生|衛生|\\bwc\\b|toilet', text, re.I))

def restroom_yes(raw):
    text = clean(raw)
    return bool(re.search('厕所|廁所|洗手间|卫生间|restroom|toilet|\\bwc\\b', text, re.I) and (not re.search('不是|没有|不确定|可能|看不清|并非|不清楚|无法|非厕所|\\bno\\b|\\bnot\\b|uncertain|cannot', text, re.I)))

def tea_candidate(text):
    return bool(re.search('雪|茶', text))

def tea_identity(ocr, answer):
    ocr, answer = (clean(ocr), clean(answer))
    if re.search('可能|不确定|看不清|无法|茶叶|茶葉|茶业|茶業|茶世家|八马', ocr + ' ' + answer):
        return None
    if not re.search('奶茶|茶饮|茶飲|饮品|飲品|卖茶|茶店', answer):
        return None
    for name in ['奈雪的茶', '喜茶', '茶百道']:
        if name in ocr and name in answer:
            return name
    return None

def analyze(im, kinds, predict, parse_predictions):
    w, h = im.size
    observations = []
    gates = {'description': 'disabled', 'restroom': 'not_requested', 'tea_candidates': 0}
    raw = predict(im, 'ocr', cap=768)
    for label, items in parse_predictions(raw, w, h).items():
        for item in items:
            if item['type'] == 'box':
                observations.append(dict(text=label, box=item['coords'], verified=False))
    if 'restroom' in kinds:
        tokens = [o['text'] for o in observations if restroom_text(o['text'])]
        gates.update(restroom='ocr_positive' if tokens else 'ocr_negative_skip', restroom_tokens=tokens)
        if tokens:
            raw = predict(im, 'referring', 'restroom sign', 128)
            boxes = [o['coords'] for v in parse_predictions(raw, w, h).values() for o in v if o['type'] == 'box']
            for b in boxes[:1]:
                x1, y1, x2, y2 = b
                if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h) or (x2 - x1) * (y2 - y1) > w * h * 0.15:
                    continue
                pad = max(8, int((x2 - x1) * 0.25))
                crop = im.crop((max(0, x1 - pad), max(0, y1 - pad), min(w, x2 + pad), min(h, y2 + pad)))
                crop = crop.resize((crop.width * 3, crop.height * 3))
                first = clean(predict(crop, 'freeform', '这是什么标识？请用一句话回答。', 96))
                if not restroom_yes(first):
                    gates['restroom'] = 'first_answer_negative_skip_second'
                    break
                second = clean(predict(crop, 'freeform', '图中是什么标识？请用一句话回答。', 96))
                if restroom_yes(second):
                    observations.append(dict(text='厕所指示牌', box=b, verified=True, kind='restroom', evidence=[first, second]))
                    gates['restroom'] = 'verified'
                else:
                    gates['restroom'] = 'second_answer_negative'
    if 'tea' in kinds:
        candidates = [o for o in observations if not o.get('verified') and tea_candidate(o['text'])]
        gates['tea_candidates'] = len(candidates)
        for o in candidates[:2]:
            b = o['box']
            pad = 45
            crop = im.crop((max(0, b[0] - pad), max(0, b[1] - pad), min(w, b[2] + pad), min(h, b[3] + 180)))
            if crop.width < 1 or crop.height < 1:
                continue
            factor = min(3, 900 / max(crop.size))
            if factor > 1:
                crop = crop.resize((round(crop.width * factor), round(crop.height * factor)))
            raw = predict(crop, 'ocr', cap=384)
            labels = list(parse_predictions(raw, *crop.size))
            answer = clean(predict(crop, 'freeform', '请读出招牌文字，并说明是什么店。', 128))
            canonical = tea_identity(''.join(labels), answer)
            if canonical:
                observations.append(dict(text=canonical, box=b, verified=True, kind='tea', evidence=[raw, answer], candidate_text=o['text']))
                break
    return {'description': '', 'observations': observations, 'gates': gates}

def verify_candidates(im, kinds, predict, parse_predictions, candidates, fallback=False):
    """Only WeVisOne establishes identities; CPU text never fulfills intents."""
    w, h = im.size
    observations = []
    for o in candidates:
        b = o['box']
        if not (0 <= b[0] < b[2] <= w and 0 <= b[1] < b[3] <= h):
            continue
        crop = im.crop((max(0, b[0] - 45), max(0, b[1] - 45), min(w, b[2] + 45), min(h, b[3] + 180)))
        factor = min(3, 900 / max(crop.size))
        if factor > 1:
            crop = crop.resize((round(crop.width * factor), round(crop.height * factor)))
        if tea_candidate(o['text']) and 'tea' in kinds:
            raw = predict(crop, 'ocr', cap=384)
            answer = clean(predict(crop, 'freeform', '请读出招牌文字，并说明是什么店。', 128))
            name = tea_identity(''.join(parse_predictions(raw, *crop.size)), answer)
            if name:
                observations.append(dict(text=name, box=b, verified=True, kind='tea', evidence=[raw, answer]))
    if 'restroom' in kinds and (fallback or any((restroom_text(o['text']) for o in candidates))):
        raw = predict(im, 'referring', 'restroom sign', 128)
        boxes = [o['coords'] for v in parse_predictions(raw, w, h).values() for o in v if o['type'] == 'box']
        for b in boxes[:1]:
            x1, y1, x2, y2 = b
            if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h) or (x2 - x1) * (y2 - y1) > w * h * 0.15:
                continue
            pad = max(8, int((x2 - x1) * 0.25))
            crop = im.crop((max(0, x1 - pad), max(0, y1 - pad), min(w, x2 + pad), min(h, y2 + pad)))
            crop = crop.resize((crop.width * 3, crop.height * 3))
            first = clean(predict(crop, 'freeform', '这是什么标识？请用一句话回答。', 96))
            if not restroom_yes(first):
                continue
            second = clean(predict(crop, 'freeform', '图中是什么标识？请用一句话回答。', 96))
            if restroom_yes(second):
                observations.append(dict(text='厕所指示牌', box=b, verified=True, kind='restroom', evidence=[first, second]))
    return dict(description='', observations=observations, gates=dict(cpu_candidates=len(candidates), icon_fallback=fallback))
