"""Real local RTMPose + JPEG HTTP ingress + background worker + skeleton preview."""
import base64
import http.client
import json
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from assistant.config import ROOT
from assistant.pipeline import Pipeline
from assistant.input.server import Handler
from assistant.perception.pose_service import configure_pose


def main():
    folder=ROOT/'runtime/pose-verification';folder.mkdir(parents=True,exist_ok=True)
    sample=folder/'mmpose-coco-sample.jpg'
    if not sample.exists():sample.write_bytes(urllib.request.urlopen('https://raw.githubusercontent.com/open-mmlab/mmpose/main/tests/data/coco/000000000785.jpg',timeout=20).read())
    with tempfile.TemporaryDirectory() as work:
        p=Pipeline(Path(work),30);p.pose_only=True;service=configure_pose(p,'rtmpose')
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.pipeline=p;server.source=None
        thread=threading.Thread(target=server.serve_forever);thread.start()
        try:
            until=time.monotonic()+15
            while p.state['pose']['status']=='loading' and time.monotonic()<until:time.sleep(.05)
            if p.state['pose']['status']!='ready':raise RuntimeError(p.state['pose'])
            connection=http.client.HTTPConnection(*server.server_address,timeout=5)
            connection.request('POST','/frame',sample.read_bytes(),{'Content-Type':'image/jpeg','X-Source-Time':'0'})
            response=connection.getresponse();receipt=json.loads(response.read());connection.close()
            if response.status!=202:raise RuntimeError(receipt)
            until=time.monotonic()+5
            while p.state['pose'].get('frame_id')!=receipt['frame_id'] and time.monotonic()<until:time.sleep(.01)
            preview=service.preview();pose=preview['pose']
            if not preview['png'] or not pose.get('people'):raise RuntimeError('real pose worker did not produce skeleton')
            (folder/'http-skeleton.png').write_bytes(base64.b64decode(preview['png']))
            report=dict(real_model=True,http_status=response.status,people=len(pose['people']),
                        keypoints_per_person=[len(row['keypoints']) for row in pose['people']],
                        inference_ms=pose['inference_ms'],posture=pose['posture'],
                        motion_requests=p.state.get('motion_requests',[]),scope='single official sample, not outdoor risk accuracy')
            (folder/'http-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(report,ensure_ascii=False))
        finally:
            service.close()
            if service.thread:service.thread.join(5)
            server.shutdown();server.server_close();thread.join();p.memory.close()


if __name__=='__main__':main()
