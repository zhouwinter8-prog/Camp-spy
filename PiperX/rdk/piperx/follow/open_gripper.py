#!/usr/bin/env python3
"""退出后整理：夹爪完全张开。"""
import time

from arm import PiperArm

a = PiperArm()
a.connect()
a.enter_can_control()
a.enable()
for _ in range(20):
    a.p.GripperCtrl(70000, 1200, 0x01, 0)
    time.sleep(0.05)
time.sleep(0.8)
g = a.p.GetArmGripperMsgs().gripper_state
print(f"夹爪角度 {g.grippers_angle} (70000=全开)  使能={all(a.p.GetArmEnableStatus())}")
a.close()
