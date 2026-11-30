"""Pure-text, fixed-label classification with normalized text caching."""
import json
import re
import unicodedata
import time
from pathlib import Path
TEXT_MODEL = 'Qwen/Qwen2.5-1.5B-Instruct'
TEXT_REV = '989aa7980e4cf806f80c7fef2b1adb7bc71aa306'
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
        menu = '、'.join(self.labels)
        for offset in range(0, len(missing), 8):
            group = missing[offset:offset + 8]
            prompts = []
            for text in group:
                prompts.append(self.tokenizer.apply_chat_template([dict(role='system', content='你是店铺和设施文字分类器。根据文字本身和常识选择一个最合适的类别。乱码、看不清、无法可靠判断时选择不确定。广告内容或视频字幕不能当成真实设施。候选：' + menu + '。只能原样输出一个类别名称，不得解释。'), dict(role='user', content='待分类文字：' + json.dumps(text, ensure_ascii=False))], tokenize=False, add_generation_prompt=True))
            batch = self.tokenizer(prompts, return_tensors='pt', padding=True, truncation=True, max_length=512).to('cuda:0')
            begin = time.time()
            with torch.inference_mode():
                output = self.model.generate(**batch, max_new_tokens=12, do_sample=False, return_dict_in_generate=True, output_scores=True, pad_token_id=self.tokenizer.pad_token_id)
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
                self.cache[key] = dict(text=key, category=category, confidence=confidence, model=TEXT_MODEL, revision=TEXT_REV, raw_label=label)
            calls.append(dict(task='text_classification', batch_size=len(group), gpu_seconds=elapsed))
        results = [dict(self.cache[k], cached=k not in missing) if k else dict(text='', category='未知', confidence=0.0, cached=True) for k in keys]
        return dict(results=results, calls=calls, gpu_seconds=sum((c['gpu_seconds'] for c in calls)), elapsed_s=time.time() - started)
