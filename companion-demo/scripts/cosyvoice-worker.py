"""JSONL streaming adapter for the official CosyVoice SFT Chinese female voice."""
import base64, json, os, sys, threading
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(os.environ.get('COSYVOICE_SOURCE',ROOT/'vendor'/'CosyVoice'))
MODEL=Path(os.environ.get('COSYVOICE_MODEL',ROOT/'models'/'cosyvoice'/'CosyVoice-300M-SFT'))
sys.path.insert(0,str(SOURCE/'third_party'/'Matcha-TTS'))
sys.path.insert(0,str(SOURCE))

def emit(value): print(json.dumps(value,ensure_ascii=False),flush=True)

try:
    import torch
    from cosyvoice.cli.cosyvoice import AutoModel
    model=AutoModel(model_dir=str(MODEL))
    if '中文女' not in model.list_available_spks(): raise RuntimeError('模型中未找到官方“中文女”音色')
    emit({'type':'ready','device':'cuda' if torch.cuda.is_available() else 'cpu'})
except Exception as exc:
    emit({'type':'error','error':f'CosyVoice 加载失败：{type(exc).__name__}: {exc}'})
    raise SystemExit(1)

cancelled=set(); lock=threading.Lock(); synthesis_lock=threading.Lock()
def synthesize(item):
    ident=item['id']
    try:
        with synthesis_lock:
            for result in model.inference_sft(item['text'],'中文女',stream=True,speed=float(item.get('speed',1.0))):
                with lock:
                    if ident in cancelled: cancelled.discard(ident); emit({'type':'done','id':ident,'cancelled':True}); return
                speech=result['tts_speech'].detach().float().cpu().clamp(-1,1).squeeze().numpy()
                import numpy as np
                pcm=(speech*32767).astype('<i2').tobytes()
                emit({'type':'audio','id':ident,'pcm':base64.b64encode(pcm).decode('ascii'),'sampleRate':int(model.sample_rate)})
        emit({'type':'done','id':ident})
    except Exception as exc: emit({'type':'error','id':ident,'error':f'CosyVoice 合成失败：{type(exc).__name__}: {exc}'})

for raw in sys.stdin:
    try:
        item=json.loads(raw);kind=item.get('type');ident=item.get('id')
        if kind=='cancel' and ident:
            with lock:cancelled.add(ident)
        elif kind=='synthesize' and ident:
            threading.Thread(target=synthesize,args=(item,),daemon=True).start()
    except Exception as exc: emit({'type':'error','id':None,'error':f'CosyVoice 请求失败：{type(exc).__name__}: {exc}'})
