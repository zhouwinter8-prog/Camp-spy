#!/usr/bin/env python3
"""机械臂连通性检查：只切模式、不使能、不下发运动指令。"""
import sys
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=10)
a.connect()
print("固件:", a.firmware())
print("使能状态:", a.enable_status())
print("当前关节(deg):", [round(v, 2) for v in a.read_joints()])
print("当前模式:", a.ctrl_mode())

print("\n切 CAN 控制模式…")
ok = a.enter_can_control()
print("结果:", ok, " 模式现在是:", a.ctrl_mode())
time.sleep(0.5)
print("使能状态:", a.enable_status())

print("\n回待机…")
a.standby()
time.sleep(0.5)
print("模式现在是:", a.ctrl_mode())
a.close()
