#!/usr/bin/env python3
"""把机械臂"当前姿态"存成一个初始位档位。

  python3 rdk_save_home.py --name follow     # 跟随模式中位
  python3 rdk_save_home.py --name pickup     # 抓取回放初始位
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, "/home/sunrise/piperx/follow")
from piper_sdk import C_PiperInterface_V2   # noqa: E402

DIR = "/home/sunrise/piperx/follow"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, choices=["follow", "pickup"])
    ap.add_argument("--samples", type=int, default=6)
    a = ap.parse_args()

    p = C_PiperInterface_V2.get_instance(can_name="can1", judge_flag=False)
    p.ConnectPort()
    time.sleep(1.0)

    vals = []
    for i in range(a.samples):
        time.sleep(0.6)
        j = p.GetArmJointMsgs().joint_state
        v = [j.joint_1 / 1000.0, j.joint_2 / 1000.0, j.joint_3 / 1000.0,
             j.joint_4 / 1000.0, j.joint_5 / 1000.0, j.joint_6 / 1000.0]
        g = p.GetArmGripperMsgs().gripper_state
        e = p.GetArmEndPoseMsgs().end_pose
        st = p.GetArmStatus().arm_status
        vals.append(v)
        print(f"[save] [{i}] {[round(x,1) for x in v]}  Z={e.Z_axis/1000:.1f} "
              f"grip={g.grippers_angle} ctrl={st.ctrl_mode}", flush=True)
    p.DisconnectPort()

    # 稳定性检查
    spans = [max(c) - min(c) for c in zip(*vals)]
    dmax = max(spans)
    print(f"[save] 各轴抖动 {[round(s,2) for s in spans]}  最大 {dmax:.2f}°")
    if dmax > 1.5:
        print("[save] ⛔ 姿态还在动，先让它停稳再存")
        return 3

    j = [round(sum(c) / len(c), 1) for c in zip(*vals)]
    if j[1] < 48.1:
        print(f"[save] ⛔ J2={j[1]:.1f} 低于后侧极限 48.1")
        return 4
    if not (-150.0 <= j[0] <= 150.0):
        print(f"[save] ⛔ J1={j[0]:.1f} 超出 ±150")
        return 4

    data = {
        "name": a.name,
        "note": ("跟随模式中位（不挡相机）" if a.name == "follow" else "抓取回放初始位"),
        "j": j,
        "recorded": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    path = os.path.join(DIR, f"{a.name}_home.json")
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[save] 已保存 -> {path}")
    print(f"[save] {data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
