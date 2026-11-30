"""Build an isolated diagnostic package that calls the real SDK voice API once.
The source is restored before launch; the production package never includes this probe.
"""
from pathlib import Path
import subprocess,sys,os,time,json,re
from capture import Capture,SHOTS,ROOT,DISPLAY,until,http
sdk=ROOT.parents[2]/'tools/sdk.py'
source=ROOT/'src/index.js';saved=source.read_text()
try:
 source.write_text(saved+"\nsetTimeout(()=>{console.log('HUD_VOICE_AVAILABILITY '+JSON.stringify(input.getVoiceInputAvailability('audio')));toggleVoice();},4000);\n")
 subprocess.run([sys.executable,str(sdk),'build',str(ROOT)],check=True,stdout=subprocess.DEVNULL)
 subprocess.run([sys.executable,str(sdk),'package',str(ROOT),'--output',str(ROOT/'voice-probe.fuiapp'),'--profile','diagnostic','--debug-unsigned'],check=True,stdout=subprocess.DEVNULL)
finally:source.write_text(saved)
c=Capture();env=dict(os.environ,DISPLAY=DISPLAY,OMP_NUM_THREADS='1',LP_NUM_THREADS='1')
try:
 c.start(['Xvfb',DISPLAY,'-screen','0','1024x768x24','-nolisten','tcp'],'voice-xvfb.log',env)
 until(lambda:Path('/tmp/.X11-unix/X98').exists(),'Xvfb')
 c.start([sys.executable,'dev/mock_bridge.py'],'voice-mock.log',env)
 until(lambda:http('/dev/status'),'mock');http('/dev/scene',dict(scene=3))
 c.start([sys.executable,str(sdk),'run','voice-probe.fuiapp','--allow-debug-unsigned','--allow-debug-replace','--profile','diagnostic','--audio-mode','silent','--port','28047','--state-dir','.sim-state'],'voice-simulator.log',env)
 until(c.find_window,'window',timeout=60)
 log=lambda:(SHOTS/'voice-simulator.log').read_text(errors='replace')
 until(lambda:'HUD_VOICE_ERROR' in log(),'real SDK voice failure',timeout=40)
 time.sleep(.3);c.image().save(SHOTS/'15-microphone-failure.png')
 (SHOTS/'voice-evidence.json').write_text(json.dumps(dict(log=[l for l in log().splitlines() if l.startswith('HUD_VOICE')],mock=http('/dev/status')),ensure_ascii=False,indent=2))
 print((SHOTS/'voice-evidence.json').read_text())
finally:c.close()
