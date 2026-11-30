"""Historical full-resolution referring + crop reading, no text classifier."""
import io,re,time
from PIL import Image
from assistant.understanding.text_classifier import TAXONOMY
from assistant.intents.realtime_policy import reasonable_box
# Kept verbatim from b6be78e's object crop reader, only used after referring.
SYMBOL_TRANSCRIPTION_PROMPT='这是什么标识？请用一句话说明图标和方向。看不清请说明。'

def verified_category(text,query):
    if re.search(r'看不清|无法|没有|不是|不确定|可能|看不到|不清楚',text):return None
    return next((category for category,spec in TAXONOMY.items() if query in spec.get('queries',[]) and any(word.casefold() in text.casefold() for word in spec.get('descriptors',[]))),None)

def ground(engine,jpeg,queries):
    from wevisone_vl.visualization import parse_predictions
    im=Image.open(io.BytesIO(jpeg)).convert('RGB');start=time.time();candidates=[];calls=[]
    for query in queries:
        begin=time.time()
        r=engine.predict(im,task='referring',query=query,max_new_tokens=96,temperature=0,decode_matting=False)
        calls.append(dict(task='referring',query=query,prompt=r.prompt,response=r.response,started_at=begin,finished_at=time.time()))
        for values in parse_predictions(r.response,*im.size).values():
            for item in values:
                if item['type']=='box' and reasonable_box(item['coords'],*im.size):
                    box=list(item['coords']);crop_box=[max(0,box[0]-12),max(0,box[1]-12),min(im.width,box[2]+12),min(im.height,box[3]+12)]
                    candidates.append(dict(box=box,crop_box=crop_box,query=query,confidence=0.,kind='object'))
    if candidates:
        images=[im.crop(c['crop_box']) for c in candidates];begin=time.time()
        raw=engine.predict_batch(images,task='freeform',prompt=[SYMBOL_TRANSCRIPTION_PROMPT]*len(images),max_new_tokens=96,temperature=0,repetition_penalty=1.05,decode_matting=False)
        end=time.time();calls.append(dict(task='ground_crop_verification',batch_size=len(images),started_at=begin,finished_at=end,prompts=[SYMBOL_TRANSCRIPTION_PROMPT]*len(images),responses=[r.response for r in raw]))
        for candidate,crop,r in zip(candidates,images,raw):
            labels=list(parse_predictions(r.response,*crop.size))
            if not labels:
                value=re.sub(r'<[^>]+>','',r.response).strip()
                if value:labels=[value]
            text=' '.join(labels);category=verified_category(text,candidate['query'])
            candidate.update(raw=r.response,visual_reading=text,category=category,accepted=bool(category),confidence=.85 if category else 0.)
    return dict(objects=[c for c in candidates if c.get('accepted')],candidates=candidates,calls=calls,gpu_seconds=time.time()-start,original_size=list(im.size))
