"""Explicit fake-model envelope builder; no production legacy protocol."""
def envelope(*items, **ignored):
    refs=[];actions=[];ambiguous=False
    for item in items:
        a=dict(item);op=a.pop('action')
        if op=='clarify':
            ambiguous=True;refs=a.pop('options');op='none'
        if op=='query_memory':
            op='query';a.setdefault('kind','observations')
            if a.pop('target_type',None)=='name':a['kind']='named'
        for key in ('compiled','source_text'):a.pop(key,None)
        actions.append(dict(op=op,**a))
    return dict(analysis=dict(type='task',referents=refs,ambiguous=ambiguous,conflict=False,confidence=.99),actions=actions)
