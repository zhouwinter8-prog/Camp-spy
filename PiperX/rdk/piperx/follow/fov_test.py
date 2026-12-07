#!/usr/bin/env python3
"""对比不同分辨率下的取景范围（判断相机是不是裁切输出）。"""
import sys

import cv2

from camera import resolve_source

src = resolve_source("auto")
idx = int(str(src).replace("/dev/video", ""))
print("node:", src)

for (w, h) in ((640, 480), (1280, 720), (1280, 800), (848, 480)):
    cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
    if not cap.isOpened():
        print(f"{w}x{h}: open fail")
        continue
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    ok, f = cap.read()
    if not ok:
        print(f"{w}x{h}: read fail (negotiated {int(cap.get(3))}x{int(cap.get(4))})")
        cap.release()
        continue
    out = f"/tmp/fov_{f.shape[1]}x{f.shape[0]}.jpg"
    cv2.imwrite(out, f)
    print(f"请求 {w}x{h} -> 实际 {f.shape[1]}x{f.shape[0]}  存 {out}")
    cap.release()
