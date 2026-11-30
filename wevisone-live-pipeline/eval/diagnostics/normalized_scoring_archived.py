"""Pure-text, fixed-label classification with normalized text caching."""
import json
import re
import unicodedata
import time
from pathlib import Path
TEXT_MODEL = 'Qwen/Qwen3-4B-Instruct-2507'
TEXT_REV = 'cdbee75f17c01a7cc42f958dc650907174af0554'
CLASSIFICATION_THRESHOLD = 0.0
CLASSIFICATION_MARGIN = 0.0
TAXONOMY = json.loads((Path(__file__).resolve().parents[2] / 'assistant/understanding/taxonomy.json').read_text())

def text_key(text):
    return re.sub('\\s+', ' ', unicodedata.normalize('NFKC', text)).strip().lower()

class TextClassifier:

    def __init__(self, path='/opt/text-model'):
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM
        self.tokenizer = AutoTokenizer.from_pretrained(path, padding_side='left')
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token_id = self.tokenizer.eos_token_id
        self.model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, device_map={'': 'cuda:0'}, attn_implementation='sdpa').eval()
        self.labels = [c for c in TAXONOMY if c != '未知'] + ['不确定']
        self.cache = {}

    def classify(self, texts):
        import torch
        started = time.time()
        keys = [text_key(t) for t in texts]
        missing = list(dict.fromkeys((k for k in keys if k and k not in self.cache)))
        calls = []
        labels = sorted(self.labels)
        suffixes = [self.tokenizer.encode(label, add_special_tokens=False) for label in labels]
        menu = '、'.join((label + '（' + TAXONOMY.get(label, {}).get('definition', '无法可靠判断') + '）' for label in labels))
        for key in missing:
            prefix = self.tokenizer.apply_chat_template([dict(role='system', content='你是店铺和设施文字分类器。根据文字与常识选择最合适的类别；乱码、广告或无法判断时选择不确定。候选：' + menu + '。只输出一个类别名。'), dict(role='user', content='待分类文字：' + json.dumps(key, ensure_ascii=False))], tokenize=False, add_generation_prompt=True)
            prefix = self.tokenizer.encode(prefix, add_special_tokens=False)
            sequences = [prefix + tokens for tokens in suffixes]
            length = max(map(len, sequences))
            ids = torch.full((len(labels), length), self.tokenizer.pad_token_id, dtype=torch.long, device='cuda:0')
            attention = torch.zeros_like(ids)
            for row, seq in enumerate(sequences):
                ids[row, length - len(seq):] = torch.tensor(seq, device='cuda:0')
                attention[row, length - len(seq):] = 1
            begin = time.time()
            keep = max(map(len, suffixes)) + 1
            with torch.inference_mode():
                output = self.model(input_ids=ids, attention_mask=attention, use_cache=False, logits_to_keep=keep)
                logits = output.logits.float().log_softmax(-1)
                values = []
                for row, tokens in enumerate(suffixes):
                    start = keep - len(tokens) - 1
                    value = sum((logits[row, start + i, token] for i, token in enumerate(tokens))) / len(tokens)
                    values.append(value)
                scores = torch.stack(values)
                probabilities = torch.softmax(scores, dim=0)
            torch.cuda.synchronize()
            elapsed = time.time() - begin
            probs = {label: float(v) for label, v in zip(labels, probabilities)}
            logs = {label: float(v) for label, v in zip(labels, scores)}
            decision = score_decision(probs, CLASSIFICATION_THRESHOLD, CLASSIFICATION_MARGIN)
            self.cache[key] = dict(text=key, **decision, label_probabilities=probs, label_log_scores=logs, model=TEXT_MODEL, revision=TEXT_REV, method='mean continuation log probability; cross-label softmax; one teacher-forced forward', threshold=CLASSIFICATION_THRESHOLD, margin_threshold=CLASSIFICATION_MARGIN)
            calls.append(dict(task='text_classification', batch_size=len(labels), unique_texts=1, gpu_seconds=elapsed))
        results = [dict(self.cache[k], cached=k not in missing) if k else dict(text='', category='未知', confidence=0.0, cached=True) for k in keys]
        return dict(results=results, calls=calls, gpu_seconds=sum((c['gpu_seconds'] for c in calls)), elapsed_s=time.time() - started)

def score_decision(probabilities, threshold, margin):
    ordered = sorted(probabilities.items(), key=lambda x: (-x[1], x[0]))
    label, prob = ordered[0]
    gap = prob - ordered[1][1]
    certain = prob >= threshold and gap >= margin and (label != '不确定')
    candidate = label if label != '不确定' else '未知'
    return dict(category=candidate if certain else '未知', candidate_category=candidate, confidence=prob, margin=gap, classification_certain=certain)

def confirmation_supported(text, category, kind='text'):
    """A bare unfamiliar short name is a hint, never semantic confirmation."""
    if category == '未知':
        return False
    if kind == 'object':
        return any((w in text.lower() for w in TAXONOMY.get(category, {}).get('descriptors', [])))
    normalized = re.sub('[^\\w\\u4e00-\\u9fff]', '', text.lower())
    explicit = any((w in normalized for w in TAXONOMY.get(category, {}).get('descriptors', [])))
    if category == '奶茶店' and '茶' in normalized and (not any((w in normalized for w in TAXONOMY['茶叶店']['descriptors']))):
        explicit = True
    competing = any((w in normalized for c, spec in TAXONOMY.items() if c != category for w in spec['descriptors']))
    return explicit or (len(normalized) > 4 and (not competing))
