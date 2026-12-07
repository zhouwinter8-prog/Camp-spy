#!/usr/bin/env python3
"""夹爪开合测试：找开/合对应的数值，并确认能夹住东西。"""
import sys
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=30)
a.connect()
a.enter_can_control()
a.enable()
a.move_mode = 0x01
a.resend_mode()


def grip():
    g = a.p.GetArmGripperMsgs().gripper_state
    return g.grippers_angle, g.grippers_effort, g.status_code


print("初始夹爪:", grip())
print("SDK 夹爪范围参数:", a.p.GetSDKGripperRangeParam() if hasattr(a.p, "GetSDKGripperRangeParam") else "n/a")

for name, angle, effort in (("完全打开", 70000, 1000),
                            ("夹紧", 0, 1500),
                            ("再打开", 70000, 1000)):
    print(f"\n>>> {name}: angle={angle} effort={effort}")
    t0 = time.time()
    while time.time() - t0 < 2.0:
        a.p.GripperCtrl(angle, effort, 0x01, 0x00)
        time.sleep(0.05)
    time.sleep(0.6)
    print("    反馈:", grip())

a.close()
