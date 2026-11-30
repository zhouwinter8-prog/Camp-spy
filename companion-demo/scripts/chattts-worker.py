"""Local ChatTTS synthesis. JSONL control, cancellable PCM chunks; no audio logging."""
import base64, json, pathlib, queue, sys, threading, time, os
ROOT=pathlib.Path(__file__).resolve().parents[1]
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TOKENIZERS_PARALLELISM']='false'
# Text fragments are tiny; JIT's first punctuation path can block on BLAS DLL loading
# from the synthesis thread on Windows. Keep the normalizer in plain Python.
os.environ['NUMBA_DISABLE_JIT']='1'
sys.stdin.reconfigure(encoding='utf-8');sys.stdout.reconfigure(encoding='utf-8')
lock=threading.Lock()
def emit(data):
    with lock: print(json.dumps(data,ensure_ascii=True),flush=True)
try:
    import numpy as np
    import torch
    import ChatTTS
    torch.set_num_threads(4)
    chat=ChatTTS.Chat()
    device='cuda' if torch.cuda.is_available() else 'cpu'
    if not chat.load(source='custom',custom_path=str(ROOT/'models'/'chattts'),compile=False,device=torch.device(device)):
        raise RuntimeError('model_load')
    speakers={}
    for name,seed in [('soft',2222),('bright',335),('gentle',1061)]:
        torch.manual_seed(seed);speakers[name]=chat.sample_random_speaker()
    jobs=queue.Queue(maxsize=8);cancelled=set();current=None
    def run():
        global current
        while True:
            job=jobs.get();key=job['id'];current=key
            try:
                if key in cancelled:continue
                started=time.monotonic();samples=0;first=None
                speed=job.get('speed',5)
                if type(speed) is not int or speed not in (3,4,5,6):speed=5
                params=chat.InferCodeParams(spk_emb=speakers.get(job.get('style'),speakers['soft']),prompt=f'[speed_{speed}]',temperature=.25,max_new_token=1024,stream_batch=24,stream_speed=12000,pass_first_n_batches=1,show_tqdm=False,manual_seed=42)
                for wavs in chat.infer([job['text']],stream=True,split_text=False,skip_refine_text=True,do_text_normalization=False,do_homophone_replacement=False,params_infer_code=params):
                    if key in cancelled:break
                    wav=np.asarray(wavs[0]).reshape(-1)
                    if not len(wav):continue
                    pcm=(np.clip(wav,-1,1)*32767).astype('<i2').tobytes()
                    samples+=len(wav);first=first if first is not None else time.monotonic()-started
                    emit({'type':'audio','id':key,'pcm':base64.b64encode(pcm).decode(),'sampleRate':24000})
                    if samples>=24000*25:break
                emit({'type':'done','id':key,'cancelled':key in cancelled,'seconds':samples/24000,'elapsed':time.monotonic()-started,'firstChunk':first,'expression':job.get('expression','gentle'),'speed':speed})
            except Exception as error:
                print('ChatTTS synthesis: '+type(error).__name__,file=sys.stderr,flush=True)
                emit({'type':'error','id':key,'error':'ChatTTS 合成失败，请缩短句子或切换系统音色。'})
            finally:current=None;cancelled.discard(key);jobs.task_done()
    threading.Thread(target=run,daemon=True).start()
    emit({'type':'ready','device':device,'sampleRate':24000})
    for line in sys.stdin:
        request=json.loads(line)
        if request.get('type')=='cancel':
            key=request['id'];cancelled.add(key)
            if current==key:chat.interrupt()
        elif request.get('type')=='synthesize':
            text=str(request.get('text','')).strip()
            if not text or len(text)>180 or '[' in text or ']' in text:raise ValueError('invalid_text')
            try:jobs.put_nowait(request)
            except queue.Full:emit({'type':'error','id':request['id'],'error':'音色合成队列已满，请稍后重试。'})
except Exception as error:
    print('ChatTTS startup: '+type(error).__name__+': '+str(error),file=sys.stderr,flush=True)
    emit({'type':'error','error':'ChatTTS 本地模型未能加载，请检查安装日志。'})
