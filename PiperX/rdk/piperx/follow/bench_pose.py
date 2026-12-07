#!/usr/bin/env python3
"""测 MediaPipe 在 RDK X5 上的推理速度（不同分辨率/复杂度）。"""
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pose_mp import PoseEstimator

img = cv2.imread(os.path.expanduser("~/piperx/follow/test_person.jpg"))
if img is None:
    raise SystemExit("no test image")

for size in (640, 480, 320):
    frame = cv2.resize(img, (size, int(size * img.shape[0] / img.shape[1])))
    est = PoseEstimator(running_mode="video")
    # 预热
    for i in range(2):
        est.process(frame, i * 33)
    n = 10
    t0 = time.time()
    got = 0
    for i in range(n):
        p = est.process(frame, 100 + i * 33)
        got += 1 if p else 0
    dt = (time.time() - t0) / n
    print(f"size={frame.shape[1]}x{frame.shape[0]}  {dt*1000:7.1f} ms/frame  "
          f"= {1/dt:5.1f} FPS   detected={got}/{n}")
    est.close()
