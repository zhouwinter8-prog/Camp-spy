"""One real-model greeting in an isolated, temporary Xiaoci database. No user history."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from assistant.companion import CompanionClient


def main():
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
        env=dict(os.environ,PORT=str(port),COMPANION_DATA_DIR=folder,COMPANION_MEDIA_DISABLED='true',
                 MEMORY_VECTOR_ENABLED='false',CRISIS_ALERT_ENABLED='false',CONVERSATION_SAFETY_ENABLED='false',TRIAL_WORKER_KEY='')
        with open(Path(folder)/'service.log','w',encoding='utf-8') as log:
            proc=subprocess.Popen(['node','--use-env-proxy','--env-file-if-exists=.env','server.mjs'],
                cwd=root.parent/'companion-demo',env=env,stdout=log,stderr=log)
            try:
                client=CompanionClient(f'http://127.0.0.1:{port}',conversation='isolated-live-check',timeout=45)
                until=time.monotonic()+15
                while True:
                    try: status=client.json('/api/status');break
                    except Exception:
                        if time.monotonic()>until or proc.poll() is not None:raise RuntimeError('Xiaoci startup failed')
                        time.sleep(.2)
                if not status['configured']:
                    result=dict(real_model=False,reason='LLM_API_KEY is not configured')
                else:
                    client.json('/api/wevisone/context',dict(session='live-check',observations=[]))
                    started=time.monotonic()
                    reply=client.chat('你好，小棘。用一句话和我打个招呼。','live-check',dict(reply='仅陪伴对话，未执行任务',status='仅对话',error=False))
                    result=dict(real_model=True,seconds=round(time.monotonic()-started,3),text=reply['text'],expression=reply['expression'],isolated_data=True)
                (root/'runtime').mkdir(exist_ok=True)
                (root/'runtime/companion-live-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(result,ensure_ascii=False))
            finally:
                proc.terminate();proc.wait(8)


if __name__=='__main__':main()
