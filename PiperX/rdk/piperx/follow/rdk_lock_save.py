#!/usr/bin/env python3
"""把机械臂锁在"当前姿态"，并把它存成一个初始位档位。

流程：
  1. 读当前关节（示教模式下是软的）
  2. 发 MotionCtrl_2 退出示教 → 立刻用当前角度作为目标，锁住（防止朝残留目标冲）
  3. 锁 2 秒，校验没有跳变
  4. 存成 follow_home.json / pickup_home.json

  python3 rdk_lock_save.py --name follow
  python3 rdk_lock_save.py --name follow --dry    # 只看不动
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, "/home/sunrise/piperx/follow")
from piper_sdk import C_PiperInterface_V2   # noqa: E402

DIR = "/home/sunrise/piperx/follow"
J2_MIN = 48.1


def joints(p):
    j = p.GetArmJointMsgs().joint_state
    return [j.joint_1 / 1000.0, j.joint_2 / 1000.0, j.joint_3 / 1000.0,
            j.joint_4 / 1000.0, j.joint_5 / 1000.0, j.joint_6 / 1000.0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, choices=["follow", "pickup"])
    ap.add_argument("--j2-min", type=float, default=J2_MIN,
                    help="存档时校验用的 J2 下限；要存的位置低于它就传更小的值")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    p = C_PiperInterface_V2.get_instance(can_name="can1", judge_flag=False)
    p.ConnectPort()
    time.sleep(1.2)
    cur = joints(p)
    st = p.GetArmStatus().arm_status
    en = p.GetArmEnableStatus()
    print(f"[lock] 当前 {[round(v,1) for v in cur]}  ctrl={st.ctrl_mode} enable={en}")
    if not all(en):
        print("[lock] ⛔ 未使能，先别动")
        return 2
    if a.dry:
        print("[lock] --dry：不动")
        return 0

    # 先反复把当前角度写成目标，再切模式（顺序反了会朝残留目标冲）
    for _ in range(8):
        p.JointCtrl(*[int(round(v * 1000)) for v in cur])
        time.sleep(0.02)
    for _ in range(2):
        try:
            p.MotionCtrl_2(ctrl_mode=0x01, move_mode=0x01, move_spd_rate_ctrl=30,
                           is_mit_mode=0x00, residence_time=0, installation_pos=0x01)
        except Exception as e:
            print(f"[lock] MotionCtrl_2: {e}")
        time.sleep(0.3)

    # 锁 2 秒
    t0 = time.time()
    while time.time() - t0 < 2.0:
        p.JointCtrl(*[int(round(v * 1000)) for v in cur])
        time.sleep(0.02)
    now = joints(p)
    jump = max(abs(x - y) for x, y in zip(cur, now))
    st = p.GetArmStatus().arm_status
    e = p.GetArmEndPoseMsgs().end_pose
    g = p.GetArmGripperMsgs().gripper_state
    print(f"[lock] 锁住后 {[round(v,1) for v in now]}  跳变 {jump:.2f}°  ctrl={st.ctrl_mode}")
    print(f"[lock] 末端 X={e.X_axis/1000:.1f} Y={e.Y_axis/1000:.1f} Z={e.Z_axis/1000:.1f} mm "
          f"grip={g.grippers_angle} err={st.err_code}")
    if jump > 3.0:
        print("[lock] ⛔ 锁定过程位置跳变过大，不存档（已保持使能）")
        return 4

    j = [round(v, 1) for v in now]
    if j[1] < a.j2_min:
        print(f"[lock] ⛔ J2={j[1]:.1f} 低于下限 {a.j2_min}，不存档")
        return 5

    data = {
        "name": a.name,
        "note": ("跟随模式中位（不挡相机）" if a.name == "follow" else "抓取回放初始位"),
        "j": j,
        "recorded": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    path = os.path.join(DIR, f"{a.name}_home.json")
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[lock] 已保存 -> {path}")
    print(f"[lock] {data}")
    p.DisconnectPort()
    return 0


if __name__ == "__main__":
    sys.exit(main())
