#!/usr/bin/env python3
"""比较 model_complexity 0/1 的速度。"""
import os
import sys
import time

import cv2
import mediapipe as mp
import numpy as np

img = cv2.imread(os.path.expanduser("~/piperx/follow/test_person.jpg"))
img = cv2.resize(img, (640, 480))

for c in (0, 1):
    pose = mp.solutions.pose.Pose(static_image_mode=False, model_complexity=c,
                                  smooth_landmarks=True,
                                  min_detection_confidence=0.5,
                                  min_tracking_confidence=0.5)
    rgb = np.ascontiguousarray(img[:, :, ::-1])
    for i in range(2):
        pose.process(rgb)
    n = 8
    t0 = time.time()
    ok = 0
    for i in range(n):
        ok += 1 if pose.process(rgb).pose_landmarks else 0
    dt = (time.time() - t0) / n
    print(f"complexity={c}: {dt*1000:6.1f} ms/frame = {1/dt:5.1f} FPS  detected={ok}/{n}")
    pose.close()
