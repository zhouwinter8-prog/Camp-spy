#!/usr/bin/env python3
"""测腕部相机节点在不同分辨率下能不能出帧。"""
import sys

import cv2

node = int(sys.argv[1]) if len(sys.argv) > 1 else 4
for (w, h) in ((424, 240), (640, 480), (640, 360), (848, 480)):
    cap = cv2.VideoCapture(node, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    got = 0
    for _ in range(6):
        ok, f = cap.read()
        if ok:
            got += 1
    real = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    print(f"请求 {w}x{h} -> 实际 {real[0]}x{real[1]}  读到 {got}/6 帧")
    cap.release()
