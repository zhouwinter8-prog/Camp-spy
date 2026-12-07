#!/usr/bin/env python3
"""假设：使能后需要重发 MotionCtrl_2 才接受关节指令。验证之。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=10)
a.connect()
print("enter:", a.enter_can_control(), "enable:", a.enable())
time.sleep(0.3)

print("使能后重发 MotionCtrl_2 …")
a.p.MotionCtrl_2(0x01, 0x01, a.speed_rate, 0x00, 0, 0x01)
time.sleep(0.3)

home = a.read_joints()
print("home:", [round(v, 2) for v in home])
st = a.p.GetArmStatus().arm_status
print("status:", st.ctrl_mode, st.mode_feed, st.motion_status, st.err_code)

vals = [int(round(v * 1000)) for v in home]
vals[0] += 3000
print("目标 J1 =", vals[0] / 1000.0)
for i in range(40):
    a.p.JointCtrl(*vals)
    if i % 8 == 0:
        print(f"  i={i:2d} fb_J1={a.read_joints()[0]:7.2f} "
              f"motion={a.p.GetArmStatus().arm_status.motion_status}")
    time.sleep(0.05)
time.sleep(0.5)
print("最终:", [round(v, 2) for v in a.read_joints()])

back = [int(round(v * 1000)) for v in home]
for i in range(40):
    a.p.JointCtrl(*back)
    time.sleep(0.05)
time.sleep(0.3)
print("回位:", [round(v, 2) for v in a.read_joints()])

a.p.DisablePiper()
a.standby()
a.close()
