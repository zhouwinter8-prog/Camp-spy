#!/usr/bin/env python3
"""示教录制：把机械臂被手拖动时的关节轨迹按 30 Hz 记下来，存成 JSON。

用法（在 RDK 上）：
    PYTHONPATH=~/piperx/pylibs2 python3 teach_record.py --seconds 90
    PYTHONPATH=~/piperx/pylibs2 python3 teach_record.py --seconds 90 --enter-teach

不使能/不发运动指令，只读反馈；示教模式下机械臂是"重力补偿"，可以用手摆。
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, "/home/sunrise/piperx/follow")
from piper_sdk import C_PiperInterface_V2   # noqa: E402

HOME = [49.3, 48.1, -28.3, -5.7, 3.2, 7.6]


def joints(p):
    j = p.GetArmJointMsgs().joint_state
    return [j.joint_1 / 1000.0, j.joint_2 / 1000.0, j.joint_3 / 1000.0,
            j.joint_4 / 1000.0, j.joint_5 / 1000.0, j.joint_6 / 1000.0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--can", default="can1")
    ap.add_argument("--seconds", type=float, default=90.0)
    ap.add_argument("--hz", type=float, default=30.0)
    ap.add_argument("--out", default="")
    ap.add_argument("--name", default="",
                    help="动作名，存成 /home/sunrise/piperx/follow/taught_<name>.json")
    ap.add_argument("--enter-teach", action="store_true",
                    help="主动发拖动示教指令（默认等它自己进示教模式）")
    a = ap.parse_args()

    p = C_PiperInterface_V2.get_instance(can_name=a.can, judge_flag=False)
    p.ConnectPort()
    time.sleep(1.2)

    st = p.GetArmStatus().arm_status
    print(f"[rec] 初始 ctrl_mode={st.ctrl_mode} enable={p.GetArmEnableStatus()}", flush=True)

    if a.enter_teach and st.ctrl_mode != 2:
        print("[rec] 发送拖动示教指令 grag_teach_ctrl=0x01 ……", flush=True)
        try:
            p.MotionCtrl_1(0x00, 0x00, 0x01)
        except Exception as e:
            print(f"[rec] 指令失败: {e}", flush=True)

    # 等进示教模式（最多 30 秒）
    t0 = time.time()
    while time.time() - t0 < 30:
        st = p.GetArmStatus().arm_status
        if st.ctrl_mode == 2:
            print(f"[rec] 已进入示教模式（{time.time()-t0:.1f}s）", flush=True)
            break
        if time.time() - t0 > 20 and int(time.time() - t0) % 5 == 0:
            print(f"[rec] 还在等示教模式（当前 ctrl={st.ctrl_mode}）", flush=True)
        time.sleep(0.2)
    else:
        st = p.GetArmStatus().arm_status
        print(f"[rec] ⚠️ 没进示教模式（ctrl={st.ctrl_mode}），照样记录，"
              f"但你可能拖不动它", flush=True)

    print(f"[rec] 等待开始：按一下机械臂上的示教按钮，或者用手拖动它", flush=True)
    print(f"[rec] 检测到进入示教模式 / 关节角变化 >2° 就自动开始录", flush=True)
    ref = joints(p)
    t_wait = time.time()
    started = False
    while time.time() - t_wait < 180:
        m = p.GetArmStatus().arm_status.ctrl_mode
        j = joints(p)
        moved = max(abs(a - b) for a, b in zip(j, ref))
        if moved > 1.5:
            print(f"[rec] 开始！(ctrl={m}, 位移={moved:.1f}°)", flush=True)
            started = True
            break
        if int(time.time() - t_wait) % 10 == 0 and time.time() - t_wait > 1:
            print(f"[rec] 还在等（ctrl={m}, 位移={moved:.1f}°）…", flush=True)
            time.sleep(1.0)
        time.sleep(0.1)
    if not started:
        print("[rec] ⛔ 等了 180 秒没有动作，放弃", flush=True)
        p.DisconnectPort()
        return 2

    frames = []
    t_start = time.time()
    next_t = t_start
    last_move = t_start
    prev = None
    g_angle = 0
    while True:
        now = time.time()
        if now - t_start > a.seconds:
            break
        j = joints(p)
        g = p.GetArmGripperMsgs().gripper_state
        g_angle = g.grippers_angle
        e = p.GetArmEndPoseMsgs().end_pose
        frames.append([round(now - t_start, 3)] +
                      [round(v, 2) for v in j] +
                      [int(g_angle), round(e.Z_axis / 1000.0, 1)])
        if prev is not None and max(abs(x - y) for x, y in zip(j, prev)) > 0.3:
            last_move = now
        prev = j
        # 起来以后如果连续 5 秒不动，认为做完了
        if now - t_start > 4.0 and now - last_move > 6.0:
            print("[rec] 检测到已静止 6 秒，结束", flush=True)
            break
        if len(frames) % int(a.hz * 5) == 0:
            left = a.seconds - (now - t_start)
            print(f"[rec] {now - t_start:5.1f}s / {a.seconds:.0f}s  剩 {left:.0f}s  "
                  f"J={[round(v,1) for v in j]}", flush=True)
        next_t += 1.0 / a.hz
        sleep = next_t - time.time()
        if sleep > 0:
            time.sleep(sleep)

    # ---- 自动裁掉首尾静止，只留动作本体 ----
    def mov(i):
        if i <= 0:
            return 0.0
        return max(abs(x - y) for x, y in zip(frames[i][1:7], frames[i - 1][1:7]))

    first = next((i for i in range(len(frames)) if mov(i) > 0.15), 0)
    last = len(frames) - 1
    for i in range(len(frames) - 1, -1, -1):
        if mov(i) > 0.15:
            last = i
            break
    pad = int(a.hz * 0.5)
    i0 = max(0, first - pad)
    i1 = min(len(frames) - 1, last + pad)
    if last - first < a.hz * 0.3:
        print("[rec] ⚠️ 几乎没检测到动作，保留全部帧", flush=True)
        i0, i1 = 0, len(frames) - 1
    t_off = frames[i0][0]
    frames = [[round(f[0] - t_off, 3)] + f[1:] for f in frames[i0:i1 + 1]]
    print(f"[rec] 自动裁剪：原始 {t_off:.2f}s 起，保留 {len(frames)} 帧 / "
          f"{frames[-1][0]:.1f}s", flush=True)

    if not a.out:
        if a.name:
            a.out = f"/home/sunrise/piperx/follow/taught_{a.name}.json"
        else:
            a.out = "/home/sunrise/piperx/follow/taught_pickup.json"

    dur = frames[-1][0] if frames else 0.0
    data = {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "name": a.name or "pickup",
        "hz": a.hz,
        "duration": dur,
        "home": HOME,
        "home_j2min": 48.1,
        "fields": ["t", "j1", "j2", "j3", "j4", "j5", "j6", "gripper", "z_mm"],
        "frames": frames,
    }
    with open(a.out, "w") as f:
        json.dump(data, f)
    print(f"[rec] 已保存 {len(frames)} 帧 / {dur:.1f}s -> {a.out}", flush=True)

    # 摘要
    if frames:
        cols = list(zip(*[fr[1:7] for fr in frames]))
        names = ["J1", "J2", "J3", "J4", "J5", "J6"]
        for n, c in zip(names, cols):
            print(f"[rec]   {n}: {min(c):7.1f} ~ {max(c):7.1f}  跨度 {max(c)-min(c):5.1f}°",
                  flush=True)
        zs = [fr[8] for fr in frames]
        imin = zs.index(min(zs))
        print(f"[rec]   末端 Z: {min(zs):.1f} ~ {max(zs):.1f} mm", flush=True)
        print(f"[rec]   最低点在 {frames[imin][0]:.2f}s（第 {imin} 帧，Z={min(zs):.1f}）"
              f" -> 夹取判定可用这一帧", flush=True)
        print(f"[rec]   帧字节数 {os.path.getsize(a.out) / 1024:.0f} KB", flush=True)
    p.DisconnectPort()
    return 0


if __name__ == "__main__":
    sys.exit(main())
