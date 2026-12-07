#!/usr/bin/env python3
"""确认 MediaPipe Hands 在这块板子上到底能不能用（用测试图）。"""
import sys
import time

import cv2
import mediapipe as mp

img_path = sys.argv[1] if len(sys.argv) > 1 else "/home/sunrise/piperx/follow/test_person.jpg"
img = cv2.imread(img_path)
print("image:", None if img is None else img.shape)

for cx in (0, 1):
    hands = mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2,
                                     model_complexity=cx,
                                     min_detection_confidence=0.3)
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    t0 = time.time()
    res = hands.process(rgb)
    n = len(res.multi_hand_landmarks) if res.multi_hand_landmarks else 0
    print(f"model_complexity={cx}: 检出 {n} 只手，耗时 {(time.time()-t0)*1000:.0f} ms")
    hands.close()
