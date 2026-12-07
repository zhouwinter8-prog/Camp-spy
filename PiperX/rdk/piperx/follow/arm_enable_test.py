#!/usr/bin/env python3
"""只在"保持不动"的前提下验证：切模式 -> 使能 -> 观察状态 -> 失能。不下发任何位置指令。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=5)
a.connect()
print("初始:", [round(v, 2) for v in a.read_joints()], "使能:", a.enable_status())

print("切 CAN 控制模式:", a.enter_can_control())
print("使能:", a.enable())
time.sleep(0.4)
print("使能状态:", a.enable_status())

for i in range(6):
    st = a.p.GetArmStatus().arm_status
    j = a.read_joints()
    print(f"  t+{i*0.4:.1f}s  err={st.err_code}  motion={st.motion_status}  "
          f"J={[round(v,2) for v in j]}")
    if int(getattr(st, '_err_code', 0)) != 0:
        print("  ⚠️ 出现错误码，立即停止")
        break
    time.sleep(0.4)

print("失能:", not a.p.DisablePiper())
a.standby()
a.close()
print("done")
