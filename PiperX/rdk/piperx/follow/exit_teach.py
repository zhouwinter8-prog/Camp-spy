#!/usr/bin/env python3
"""退出拖动示教模式（ctrl_mode=2）回到 CAN 控制。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=30)
a.connect()
print("初始 mode =", a.ctrl_mode())
print("关节 =", [round(v, 1) for v in a.read_joints()])

try:
    a.p.MotionCtrl_1(emergency_stop=0x00, track_ctrl=0x00, grag_teach_ctrl=0x02)
    print("已发 结束拖动示教(0x02)")
except Exception as e:
    print("MotionCtrl_1 失败", e)
time.sleep(1.0)
print("之后 mode =", a.ctrl_mode())

for attempt in range(3):
    a.p.MotionCtrl_2(0x01, 0x01, 30, 0x00, 0, 0x01)
    time.sleep(0.8)
    m = a.ctrl_mode()
    print(f"  第{attempt+1}次切 CAN -> mode={m}")
    if m == 0x01:
        break

if a.ctrl_mode() == 0x01:
    print("✅ 已回到 CAN 控制模式")
    print("使能 =", a.enable_status())
else:
    print("❌ 仍在 mode=", a.ctrl_mode(), "（可能需要按一下机械臂上的示教按钮/按钮退出）")
a.close()
