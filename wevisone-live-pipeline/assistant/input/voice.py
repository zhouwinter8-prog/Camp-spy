"""Voice ingress, independent of agent internals and cloud dependencies."""
import math
import struct
import threading
import time
from assistant.config import CONFIG
from assistant.input.asr_client import ASRClient, validate_pcm


class VoiceInput:
    def __init__(self, pipeline, client=None):
        self.pipeline = pipeline
        self.client = client or ASRClient()
        self.lock = threading.RLock()
        self.generation = 0
        self.warming = False
        self.update('idle')

    def update(self, state, text='', error=None, injected=False):
        self.pipeline.state['voice'] = dict(state=state, text=text, at=time.time(),
                                             error=error, injected=injected)

    def invalidate(self):
        with self.lock:
            self.generation += 1
            self.update('idle')
            return self.generation

    def start(self):
        if self.pipeline.state.get('mode') == 'off':
            return dict(state='idle',text='',error='voice-disabled')
        with self.lock:
            if self.pipeline.state.get('mode') == 'off':
                return dict(state='idle',text='',error='voice-disabled')
            token = self.invalidate()
            self.update('recording')
            if CONFIG['asr'].get('inject_failure'):
                self.update('recording', injected=True)
                return dict(self.pipeline.state['voice'])
            if not self.warming:
                self.warming = True
                def warm():
                    try:
                        result = self.client.warmup()
                        if result.get('error'):
                            with self.lock:
                                if token == self.generation:
                                    self.update('error', error=result['error'])
                    except Exception:
                        with self.lock:
                            if token == self.generation:
                                self.update('error', error='asr-warmup-failed')
                    finally:
                        with self.lock:
                            self.warming = False
                threading.Thread(target=warm, daemon=True).start()
            return dict(self.pipeline.state['voice'])

    def transcribe(self, pcm):
        if self.pipeline.state.get('mode') == 'off':
            return dict(text='',reply='',error='voice-disabled')
        token = self.invalidate()
        result = dict(text='', reply='', request_id=None,
                      asr=dict(audio_s=len(pcm)/32000, infer_ms=0, total_ms=0), error=None)
        error = validate_pcm(pcm)
        injected = bool(CONFIG['asr'].get('inject_failure'))
        if not error:
            samples = struct.iter_unpack('<h', pcm)
            rms = math.sqrt(sum(x*x for (x,) in samples)/(len(pcm)//2))/32768
            if rms < CONFIG['asr']['silence_rms']:
                return result
            if injected:
                error = 'asr-injected-failure'
        if not error:
            with self.lock:
                if token != self.generation:
                    return dict(result, error='voice-stale-request')
                self.update('recognizing')
            try:
                recognized = self.client.transcribe(pcm)
                result['text'] = recognized.get('text', '').strip()
                result['asr'].update({k: recognized.get(k, 0) for k in result['asr']})
                error = recognized.get('error')
            except TimeoutError:
                error = 'asr-timeout'
            except Exception:
                error = 'asr-unavailable'
        with self.lock:
            if token != self.generation:
                return dict(result, error='voice-stale-request')
            if error:
                self.update('error', result['text'], error, injected)
                return dict(result, error=error)
        if result['text']:
            try:
                result['reply'] = self.pipeline.command(result['text'], source='voice')
            except Exception:
                error = 'voice-command-failed'
        with self.lock:
            if token != self.generation:
                return dict(result, reply='', error='voice-stale-request')
            result['request_id'] = self.pipeline.state.get('agent', {}).get('request_id')
            result['error'] = error
            self.update('error' if error else 'idle', result['text'], error)
        return result


def voice_input(pipeline):
    # Initialization is shared by all HTTP request threads.
    with _init_lock:
        if not hasattr(pipeline, 'voice_input'):
            pipeline.voice_input = VoiceInput(pipeline)
        return pipeline.voice_input


_init_lock = threading.Lock()
