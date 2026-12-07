#!/usr/bin/env python3
"""在静态图片上验证 MediaPipe Pose + 重定向数学，并测单帧耗时。"""
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pose_mp import PoseEstimator
from retarget import Retargeter, draw_overlay

IMG = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    "~/piperx/follow/test_person.jpg")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser(
    "~/piperx/follow/pose_check.jpg")

frame = cv2.imread(IMG)
if frame is None:
    raise SystemExit(f"读不到图片: {IMG}")
print(f"image {frame.shape}")

est = PoseEstimator(running_mode="image")
print("mediapipe 模式:", est.mode)

t0 = time.time()
pose = est.process(frame)
dt = time.time() - t0
print(f"单帧推理: {dt*1000:.0f} ms")

if not pose:
    print("❌ 没有检测到人体")
    raise SystemExit(1)

print("\n关键点 world 坐标 (x,y,z,vis):")
for k in ("left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
          "left_wrist", "right_wrist", "left_hip", "right_hip"):
    if k in pose["world"]:
        p = pose["world"][k]
        print(f"  {k:<16} {p[0]:+.3f} {p[1]:+.3f} {p[2]:+.3f}  vis={p[3]:.2f}")

rt = Retargeter(side="right", mirror=True, home=(0, 60, -60, 0, 0, 0))
m = rt.measure(pose)
print("\n测量:", m)
if m and m.get("ok"):
    print("关节角:", [round(v, 1) for v in rt.to_joints(m)])
else:
    print("⚠️ 肩膀/肘/腕可见度不足，换一张更清楚的图")

vis = draw_overlay(frame.copy(), pose, None,
                   [f"{est.mode} {dt*1000:.0f}ms", f"measure={m}"])
cv2.imwrite(OUT, vis)
print(f"\n已写出标注图: {OUT}")
