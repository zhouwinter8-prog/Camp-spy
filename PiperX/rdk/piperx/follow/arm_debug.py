#!/usr/bin/env python3
"""排查 JointCtrl 无响应：打印状态、试不同 move_mode、看反馈变化。"""
import time

from piper_sdk import C_PiperInterface_V2

p = C_PiperInterface_V2("can1")
p.ConnectPort()
time.sleep(1.0)

print("protocol:", p.GetCurrentProtocolVersion(), "iface:", p.GetCurrentInterfaceVersion())
print("firmware:", p.GetPiperFirmwareVersion())


def show(tag):
    st = p.GetArmStatus().arm_status
    j = p.GetArmJointMsgs().joint_state
    print(f"[{tag}] ctrl={st.ctrl_mode} mode={st.mode_feed} motion={st.motion_status} "
          f"err={st.err_code} J={[round(x/1000,2) for x in (j.joint_1,j.joint_2,j.joint_3)]}")
    try:
        print("     ctrlcode151:", p.GetArmCtrlCode151())
    except Exception as e:
        print("     ctrlcode151 err", e)


show("初始")

print("\n切 CAN 控制 (move_mode=1)")
p.MotionCtrl_2(0x01, 0x01, 5, 0x00, 0, 0x01)
time.sleep(0.5)
show("切模式后")

print("使能")
p.EnablePiper()
time.sleep(0.5)
show("使能后")
print("驱动状态:", p.GetDriverStates() if hasattr(p, "GetDriverStates") else "n/a")

home = [p.GetArmJointMsgs().joint_state.joint_1,
        p.GetArmJointMsgs().joint_state.joint_2,
        p.GetArmJointMsgs().joint_state.joint_3]

for mm in (0x01, 0x00, 0x02):
    print(f"\n=== 试 move_mode={mm} ===")
    p.MotionCtrl_2(0x01, mm, 5, 0x00, 0, 0x01)
    time.sleep(0.3)
    show(f"mode={mm}")
    tgt = [home[0] + 3000, home[1], home[2]]
    for i in range(30):
        p.JointCtrl(int(tgt[0]), int(tgt[1]), int(tgt[2]),
                    int(p.GetArmJointMsgs().joint_state.joint_4),
                    int(p.GetArmJointMsgs().joint_state.joint_5),
                    int(p.GetArmJointMsgs().joint_state.joint_6))
        time.sleep(0.05)
    show(f"发完指令 mode={mm}")
    time.sleep(0.5)
    show(f"等 0.5s mode={mm}")
    # 回原位
    for i in range(30):
        p.JointCtrl(int(home[0]), int(home[1]), int(home[2]),
                    int(p.GetArmJointMsgs().joint_state.joint_4),
                    int(p.GetArmJointMsgs().joint_state.joint_5),
                    int(p.GetArmJointMsgs().joint_state.joint_6))
        time.sleep(0.05)

p.DisablePiper()
p.MotionCtrl_2(0x00, 0x01, 5, 0x00, 0, 0x01)
p.DisconnectPort()
print("\ndone")
