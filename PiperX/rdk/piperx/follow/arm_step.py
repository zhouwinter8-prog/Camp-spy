#!/usr/bin/env python3
"""单关节小步测试 + 每帧状态打印，定位为什么不动。"""
import sys
import time

from arm import PiperArm

J = int(sys.argv[1]) if len(sys.argv) > 1 else 0
DEG = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0

a = PiperArm(can="can1", speed_rate=5)
a.connect()
print("enter:", a.enter_can_control())
print("enable:", a.enable())
time.sleep(0.3)

home = a.read_joints()
print("home:", [round(v, 2) for v in home])
st = a.p.GetArmStatus().arm_status
print("status:", st.ctrl_mode, st.mode_feed, st.motion_status, st.err_code)

target = list(home)
target[J] += DEG
print(f"target J{J+1}={target[J]:.2f}")

a.last_cmd = list(home)
for i in range(40):
    step = [h + (t - h) * min(1.0, (i + 1) / 20.0) for h, t in zip(home, target)]
    a.send_joints(step)
    if i % 8 == 0:
        cur = a.read_joints()
        s = a.p.GetArmStatus().arm_status
        print(f"  i={i:2d} cmd_J{J+1}={step[J]:6.2f} fb_J{J+1}={cur[J]:6.2f} "
              f"motion={s.motion_status} err={s.err_code}")
    time.sleep(0.05)

time.sleep(0.4)
cur = a.read_joints()
print("最终:", [round(v, 2) for v in cur])

# 回位
for i in range(30):
    step = [c + (h - c) * (i + 1) / 30.0 for c, h in zip(cur, home)]
    a.send_joints(step)
    time.sleep(0.05)

a.hold()
try:
    a.p.DisablePiper()
except Exception:
    pass
a.standby()
a.close()
print("done")
