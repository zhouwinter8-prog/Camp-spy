"""One shared Qwen3-VL model for every GPU role. No second set of weights."""
import io
import json
import re
import time
from pathlib import Path

MODEL = 'Qwen/Qwen3-VL-4B-Instruct'
REVISION = 'ebb281ec70b05090aa6165b016eac8ec08e71b17'
OCR_PROMPT = '只读出图中可见文字，输出JSON字符串数组。不要坐标、说明或推测；看不清输出[]。'
BOARD_PROMPT = '图中有没有{target}的标志？有的话箭头指向哪？只回答 有/没有/看不清 和方向。'


def json_value(raw):
    raw = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw.strip())
    try:
        return json.loads(raw)
    except ValueError:
        match = re.search(r'\[[\s\S]*\]|\{[\s\S]*\}', raw)
        try:
            return json.loads(match[0]) if match else None
        except ValueError:
            return None


def reading(raw):
    parsed = json_value(raw)
    values = parsed if isinstance(parsed, list) else [parsed]
    labels = []
    for item in values:
        value = item.get('text_content', item.get('text')) if isinstance(item, dict) else item
        if isinstance(value, str) and value.strip() and not any(c in value for c in '{}[]`'):
            labels.append(value.strip())
    return labels


class QwenEngine:
    def __init__(self, path):
        import torch
        from transformers import Qwen3VLForConditionalGeneration, AutoProcessor
        if Path(path, '.ready').read_text().strip() != REVISION:
            raise RuntimeError('cached model revision mismatch')
        self.model = Qwen3VLForConditionalGeneration.from_pretrained(
            path, dtype=torch.bfloat16, device_map={'': 'cuda:0'}, attn_implementation='sdpa').eval()
        self.processor = AutoProcessor.from_pretrained(path, min_pixels=16384, max_pixels=2073600)
        self.tokenizer = self.processor.tokenizer

    def generate(self, prompt, image=None, max_tokens=96, messages=None):
        import torch
        wall_started = time.time()
        content = ([dict(type='image', image=image)] if image is not None else [])
        content.append(dict(type='text', text=prompt))
        messages = messages or [dict(role='user', content=content)]
        rendered = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.processor(text=[rendered], images=[image] if image is not None else None,
                                padding=True, return_tensors='pt').to('cuda:0')
        torch.cuda.synchronize()
        started = time.time()
        with torch.inference_mode():
            output = self.model.generate(**inputs, max_new_tokens=max_tokens, do_sample=False,
                                        pad_token_id=self.tokenizer.pad_token_id)
        torch.cuda.synchronize()
        raw = self.processor.batch_decode(output[:, inputs['input_ids'].shape[1]:],
                                           skip_special_tokens=True)[0]
        return dict(raw=raw, gpu_seconds=time.time()-started, wall_seconds=time.time()-wall_started, prompt=prompt)

    def generate_many(self, prompts, max_tokens=24):
        import torch
        started = time.time()
        rendered = [self.processor.apply_chat_template([dict(role='user', content=[dict(type='text', text=p)])], tokenize=False, add_generation_prompt=True) for p in prompts]
        # Decoder-only batches must left-pad; restore processor state afterwards.
        previous = self.tokenizer.padding_side
        self.tokenizer.padding_side = 'left'
        try:
            inputs = self.processor(text=rendered, padding=True, return_tensors='pt').to('cuda:0')
        finally:
            self.tokenizer.padding_side = previous
        torch.cuda.synchronize()
        gpu_start = time.time()
        with torch.inference_mode():
            output = self.model.generate(**inputs, max_new_tokens=max_tokens, do_sample=False, pad_token_id=self.tokenizer.pad_token_id)
        torch.cuda.synchronize()
        gpu = time.time()-gpu_start
        raw = self.processor.batch_decode(output[:, inputs['input_ids'].shape[1]:], skip_special_tokens=True)
        wall = time.time()-started
        return [dict(raw=r, gpu_seconds=gpu/len(prompts), wall_seconds=wall/len(prompts), batch_size=len(prompts)) for r in raw]

    def image_call(self, jpeg, prompt, max_tokens=96):
        from PIL import Image
        image = Image.open(io.BytesIO(jpeg)).convert('RGB')
        return self.generate(prompt, image, max_tokens)
