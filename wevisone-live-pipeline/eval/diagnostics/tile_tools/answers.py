"""Task-directed prompts and strict, full-string parsing; no scene-specific category."""
import re,unicodedata
from assistant.understanding.text_classifier import TAXONOMY

def task_prompt(category):
    words=TAXONOMY[category]['descriptors']
    if not words:raise ValueError('Category has no generic descriptors')
    names='/'.join(words)
    return f'图中有没有【{names}】的标志？只回答：有+箭头方向 / 没有 / 看不清。箭头方向仅用：向上、向下、向左、向右、左上、右上、左下、右下、无箭头、方向不清。'

def parse_answer(raw):
    text=unicodedata.normalize('NFKC', raw).strip()
    # Keep all reference text in order; remove coordinate wrappers, not content.
    text=re.sub(r'<box>.*?(?:</box>|$)', '', text, flags=re.S)
    text=re.sub(r'<[^>]*>', '', text)
    text=''.join(c for c in text if not unicodedata.category(c).startswith('P') and not c.isspace())
    verdict='invalid'
    if text.startswith(('有没有','有无','有+箭头方向','有箭头方向')):
        pass  # Echoed question/answer template is not a positive observation.
    elif text.startswith(('没有','无')):verdict='no'
    elif text.startswith(('看不清','不清楚')):verdict='unclear'
    elif text.startswith('有'):verdict='yes'
    directions={'左上':'左前','右上':'右前','左下':'左后','右下':'右后','向上':'直行','向下':'向后','向左':'左转','向右':'右转','左转':'左转','右转':'右转','直行':'直行','无箭头':'无箭头','方向不清':'未知','↑':'直行','↓':'向后','←':'左转','→':'右转','↖':'左前','↗':'右前','↙':'左后','↘':'右后'}
    direction=next((value for word,value in directions.items() if word in text), '未知')
    return dict(verdict=verdict,direction=direction if verdict=='yes' else None,text=text)
