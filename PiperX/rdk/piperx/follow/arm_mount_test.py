#!/usr/bin/env python3
"""试不同 installation_pos，看 J2（肩）能动多大范围——判断安装方式是否设错。"""
import time

from piper_sdk import C_PiperInterface_V2

p = C_PiperInterface_V2("can1")
p.ConnectPort()
time.sleep(1.2)


def j2():
    return p.GetArmJointMsgs().joint_state.joint_2 / 1000.0


def ep_z():
    return p.GetArmEndPoseMsgs().end_pose.Z_axis / 1000.0


print("firmware:", p.GetPiperFirmwareVersion(), " 初始 J2=%.2f Z=%.1f" % (j2(), ep_z()))

for pos in (0x01, 0x02, 0x03):
    print(f"\n=== installation_pos=0x{pos:02X} ===")
    p.MotionCtrl_2(0x01, 0x01, 20, 0x00, 0, pos)
    time.sleep(0.4)
    p.EnablePiper()
    time.sleep(0.6)
    p.MotionCtrl_2(0x01, 0x01, 20, 0x00, 0, pos)
    time.sleep(0.3)
    j0, z0 = j2(), ep_z()
    st = p.GetArmStatus().arm_status
    print(f"  起始 J2={j0:6.2f} Z={z0:7.1f} err={st.err_code} mode={st.mode_feed}")

    # 只动 J2，+8°，慢速
    js = p.GetArmJointMsgs().joint_state
    base = [js.joint_1, js.joint_2, js.joint_3, js.joint_4, js.joint_5, js.joint_6]
    for i in range(1, 31):
        t = i / 30.0
        p.JointCtrl(int(base[0]), int(base[1] + 8000 * t), int(base[2]),
                    int(base[3]), int(base[4]), int(base[5]))
        time.sleep(0.05)
    time.sleep(0.6)
    j1, z1 = j2(), ep_z()
    print(f"  +8°后 J2={j1:6.2f} (Δ{j1-j0:+5.2f}) Z={z1:7.1f} (Δ{z1-z0:+6.1f})")
    # 回位
    for i in range(1, 31):
        t = i / 30.0
        p.JointCtrl(int(base[0]), int(base[1] - 8000 * t), int(base[2]),
                    int(base[3]), int(base[4]), int(base[5]))
        time.sleep(0.05)
    time.sleep(0.5)

p.DisablePiper()
p.MotionCtrl_2(0x00, 0x01, 20, 0x00, 0, 0x01)
p.DisconnectPort()
print("\ndone")
