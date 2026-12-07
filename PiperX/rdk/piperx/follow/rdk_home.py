#!/usr/bin/env python3
"""把 RDK 上的机械臂慢慢搬回某个初始位（分阶段，10°/s）。

  --home pickup   抓取回放用的初始位（pickup_home.json）
  --home follow   跟随模式的中位（follow_home.json，不挡相机）

阶段顺序按当前高度自适应：臂低先抬 J3；臂高先转 J1/J2 再降 J3。
J2 全程不低于后侧硬极限（48.1°）。
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, "/home/sunrise/piperx/follow")
from arm import PiperArm        # noqa: E402

HOMES_DIR = "/home/sunrise/piperx/follow"
J2_MIN = 48.1
DEG_S = 10.0
CAN = "can1"


def load_home(name):
    p = os.path.join(HOMES_DIR, f"{name}_home.json")
    if os.path.exists(p):
        d = json.load(open(p))
        return [float(v) for v in d["j"]]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home", choices=["pickup", "follow"], default="pickup")
    ap.add_argument("--deg-s", type=float, default=DEG_S)
    a = ap.parse_args()

    HOME = load_home(a.home)
    if HOME is None:
        print(f"[home] ⛔ 没有 {a.home}_home.json")
        return 2
    print(f"[home] 目标档位 = {a.home}  {HOME}")

    arm = PiperArm(can=CAN, speed_rate=30)
    arm.connect()
    cur = arm.read_joints()
    en = arm.p.GetArmEnableStatus()
    st = arm.p.GetArmStatus().arm_status
    print(f"[home] 当前 {[round(v,1) for v in cur]}  ctrl={st.ctrl_mode} enable={en}")
    if not all(en) or arm.ctrl_mode() != 0x01:
        print("[home] 检测到未在 CAN 使能态（可能闲置退回示教模式），自动重新切 CAN 并使能...")
        if not arm.enter_can_control() or not arm.enable():
            print("[home] ⛔ 自动使能失败，退出")
            return 2
        cur = arm.read_joints()

    target = list(HOME)
    target[1] = max(J2_MIN, HOME[1])          # 目标 J2 不低于后侧极限
    print(f"[home] 目标 {[round(v,1) for v in target]}（J2 限位 [{J2_MIN}, 170]）")

    arm.move_mode = 0x01
    arm.resend_mode()
    time.sleep(0.3)


    def move_to(tgt, label):
        start = arm.read_joints()
        d = max(abs(a - b) for a, b in zip(tgt, start))
        if d < 0.3:
            print(f"[move] {label}: 已到位")
            return True
        dur = max(1.0, d / a.deg_s)
        n = int(dur * 50)
        print(f"[move] {label}: 最大差 {d:.1f}°，{dur:.1f}s（{d/dur:.1f}°/s S曲线）", flush=True)
        t_tick = time.monotonic()
        for i in range(n):
            k_lin = (i + 1) / n
            k = 0.5 - 0.5 * math.cos(math.pi * k_lin)
            step = [s + (t - s) * k for s, t in zip(start, tgt)]
            step[1] = max(step[1], J2_MIN)     # 全程不许低于后侧极限
            arm.send_joints(step)
            t_tick += 0.02
            slp = t_tick - time.monotonic()
            if slp > 0:
                time.sleep(slp)
        time.sleep(0.3)
        now = arm.read_joints()
        print(f"[move] {label}: {[round(v,1) for v in now]}")
        return True

    s = list(cur)
    # 阶段顺序按"当前高度"自适应：
    #   臂低（J3 靠近 0）→ 先抬 J3 离开支撑面，再转 J1/J2，最后收 J3
    #   臂高（J3 很负） → 先在原位转 J1/J2（悬空旋转没有干涉），最后再降 J3
    arm_low = (s[2] > target[2])          # J3 更大 = 更靠近下方极限
    if arm_low:
        print(f"[home] 臂处于低位(J3={s[2]:.1f}) → 先抬 J3")
        move_to([s[0], s[1], target[2], s[3], s[4], s[5]], "① 抬 J3")
        s = arm.read_joints()
        move_to([target[0], s[1], s[2], s[3], s[4], s[5]], "② J1")
        s = arm.read_joints()
        move_to([s[0], target[1], s[2], s[3], s[4], s[5]], "③ J2")
        move_to(target, "④ J4/J5/J6")
    else:
        print(f"[home] 臂处于高位(J3={s[2]:.1f}) → 先转 J1/J2，最后降 J3")
        move_to([target[0], s[1], s[2], s[3], s[4], s[5]], "① J1")
        s = arm.read_joints()
        move_to([s[0], target[1], s[2], s[3], s[4], s[5]], "② J2")
        s = arm.read_joints()
        move_to([s[0], s[1], target[2], s[3], s[4], s[5]], "③ 降 J3")
        move_to(target, "④ J4/J5/J6")

    j = arm.read_joints()
    e = arm.read_pose()
    st = arm.p.GetArmStatus().arm_status
    print(f"[home] 完成 {[round(v,1) for v in j]}")
    print(f"[home] 末端 X={e[0]/1000:.1f} Y={e[1]/1000:.1f} Z={e[2]/1000:.1f} mm "
          f"ctrl={st.ctrl_mode} err={st.err_code}")
    print(f"[home] 偏差 {[round(a-b,1) for a, b in zip(j, target)]}")
    arm.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
