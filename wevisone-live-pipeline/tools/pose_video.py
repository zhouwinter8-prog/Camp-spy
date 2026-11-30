"""Feed a file/webcam through RTMPose and save skeleton overlay + posture JSONL."""
import argparse
import json
import time
from pathlib import Path
from assistant.perception.pose_backend import RTMPoseBackend
from assistant.perception.posture import PostureMonitor


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',help='Video path or webcam:0')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--max-frames',type=int,default=0)
    args=parser.parse_args()
    import cv2
    model=RTMPoseBackend();monitor=PostureMonitor()
    cap=cv2.VideoCapture(int(args.source[7:]) if args.source.startswith('webcam:') else args.source)
    if not cap.isOpened():raise RuntimeError('cannot open video source')
    args.out.mkdir(parents=True,exist_ok=True);writer=None;frame_id=0;started=time.monotonic();events=0
    fps=cap.get(cv2.CAP_PROP_FPS) or 10
    try:
        with (args.out/'posture.jsonl').open('w',encoding='utf-8') as ledger:
            while True:
                okay,image=cap.read()
                if not okay:break
                frame_id+=1;timestamp=time.monotonic()-started if args.source.startswith('webcam:') else (frame_id-1)/fps
                _,encoded=cv2.imencode('.jpg',image);tick=time.monotonic()
                people,size=model.infer(encoded.tobytes());result=monitor.update(people,size,timestamp)
                ledger.write(json.dumps(dict(frame_id=frame_id,source_ts=timestamp,people=people,posture=result,inference_ms=round((time.monotonic()-tick)*1000,2)),ensure_ascii=False)+'\n')
                if result.get('event'):events+=1
                from rtmlib import draw_skeleton
                import numpy as np
                if people:image=draw_skeleton(image,np.array([p['keypoints'] for p in people]),np.array([p['keypoint_scores'] for p in people]),kpt_thr=.55,openpose_skeleton=False)
                cv2.putText(image,result['status'],(12,28),cv2.FONT_HERSHEY_SIMPLEX,.7,(0,200,255),2)
                if writer is None:writer=cv2.VideoWriter(str(args.out/'pose-overlay.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps,(image.shape[1],image.shape[0]))
                writer.write(image)
                if args.max_frames and frame_id>=args.max_frames:break
        print(json.dumps(dict(frames=frame_id,events=events,output=str(args.out)),ensure_ascii=False))
    finally:
        cap.release()
        if writer:writer.release()


if __name__=='__main__':main()
