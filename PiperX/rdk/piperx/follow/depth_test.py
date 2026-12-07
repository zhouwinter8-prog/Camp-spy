#!/usr/bin/env python3
"""读腕部相机深度流 (Y16) 测试。"""
import time

import cv2
import numpy as np

cap = cv2.VideoCapture(6, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"Y16 "))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

print("opened:", cap.isOpened())
n = 0
last = None
t0 = time.time()
while time.time() - t0 < 2.5:
    ok, f = cap.read()
    if ok:
        last = f
        n += 1
print(f"读帧 {n}, shape={None if last is None else last.shape}, dtype={None if last is None else last.dtype}")
if last is not None:
    arr = last.astype(np.uint16)
    print("深度 min/median/max =", int(arr.min()), int(np.median(arr)), int(arr.max()))
    # 中心区域
    h, w = arr.shape[:2]
    c = arr[int(h*0.3):int(h*0.7), int(w*0.3):int(w*0.7)]
    print("中心区域 median =", int(np.median(c)), "mm")
cap.release()
