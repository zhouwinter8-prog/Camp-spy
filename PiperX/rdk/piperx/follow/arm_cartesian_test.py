#!/usr/bin/env python3
"""验证笛卡尔控制：固定 X/Y/姿态，只加 Z，末端会不会纯竖直移动。
这是解决"上抬时往前伸"的正解——让控制器自己解 IK。"""
import time

from piper_sdk import C_PiperInterface_V2

p = C_PiperInterface_V2("can1")
p.ConnectPort()
time.sleep(1.2)


def ep():
    e = p.GetArmEndPoseMsgs().end_pose
    return (e.X_axis, e.Y_axis, e.Z_axis, e.RX_axis, e.RY_axis, e.RZ_axis)


def show(tag):
    e = ep()
    st = p.GetArmStatus().arm_status
    print(f"[{tag}] X={e[0]/1000:7.1f} Y={e[1]/1000:7.1f} Z={e[2]/1000:7.1f} "
          f"RX={e[3]/1000:6.1f} err={st.err_code} mode={st.mode_feed}")


p.EnablePiper()
time.sleep(0.6)
show("初始")

for move_mode in (0x00, 0x02):
    print(f"\n=== move_mode=0x{move_mode:02X} ===")
    p.MotionCtrl_2(0x01, move_mode, 20, 0x00, 0, 0x01)
    time.sleep(0.4)
    p.EnablePiper()
    time.sleep(0.4)
    p.MotionCtrl_2(0x01, move_mode, 20, 0x00, 0, 0x01)
    time.sleep(0.3)
    e0 = ep()
    show(f"mm=0x{move_mode:02X} 起点")
    # 只加 Z +30mm，X/Y/姿态保持不变，发 20 帧
    for i in range(1, 21):
        t = i / 20.0
        p.EndPoseCtrl(int(e0[0]), int(e0[1]), int(e0[2] + 30000 * t),
                      int(e0[3]), int(e0[4]), int(e0[5]))
        time.sleep(0.05)
    time.sleep(0.8)
    e1 = ep()
    show(f"mm=0x{move_mode:02X} +30mm Z")
    print(f"   ΔX={e1[0]/1000-e0[0]/1000:+7.1f}  ΔY={e1[1]/1000-e0[1]/1000:+7.1f}  "
          f"ΔZ={e1[2]/1000-e0[2]/1000:+7.1f}")
    # 回原位
    for i in range(1, 21):
        t = i / 20.0
        p.EndPoseCtrl(int(e0[0]), int(e0[1]), int(e0[2] - 0), int(e0[3]), int(e0[4]), int(e0[5]))
        time.sleep(0.05)
    time.sleep(0.6)
    show(f"mm=0x{move_mode:02X} 回位")

p.DisablePiper()
p.MotionCtrl_2(0x00, 0x01, 20, 0x00, 0, 0x01)
p.DisconnectPort()
print("\ndone")
