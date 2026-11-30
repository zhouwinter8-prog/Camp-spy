"""Local audio-only cues. Never persist audio/transcripts. JSONL stdout only."""
import base64,io,json,os,pathlib,re,sys,contextlib,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
os.environ['NUMBA_DISABLE_JIT']='1'
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
def emit(value):print(json.dumps(value,ensure_ascii=True),flush=True)
try:
    with contextlib.redirect_stdout(sys.stderr):
        import numpy as np
        import torch
        torch.set_num_threads(4)
        # SentencePiece's Windows native file opener loses non-ASCII paths.
        # Read through Python's Unicode-safe filesystem API instead.
        import sentencepiece
        sentencepiece.SentencePieceProcessor.LoadFromFile = lambda self, filename: self.LoadFromSerializedProto(pathlib.Path(filename).read_bytes())
        from funasr import AutoModel
        sys.path.append(str(ROOT/'vendor'/'voice'))
        from faster_whisper.audio import decode_audio
        import av
        model=AutoModel(model=str(ROOT/'models'/'sensevoice-small'),device='cpu',disable_update=True,trust_remote_code=False,disable_pbar=True,ncpu=4)
    emit({'event':'ready'})
except Exception as error:
    emit({'event':'startup-error','error':'SenseVoiceSmall 加载失败：'+type(error).__name__})
    raise
for line in sys.stdin:
    request_id=None
    try:
        request=json.loads(line);request_id=request['id']
        audio_bytes=base64.b64decode(request['audio'],validate=True)
        if not 100<=len(audio_bytes)<=8*1024*1024:raise ValueError('size')
        with av.open(io.BytesIO(audio_bytes)) as container:
            if not container.streams.audio or (container.duration is not None and container.duration/av.time_base>65):raise ValueError('duration')
        audio=decode_audio(io.BytesIO(audio_bytes),sampling_rate=16000)
        if len(audio)>16000*65:raise ValueError('duration')
        if len(audio)<1600 or np.sqrt(np.mean(audio**2))<0.0001:
            emit({'id':request_id,'text':'','emotion':None});continue
        labels=[];events=[];texts=[];started=time.monotonic()
        with contextlib.redirect_stdout(sys.stderr):
            for offset in range(0,len(audio),16000*15):
                result=model.generate(input=audio[offset:offset+16000*15],cache={},language='zh',use_itn=True,disable_pbar=True)
                raw=result[0]['text']
                labels.extend(re.findall(r'<\|(HAPPY|SAD|ANGRY|NEUTRAL|FEARFUL|DISGUSTED|SURPRISED)\|>',raw))
                events.extend(re.findall(r'<\|(Laughter|Crying|Cough|Sneeze|Applause|BGM)\|>',raw))
                texts.append(re.sub(r'<\|[^|]*\|>','',raw))
        emit({'id':request_id,'text':''.join(texts).strip()[:4000],'duration':round(len(audio)/16000,2),'language':'zh','elapsedMs':round((time.monotonic()-started)*1000),'emotion':{'source':'sensevoice-small','labels':list(dict.fromkeys(labels)),'events':list(dict.fromkeys(events))}})
    except Exception:
        emit({'id':request_id,'error':'声音线索识别失败，回退普通语音识别。'})
