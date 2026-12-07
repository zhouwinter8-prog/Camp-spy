#!/usr/bin/env python3
"""实时监视：相机 -> MediaPipe -> 角度，不动臂。用来确认取景和检测质量。

用法: python3 monitor.py [秒数] [相机索引] [输出目录]
"""
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pose_mp import PoseEstimator
from retarget import Retargeter, draw_overlay

dur = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
idx = int(sys.argv[2]) if len(sys.argv) > 2 else 6
outdir = sys.argv[3] if len(sys.argv) > 3 else "/tmp/monitor"
os.makedirs(outdir, exist_ok=True)

cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
if not cap.isOpened():
    raise SystemExit(f"打不开 camera {idx}")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_FPS, 30)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

est = PoseEstimator(running_mode="video", complexity=0)
print("pose mode:", est.mode)

rt = Retargeter(side=sys.argv[4] if len(sys.argv) > 4 else "right")

t0 = time.time()
frames = 0
detected = 0
snap = 0
last_snap = 0.0
recent = []
while time.time() - t0 < dur:
    ok, frame = cap.read()
    if not ok:
        print("读帧失败")
        break
    frames += 1
    pose = est.process(frame, int((time.time() - t0) * 1000))
    m = rt.measure(pose) if pose else None
    if m and m.get("ok"):
        detected += 1
        recent.append((m["az"], m["elev"], m["flex"]))
    now = time.time()
    if now - last_snap > 3.0:
        last_snap = now
        snap += 1
        lines = [f"t={now-t0:4.1f}s det={'Y' if m and m.get('ok') else 'N'}"]
        if m and m.get("ok"):
            lines.append(f"az={m['az']:6.1f} elev={m['elev']:6.1f} flex={m['flex']:6.1f} vis={m['vis']:.2f}")
        elif m:
            lines.append(f"vis too low: {m.get('vis')}")
        vis = draw_overlay(frame, pose, None, lines)
        p = os.path.join(outdir, f"snap{snap:02d}.jpg")
        cv2.imwrite(p, vis)
        print(p, lines[-1])

dt = time.time() - t0
print(f"\n合计 {frames} 帧 / {dt:.1f}s = {frames/dt:.1f} FPS(SDK), 检测率 {detected/max(frames,1)*100:.0f}%")
if recent:
    a = np.array(recent)
    print(f"az   {a[:,0].min():7.1f} .. {a[:,0].max():7.1f}  (中位 {np.median(a[:,0]):6.1f})")
    print(f"elev {a[:,1].min():7.1f} .. {a[:,1].max():7.1f}  (中位 {np.median(a[:,1]):6.1f})")
    print(f"flex {a[:,2].min():7.1f} .. {a[:,2].max():7.1f}  (中位 {np.median(a[:,2]):6.1f})")
cap.release()
est.close()
