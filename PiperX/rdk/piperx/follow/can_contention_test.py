#!/usr/bin/env python3
"""对比：开/不开相机时，CAN 发送失败率。"""
import subprocess
import threading
import time

import cv2

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=30)
a.connect()
assert a.enter_can_control() and a.enable()

home = a.read_joints()


def send_loop(secs=4.0):
    fails = 0
    n = 0
    t0 = time.time()
    vals = [int(round(v * 1000)) for v in home]
    while time.time() - t0 < secs:
        try:
            a.p.JointCtrl(*vals)
            n += 1
        except Exception:
            fails += 1
        time.sleep(0.02)
    return n, fails


print("=== 无相机：50Hz 发送 4 秒 ===")
n, f = send_loop()
print(f"  发送 {n} 次，异常 {f}")

print("=== 开相机 640x480@30fps：再发 4 秒 ===")
cap = cv2.VideoCapture(7, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_FPS, 30)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
grabbing = {"run": True, "n": 0}


def grab():
    while grabbing["run"]:
        ok, _ = cap.read()
        if ok:
            grabbing["n"] += 1


th = threading.Thread(target=grab, daemon=True)
th.start()
n, f = send_loop()
grabbing["run"] = False
th.join(timeout=1)
print(f"  发送 {n} 次，异常 {f}，相机帧 {grabbing['n']}")
cap.release()

print("=== 关相机后：再发 4 秒 ===")
n, f = send_loop()
print(f"  发送 {n} 次，异常 {f}")

a.p.DisablePiper()
a.standby()
a.close()
