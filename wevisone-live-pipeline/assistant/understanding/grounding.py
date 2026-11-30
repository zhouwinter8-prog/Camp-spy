"""One joint localization per keyframe, then independent enlarged-crop evidence."""
import io,json,time
from PIL import Image
from assistant.understanding.qwen import json_value
from assistant.understanding.text_classifier import TAXONOMY
DIRECTIONS={'左','右','上','下','左上','右上','左下','右下','直行','未知'}


def valid_box(box,size):
    return isinstance(box,list) and len(box)==4 and all(type(v) in (float,int) for v in box) and 0<=box[0]<box[2]<=size[0] and 0<=box[1]<box[3]<=size[1]


def locate_many(engine,image,targets):
    descriptions=[dict(id=i,description=t['query'],type=t.get('object_type','object')) for i,t in enumerate(targets)]
    prompt=('在图中定位以下目标本身，不能用整块背景或整块导向牌代替。所有目标一起处理，每个id只返回一个最清楚的目标；没有或看不清就省略。数据：'+json.dumps(descriptions,ensure_ascii=False)+'。只输出JSON：{"objects":[{"id":0,"bbox_2d":[x1,y1,x2,y2]}]}，坐标归一到0..1000。')
    response=engine.generate(prompt,image,max_tokens=max(192,min(512,len(targets)*96)))
    parsed=json_value(response['raw']);rows=parsed.get('objects',[]) if isinstance(parsed,dict) else parsed if isinstance(parsed,list) else []
    if isinstance(parsed,dict) and len(targets)==1 and 'bbox_2d' in parsed:rows=[dict(parsed,id=0)]
    result=[]
    for row in rows:
        if not isinstance(row,dict):continue
        index=row.get('id');box=row.get('bbox_2d')
        if not isinstance(index,int) or not 0<=index<len(targets) or not valid_box(box,(1000,1000)):continue
        if any(t is targets[index] for t,_ in result):continue
        result.append((targets[index],[v*image.size[k%2]/1000 for k,v in enumerate(box)]))
    return result,response


def locate(engine,image,query):
    objects,response=locate_many(engine,image,[dict(query=query)])
    return [box for _,box in objects],response


def verified_category(text,query):
    # Compatibility for old callers; free-form prose never authorizes a sighting.
    return None


def ground(engine,jpeg,queries,regions=None,targets=None,localize_only=False):
    image=Image.open(io.BytesIO(jpeg)).convert('RGB');start=time.time();calls=[];candidates=[]
    specs=[]
    for query in queries:
        spec=next((t for t in targets or [] if t['query']==query),None)
        category=next((c for c,s in TAXONOMY.items() if query in s.get('queries',[])),None)
        specs.append(spec or dict(query=query,category=category or '物品',target=TAXONOMY.get(category,{}).get('display_name',category) or query,object_type='icon' if category and TAXONOMY[category].get('icon') else 'object'))
    located=[];tracked={r.get('query'):r['box'] for r in regions or [] if r.get('recheck_target')}
    # A CPU-followed box must still be semantically verified on a distinct frame.
    for spec in specs:
        box=tracked.get(spec['query']) or (next(iter(tracked.values())) if len(specs)==1 and tracked else None)
        if box and valid_box(box,image.size):located.append((spec,box))
    remaining=[s for s in specs if not any(t is s for t,_ in located)]
    if remaining:
        proposals=[r['box'] for r in regions or [] if not r.get('recheck_target') and valid_box(r['box'],image.size)]
        region=[0,0,image.width,image.height]
        if proposals:
            from assistant.perception.tracking import union
            b=union(proposals);w,h=b[2]-b[0],b[3]-b[1]
            region=[max(0,b[0]-w*.25),max(0,b[1]-h*.5),min(image.width,b[2]+w*.25),min(image.height,b[3]+h*.5)]
        search=image.crop(tuple(region));search.thumbnail((1280,1280))
        objects,response=locate_many(engine,search,remaining);calls.append(dict(task='joint_localization',queries=[s['query'] for s in remaining],**response))
        for spec,b in objects:
            box=[region[k%2]+v*(region[k%2+2]-region[k%2])/search.size[k%2] for k,v in enumerate(b)]
            located.append((spec,box))
    for spec,box in located:
        if localize_only:
            reference=next((r.get('reference_track_id') for r in regions or [] if r.get('query')==spec['query']),None)
            candidates.append(dict(reference_track_id=reference,cpu_tracked=bool(reference),box=box,query=spec['query'],kind='object',visual_reading=spec['target'],category=spec['category'],accepted=True,confidence=.6,provisional=True,localization='model_box',coordinate_space='original',original_size=list(image.size)))
            continue
        crop=image.crop(tuple(box));crop=crop.resize((max(128,crop.width),max(128,crop.height)))
        prompt=('核验裁图是否清楚包含目标：'+spec['query']+'。目标类型：'+spec.get('object_type','object')+'。不能推测裁掉的部分。若为标志，箭头必须确实可见才给方向；普通物品不推测导航方向。只输出JSON：{"present":true,"direction":"未知","arrow_visible":false}。')
        if spec.get('object_type')=='icon':
            definition=TAXONOMY.get(spec['category'],{}).get('definition','')
            prompt=('检查裁图中是否确实有目标标识：'+spec['target']+'。定义：'+definition+'。先描述实际可见的文字或图形，再判断。广告、真人或普通地面箭头不能代替目标图形。看不清目标图形时必须present=false，不得根据场景推测。只输出JSON：{"visible_evidence":"实际看清的文字或图形，无则为空","present":false,"direction":"未知","arrow_visible":false}。')
        response=engine.generate(prompt,crop,max_tokens=112 if spec.get('object_type')=='icon' else 64);calls.append(dict(task='ground_crop_verification',query=spec['query'],**response))
        parsed=json_value(response['raw']);accepted=isinstance(parsed,dict) and parsed.get('present') is True
        if spec.get('object_type')=='icon':accepted=accepted and bool(str(parsed.get('visible_evidence','')).strip())
        direction=parsed.get('direction','未知') if isinstance(parsed,dict) else '未知'
        if direction not in DIRECTIONS or not parsed.get('arrow_visible',False) or spec.get('object_type')!='icon':direction='未知'
        reference=next((r.get('reference_track_id') for r in regions or [] if r.get('query')==spec['query'] and r.get('recheck_target')),None)
        candidates.append(dict(reference_track_id=reference,identity_verified=bool(reference) and accepted,box=box,crop_box=box,query=spec['query'],kind='object',arrow_direction=direction,raw=response['raw'],visual_reading=spec['target'],category=spec['category'],accepted=accepted,confidence=1. if accepted else 0.,localization='model_box',coordinate_space='original',original_size=list(image.size)))
    return dict(objects=[c for c in candidates if c['accepted']],candidates=candidates,calls=calls,gpu_seconds=sum(c.get('gpu_seconds',0) for c in calls),wall_seconds=time.time()-start,original_size=list(image.size),localization_calls=sum(c['task']=='joint_localization' for c in calls))


def ground_stream(engine,jpeg,queries,regions=None,targets=None):
    """Deliver localization before the slower crop checks; no extra model call."""
    candidate=ground(engine,jpeg,queries,regions=regions,targets=targets,localize_only=True)
    if not candidate['objects']:
        yield dict(stage='final',result=candidate)
        return
    yield dict(stage='candidate',result=candidate)
    regions=[dict(query=o['query'],box=o['box'],reference_track_id=o.get('reference_track_id'),recheck_target=True) for o in candidate['objects']]
    found={o['query'] for o in candidate['objects']}
    result=ground(engine,jpeg,[q for q in queries if q in found],regions=regions,targets=targets)
    result['calls']=candidate['calls']+result['calls']
    result['gpu_seconds']+=candidate['gpu_seconds']
    result['wall_seconds']+=candidate['wall_seconds']
    result['localization_calls']=candidate['localization_calls']
    yield dict(stage='final',result=result)
