"""Display text from executed results only; bounded pages, never model prose."""

def pages(text):
    return [text[i:i+12] for i in range(0,min(len(text),36),12)] or ['已处理']

def label(item,field='target'):
    return item.get(field,'目标').removesuffix('标识')

def mutation(item):
    name=item['action'];target=label(item)
    if name=='none' and item.get('result')=='not_seen':return '没看到 '+item['target']
    if name=='add_task':return '找 '+target
    if name=='remove_task':return '已停止 '+target
    if name=='replace_task':return label(item,'old_target')+' → '+label(item,'new_target')
    if name=='set_focus':return ('只找 ' if item.get('mode')=='exclusive' else '先找 ')+target
    if name=='complete_task':return target+' ✓'
    if name=='set_profile':return '记住 '+item['value']
    if name=='forget':return '已删除 '+item.get('target','记录')
    return '已处理'

def query(item,evidence):
    names=[(('疑似 '+e['canonical_name']) if e.get('canonical_name') and e.get('status')!='verified' else e.get('canonical_name')) or e.get('request') or e.get('value') for e in evidence]
    names=list(dict.fromkeys(n for n in names if n))
    if names:return ' · '.join(names)
    if item.get('kind')=='summary':return '今日暂无观测记录'
    if item.get('kind')=='pending':return '没有待办'
    if item.get('kind')=='task_outcomes':return '没有该日任务记录'
    return ('没有该日记录' if item.get('day_offset',0)<0 else '没看到 '+item.get('target','可靠记录'))
