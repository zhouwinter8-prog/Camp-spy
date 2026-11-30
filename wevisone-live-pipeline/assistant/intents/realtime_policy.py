from assistant.config import CONFIG
'Causal admission rules shared by live execution and cache preflight.'
from collections import deque
from dataclasses import dataclass
from PIL import ImageChops, ImageStat
from assistant.perception.tracking import normalize, edit_distance, text_similarity

@dataclass(frozen=True)
class IconConfig:
    window_s: float = CONFIG['icons']['window_s']
    gpu_fraction: float = CONFIG['icons']['gpu_fraction']
    reserve_s: float = CONFIG['icons']['reserve_s']
    max_candidates: int = CONFIG['icons']['max_candidates']
    change_threshold: float = CONFIG['icons']['change_threshold']

def changed(previous, current, threshold=0.055):
    if previous is None:
        return True
    return ImageStat.Stat(ImageChops.difference(previous, current)).mean[0] / 255 >= threshold

def reasonable_box(box, width, height):
    x1, y1, x2, y2 = box
    w = x2 - x1
    h = y2 - y1
    return 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height and (w >= 4) and (h >= 4) and (3e-05 <= w * h / (width * height) <= 0.15) and (0.08 <= w / h <= 16)

class IconBudget:

    def __init__(self, config=None):
        self.config = config or IconConfig()
        self.costs = deque()
        self.estimate = self.config.reserve_s

    def used(self, now):
        while self.costs and self.costs[0][0] <= now - self.config.window_s:
            self.costs.popleft()
        return sum((c for _, c in self.costs))

    def available(self, now):
        return self.used(now) + self.estimate <= self.config.window_s * self.config.gpu_fraction

    def charge(self, now, cost):
        self.costs.append((now, cost))
        self.estimate = max(self.config.reserve_s, cost)

def name_candidate(observed, requested):
    a, b = (normalize(observed), normalize(requested))
    if not a or not b:
        return False
    if b in a:
        return True
    if len(a) >= 2 and a in b and (len(a) / len(b) >= 0.6):
        return True
    return min(len(a), len(b)) >= 3 and edit_distance(a, b) <= max(1, int(max(len(a), len(b)) * 0.25))

def reading_rank(text, confidence, count=1):
    """Confidence plus completeness: neither one short high score nor size alone wins."""
    length = len(normalize(text))
    return max(0.0, min(1.0, confidence)) * min(length, 32) * (1 + min(max(count - 1, 0), 3) * 0.05)

def best_reading(track):
    views = track.get('views', [])
    recent = [v for v in views if v['source_ts'] >= track.get('t_last', 0) - 2 and not v.get('reflection')]
    values = [dict(text=v.get('text',''), confidence=v['confidence']) for v in recent] if recent else track.get('texts', [])
    if not values:return dict(text='',confidence=0.,count=0)
    def score(v):
        # Prefer legibility and repeated evidence; length alone rewards OCR noise.
        support=sum(text_similarity(v['text'],o['text'])>=.75 for o in values)
        return v['confidence'] + min(support,3)*.08 + min(len(normalize(v['text'])),12)*.005
    return max(values,key=score)


def consensus_name(track, proposed):
    """Prefer a repeated readable-script label over unstable Latin OCR fragments.

    Keep alphanumeric names intact; a single observation cannot authorize cleanup.
    Original readings remain in the evidence for literal-name matching.
    """
    import re
    from collections import Counter
    if re.search(r'\d',proposed) or not re.search(r'[A-Za-z]',proposed):return proposed
    han=''.join(re.findall(r'[\u4e00-\u9fff]+',proposed))
    if len(han)<2:return proposed
    readings=[v for v in track.get('views',[]) if not v.get('reflection') and v.get('confidence',0)>=.82 and v['source_ts']>=track['t_last']-3]
    counts=Counter(''.join(re.findall(r'[\u4e00-\u9fff]+',v.get('text',''))) for v in readings)
    return han if counts[han]>=2 else proposed
