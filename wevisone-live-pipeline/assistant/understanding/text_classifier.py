"""Text classification by the single shared VL instance, cached by normalized text."""
import json
import re
import time
import unicodedata
from pathlib import Path
from assistant.understanding.qwen import MODEL as TEXT_MODEL, REVISION as TEXT_REV, json_value
LABELS = json.loads(Path(__file__).with_name('taxonomy.json').read_text())
INTENT_ALIASES=json.loads(Path(__file__).with_name('intent_aliases.json').read_text())
VISUAL_CUES=json.loads(Path(__file__).with_name('visual_cues.json').read_text())
TAXONOMY={name:dict(spec,descriptors=INTENT_ALIASES.get(name,[])) for name,spec in LABELS.items()}


def text_key(text):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', text)).strip().lower()


class TextClassifier:
    def __init__(self, engine):
        self.engine = engine
        self.cache = {}

    def classify(self, texts):
        menu = '、'.join(name+'（'+spec.get('definition','')+'）' for name,spec in TAXONOMY.items())
        pending = dict((text_key(t),t) for t in texts if text_key(t) not in self.cache)
        fresh, calls = {}, []
        items = list(pending.items())
        for offset in range(0,len(items),4):
            chunk = items[offset:offset+4]
            prompts = ['优先参考以下类别，也允许输出合适的新类别：'+menu+'。无法确定选未知，但仍保留可读的原始实体名。同时提取可见的实体名，剔除混杂的孤立噪声与广告，不得补字或创造名称。只输出JSON：{"category":"类别名","name":"原文内的名字"}。待分类文字：'+json.dumps(t,ensure_ascii=False) for _,t in chunk]
            responses = self.engine.generate_many(prompts,max_tokens=64) if hasattr(self.engine,'generate_many') else [self.engine.generate(p,max_tokens=64) for p in prompts]
            for (key,text),response in zip(chunk,responses):
                parsed = json_value(response['raw'])
                label = parsed.get('category') if isinstance(parsed,dict) else None
                allowed = {name+'（'+spec.get('definition','')+'）':name for name,spec in TAXONOMY.items()}
                if isinstance(label,str):label=allowed.get(label,label)
                category = label.strip() if isinstance(label,str) and 0<len(label.strip())<=40 else '未知'
                name=parsed.get('name','') if isinstance(parsed,dict) else ''
                source=''.join(text.split())
                # A model may delete OCR noise, never add an unseen spelling.
                normalized=''.join(str(name).split())
                it=iter(source)
                grounded=bool(normalized) and all(any(c==seen for seen in it) for c in normalized)
                name=str(name).strip() if grounded else text
                fresh[key] = dict(text=text,canonical_name=name,category=category,confidence=.9 if category!='未知' else 0.,raw_label=response['raw'],model=TEXT_MODEL,revision=TEXT_REV,parse_failed=not isinstance(label,str) or not label.strip())
                if not fresh[key]['parse_failed']:
                    self.cache[key] = fresh[key]
                calls.append(dict(task='text_classification',gpu_seconds=response['gpu_seconds'],text=text,response=response['raw'],wall_seconds=response.get('wall_seconds',response['gpu_seconds']),batch_size=response.get('batch_size',1)))
        seen = set()
        results = []
        for text in texts:
            key=text_key(text)
            cached = key not in fresh or key in seen
            results.append(dict(self.cache.get(key,fresh.get(key)),text=text,cached=cached))
            seen.add(key)
        return dict(results=results,calls=calls,gpu_seconds=sum(c['gpu_seconds'] for c in calls))

def confirmation_supported(text, category, kind='text'):
    """Optional visual word evidence; never a reminder admission requirement."""
    if category == '未知':
        return False
    normalized = re.sub('[^\\w\\u4e00-\\u9fff]', '', text.lower())
    return any((re.sub('[^\\w\\u4e00-\\u9fff]', '', word.lower()) in normalized for word in VISUAL_CUES.get(category, [])))
