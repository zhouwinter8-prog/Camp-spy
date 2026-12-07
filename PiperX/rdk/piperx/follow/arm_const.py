#!/usr/bin/env python3
"""对照实验：用 PiperArm 进模式，然后发"恒定目标"帧（与 arm_debug 相同手法）。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=5)
a.connect()
print("enter:", a.enter_can_control(), "enable:", a.enable())
time.sleep(0.3)

home = a.read_joints()
print("home:", [round(v, 2) for v in home])
st = a.p.GetArmStatus().arm_status
print("status:", st.ctrl_mode, st.mode_feed, st.motion_status, st.err_code)

vals = [int(round(v * 1000)) for v in home]
vals[0] = vals[0] + 3000          # J1 +3°
print("发送恒定目标 J1 =", vals[0] / 1000.0, "帧 40 次")

for i in range(40):
    a.p.JointCtrl(vals[0], vals[1], vals[2], vals[3], vals[4], vals[5])
    if i % 7 == 0:
        cur = a.read_joints()
        s = a.p.GetArmStatus().arm_status
        print(f"  i={i:2d} fb_J1={cur[0]:7.2f} motion={s.motion_status} err={s.err_code}")
    time.sleep(0.05)

time.sleep(0.5)
print("最终:", [round(v, 2) for v in a.read_joints()])

# 回原位
back = [int(round(v * 1000)) for v in home]
for i in range(40):
    a.p.JointCtrl(*back)
    time.sleep(0.05)
time.sleep(0.3)
print("回位后:", [round(v, 2) for v in a.read_joints()])

a.p.DisablePiper()
a.standby()
a.close()
