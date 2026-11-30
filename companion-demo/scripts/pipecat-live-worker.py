"""Pipecat audio pipeline; audio is held in RAM, never logged or written to disk."""
import asyncio
import base64
import collections
import io
import json
import pathlib
import sys
import wave
import os
import math
import time
from barge_in_policy import BargeInPolicy

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor' / 'pipecat'))
sys.stdin.reconfigure(encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')
os.environ['PIPECAT_SMART_TURN_LOG_DATA']='false'
SETTINGS={'turnDetection':'smart','interruptionProfile':'speaker','confidence':.7,'startMs':160,'stopMs':650,'minVolume':.5,'maxTurnSeconds':22,'prerollMs':384}
if len(sys.argv)>1:
    SETTINGS.update(json.loads(sys.argv[1]))

def emit(data):
    print(json.dumps(data, ensure_ascii=True), flush=True)

from loguru import logger
logger.remove()
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import InputAudioRawFrame, VADUserStartedSpeakingFrame, VADUserStoppedSpeakingFrame, InterruptionFrame, StartFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker, PipelineParams
from pipecat.workers.runner import WorkerRunner
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.processors.frame_processor import FrameProcessor, FrameDirection
from pipecat.audio.turn.base_turn_analyzer import EndOfTurnState
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.turn.smart_turn.base_smart_turn import SmartTurnParams

class TurnSink(FrameProcessor):
    def __init__(self,turn_analyzer=None):
        super().__init__()
        self.preroll = collections.deque(maxlen=math.ceil(SETTINGS['prerollMs']/32))
        self.audio = bytearray()
        self.speaking = False
        self.muted = False
        self.turn_analyzer=turn_analyzer
        self.vad_speaking=False
        self.pause_task=None
        self.policy=BargeInPolicy(SETTINGS['interruptionProfile'],SETTINGS['startMs'])
        self.candidate=None
        self.last_rms=0

    async def start_user(self,audio):
        if self.speaking:
            return
        self.speaking=True
        self.audio=bytearray(audio)
        self.candidate=None
        self.preroll.clear()
        if self.turn_analyzer:
            self.turn_analyzer.clear()
            self.turn_analyzer.append_audio(bytes(self.audio),True)
        emit({'type':'speech-start'})
        await self.push_frame(InterruptionFrame())

    def flush_turn(self):
        if not self.speaking:
            return
        self.speaking = False
        if self.pause_task and self.pause_task is not asyncio.current_task():
            self.pause_task.cancel()
        self.pause_task=None
        if self.turn_analyzer:
            self.turn_analyzer.clear()
        pcm = bytes(self.audio)
        self.audio.clear()
        self.preroll.clear()
        if len(pcm) < 6400:
            return
        target = io.BytesIO()
        with wave.open(target, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(pcm)
        emit({'type':'turn', 'audio':base64.b64encode(target.getvalue()).decode(), 'seconds':len(pcm)/32000})

    async def finish_after_pause(self):
        # Smart Turn has already checked the pause. Give the user a short
        # chance to continue before submitting instead of adding another 2s.
        await asyncio.sleep(0.8)
        if not self.vad_speaking:
            self.flush_turn()

    async def cleanup(self):
        if self.pause_task:
            self.pause_task.cancel()
        if self.turn_analyzer:
            await self.turn_analyzer.cleanup()
        await super().cleanup()

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if direction != FrameDirection.DOWNSTREAM:
            await self.push_frame(frame,direction)
            return
        if isinstance(frame, StartFrame):
            emit({'type':'ready','engine':'Pipecat 1.16.0 + Silero VAD','turnDetection':SETTINGS['turnDetection'],'sampleRate':16000})
        elif isinstance(frame, InputAudioRawFrame) and not self.muted:
            import numpy as np
            pcm=np.frombuffer(frame.audio,dtype='<i2').astype(np.float32)
            self.last_rms=float(np.sqrt(np.mean(pcm*pcm))/32768)
            now=time.monotonic()
            self.policy.observe(self.last_rms,now)
            began=False
            if self.candidate is not None and not self.speaking:
                self.candidate.extend(frame.audio)
                if len(self.candidate)>64000:
                    self.candidate=self.candidate[-64000:]
                # During playback, VAD may split one clear sentence into short
                # candidates. Keep the debounce across those boundaries, but
                # clear it when a frame falls below the echo-aware threshold.
                if self.policy.accept(self.last_rms,now):
                    await self.start_user(self.candidate)
                    began=True
            if self.speaking:
                if not began:
                    self.audio.extend(frame.audio)
                end_state=self.turn_analyzer.append_audio(frame.audio,self.vad_speaking) if self.turn_analyzer and not began else None
                if len(self.audio)>=32000*SETTINGS['maxTurnSeconds'] or end_state==EndOfTurnState.COMPLETE:
                    self.flush_turn()
            else:
                self.preroll.append(frame.audio)
        elif isinstance(frame,VADUserStartedSpeakingFrame) and not self.muted:
            if self.pause_task:
                self.pause_task.cancel();self.pause_task=None
            self.vad_speaking=True
            if not self.speaking:
                self.policy.begin()
                buffered=b''.join(self.preroll)
                if self.policy.accept(self.last_rms,time.monotonic(),0):
                    await self.start_user(buffered)
                else:
                    self.candidate=bytearray(buffered)
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self.vad_speaking=False
            if self.candidate is not None:
                self.candidate=None
                self.preroll.clear()
                emit({'type':'speech-ignored'})
            if self.speaking and self.turn_analyzer and not self.muted:
                state,_=await self.turn_analyzer.analyze_end_of_turn()
                if state==EndOfTurnState.COMPLETE:
                    self.flush_turn()
                else:
                    self.pause_task=asyncio.create_task(self.finish_after_pause())
            else:
                self.flush_turn()
        await self.push_frame(frame,direction)

async def main():
    turn_analyzer=LocalSmartTurnAnalyzerV3(sample_rate=16000,params=SmartTurnParams(stop_secs=2)) if SETTINGS['turnDetection']=='smart' else None
    if turn_analyzer:
        turn_analyzer.set_sample_rate(16000)
        turn_analyzer.update_vad_start_secs(SETTINGS['startMs']/1000)
    sink = TurnSink(turn_analyzer)
    vad = SileroVADAnalyzer(sample_rate=16000,params=VADParams(confidence=SETTINGS['confidence'],start_secs=SETTINGS['startMs']/1000,stop_secs=SETTINGS['stopMs']/1000,min_volume=SETTINGS['minVolume']))
    worker = PipelineWorker(Pipeline([VADProcessor(vad_analyzer=vad),sink]),params=PipelineParams(audio_in_sample_rate=16000,audio_out_sample_rate=16000),enable_rtvi=False,idle_timeout_secs=None)
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    running = asyncio.create_task(runner.run())
    try:
        while True:
            line = await asyncio.to_thread(sys.stdin.readline)
            if not line:
                break
            request = json.loads(line)
            if request['type']=='audio':
                audio=base64.b64decode(request['audio'],validate=True)
                if len(audio)!=1024:
                    raise ValueError('audio_frame_size')
                if sink.muted:
                    audio=bytes(1024)
                await worker.queue_frame(InputAudioRawFrame(audio=audio,sample_rate=16000,num_channels=1))
            elif request['type']=='mute':
                sink.muted=bool(request['muted'])
                sink.audio.clear();sink.preroll.clear();sink.speaking=False;sink.candidate=None
                if sink.pause_task:
                    sink.pause_task.cancel();sink.pause_task=None
                if sink.turn_analyzer:
                    sink.turn_analyzer.clear()
            elif request['type']=='playback':
                sink.policy.playback(bool(request.get('active')),time.monotonic())
            elif request['type']=='interruption-profile':
                playing=sink.policy.playing
                sink.policy=BargeInPolicy(request['profile'],SETTINGS['startMs'])
                sink.policy.playback(playing,time.monotonic())
            elif request['type']=='force-listen':
                sink.policy.force(time.monotonic())
            elif request['type']=='finish':
                sink.flush_turn()
    finally:
        await runner.cancel()
        await running

try:
    asyncio.run(main())
except Exception:
    emit({'type':'error','error':'Pipecat 音频管线中断，请重新接通。'})
