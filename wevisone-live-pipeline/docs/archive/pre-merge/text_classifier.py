from assistant.config import CONFIG
'Pure-text, fixed-label classification with normalized text caching.'
import json
import re
import unicodedata
import time
import random
from pathlib import Path
TEXT_MODEL = CONFIG.get('agent', {}).get('model', 'Qwen/Qwen3-4B-Instruct-2507')
TEXT_REV = 'cdbee75f17c01a7cc42f958dc650907174af0554'
TAXONOMY = json.loads(Path(__file__).with_name('taxonomy.json').read_text())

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
        for offset in range(0, len(missing), CONFIG['models']['classification_batch_size']):
            group = missing[offset:offset + CONFIG['models']['classification_batch_size']]
            prompts = []
            menus = []
            for text in group:
                labels = self.labels.copy()
                random.SystemRandom().shuffle(labels)
                menus.append(labels)
                menu = '、'.join((label + '（' + TAXONOMY.get(label, {}).get('definition', '无法可靠判断') + '）' for label in labels))
                prompts.append(self.tokenizer.apply_chat_template([dict(role='system', content='你是店铺和设施文字分类器。根据文字本身和常识选择一个最合适的类别。乱码、看不清、无法可靠判断时选择不确定。广告内容或视频字幕不能当成真实设施。候选：' + menu + '。只输出括号前的一个类别名称，不输出释义，不得解释。'), dict(role='user', content='待分类文字：' + json.dumps(text, ensure_ascii=False))], tokenize=False, add_generation_prompt=True))
            batch = self.tokenizer(prompts, return_tensors='pt', padding=True, truncation=True, max_length=CONFIG['models']['classification_max_length']).to('cuda:0')
            begin = time.time()
            with torch.inference_mode():
                output = self.model.generate(**batch, max_new_tokens=CONFIG['models']['classification_max_new_tokens'], do_sample=False, return_dict_in_generate=True, output_scores=True, pad_token_id=self.tokenizer.pad_token_id)
                generated = output.sequences[:, batch['input_ids'].shape[1]:]
                decoded = self.tokenizer.batch_decode(generated, skip_special_tokens=True)
                score = self.model.compute_transition_scores(output.sequences, output.scores, normalize_logits=True)
            torch.cuda.synchronize()
            elapsed = time.time() - begin
            for row, (key, raw) in enumerate(zip(group, decoded)):
                label = raw.strip().strip('。"\' ')
                n = max(1, int((generated[row] != self.tokenizer.pad_token_id).sum()))
                confidence = float(score[row, :n].mean().exp())
                category = label if label in self.labels and label != '不确定' else '未知'
                self.cache[key] = dict(text=key, category=category, confidence=confidence, model=TEXT_MODEL, revision=TEXT_REV, raw_label=label, menu=menus[row], method='single generation; independently shuffled menu')
            calls.append(dict(task='text_classification', batch_size=len(group), gpu_seconds=elapsed))
        results = [dict(self.cache[k], cached=k not in missing) if k else dict(text='', category='未知', confidence=0.0, cached=True) for k in keys]
        return dict(results=results, calls=calls, gpu_seconds=sum((c['gpu_seconds'] for c in calls)), elapsed_s=time.time() - started)

def confirmation_supported(text, category, kind='text'):
    """Category reminders require a generic descriptor in observed text/symbol reading."""
    if category == '未知':
        return False
    normalized = re.sub('[^\\w\\u4e00-\\u9fff]', '', text.lower())
    return any((re.sub('[^\\w\\u4e00-\\u9fff]', '', word.lower()) in normalized for word in TAXONOMY.get(category, {}).get('descriptors', [])))
