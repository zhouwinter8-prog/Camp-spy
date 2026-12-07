#!/usr/bin/env python3
"""回放示教轨迹的某一段。默认 50% 速度，关节按 50 Hz 插值下发。

  --from/--to  秒（相对录制起点）
  --speed      播放速度倍率（0.5 = 一半速度）
  --dry        只打印计划，不动机电
  --gripper    同时回放录到的夹爪角度
"""
import argparse
import json
import math
import sys
import time

sys.path.insert(0, "/home/sunrise/piperx/follow")
from piper_sdk import C_PiperInterface_V2   # noqa: E402

# 回放只守硬件极限，不套用跟随模式的策略限位（否则轨迹会被剪歪）
J1_MIN, J1_MAX = -150.0, 150.0
J2_MIN = 0.0
J2_MAX = 170.0
J3_MIN, J3_MAX = -170.0, 0.0
FILE = "/home/sunrise/piperx/follow/taught_pickup.json"


def joints(p):
    j = p.GetArmJointMsgs().joint_state
    return [j.joint_1 / 1000.0, j.joint_2 / 1000.0, j.joint_3 / 1000.0,
            j.joint_4 / 1000.0, j.joint_5 / 1000.0, j.joint_6 / 1000.0]


def clamp(j):
    out = list(j)
    out[0] = max(J1_MIN, min(J1_MAX, out[0]))
    out[1] = max(J2_MIN, min(J2_MAX, out[1]))
    out[2] = max(J3_MIN, min(J3_MAX, out[2]))
    return out


def lerp_frames(frames, t):
    """在录制帧之间线性插值，返回 [j1..j6, gripper]."""
    if t <= frames[0][0]:
        f = frames[0]
        return f[1:7], f[7]
    if t >= frames[-1][0]:
        f = frames[-1]
        return f[1:7], f[7]
    lo, hi = 0, len(frames) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if frames[mid][0] <= t:
            lo = mid
        else:
            hi = mid
    a, b = frames[lo], frames[hi]
    span = max(b[0] - a[0], 1e-6)
    k = (t - a[0]) / span
    j = [x + (y - x) * k for x, y in zip(a[1:7], b[1:7])]
    g = a[7] + (b[7] - a[7]) * k
    return j, g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=FILE)
    ap.add_argument("--from", dest="t0", type=float, default=4.04)
    ap.add_argument("--to", dest="t1", type=float, default=16.40)
    ap.add_argument("--speed", type=float, default=0.5)
    ap.add_argument("--gripper", action="store_true")
    ap.add_argument("--open-full", type=int, default=100000,
                    help="抓取阶段把夹爪开到多大（默认 100000 = 全开）")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    d = json.load(open(a.file))
    frames = [f for f in d["frames"] if a.t0 <= f[0] <= a.t1]
    if len(frames) < 2:
        print("⛔ 区间里没有帧")
        return 2

    # 找出"开始闭合"的时刻：录制里夹爪从最大张开往下掉的第一帧
    gs = [f[7] for f in frames]
    gmax = max(gs)
    gmax_i = gs.index(gmax)
    close_i = len(frames) - 1
    for i in range(gmax_i, len(frames)):
        if frames[i][7] < gmax - 2000:
            close_i = i
            break
    t_close = frames[close_i][0]

    j_start = clamp(frames[0][1:7])
    j_end = clamp(frames[-1][1:7])
    dur = (frames[-1][0] - frames[0][0]) / a.speed
    print(f"[play] 文件 {a.file}")
    print(f"[play] 区间 {frames[0][0]:.2f}~{frames[-1][0]:.2f}s  {len(frames)} 帧")
    print(f"[play] 速度 {a.speed:.2f}x  ->  实际播放 {dur:.1f} 秒")
    print(f"[play] 起点 {[round(v,1) for v in j_start]}  Z={frames[0][8]:.1f}")
    print(f"[play] 终点 {[round(v,1) for v in j_end]}  Z={frames[-1][8]:.1f}")
    zs = [f[8] for f in frames]
    print(f"[play] 该段 Z {min(zs):.1f} ~ {max(zs):.1f} mm")
    if a.gripper:
        gs2 = [f[7] for f in frames]
        print(f"[play] 夹爪录制值 {min(gs2)} ~ {max(gs2)}（最大出现在 {frames[gmax_i][0]:.2f}s）")
        print(f"[play] {t_close:.2f}s 开始闭合；之前一律开到 {a.open_full}（全开）")
        prev = None
        for f in frames[gmax_i:]:
            g = int(f[7])
            if prev is None or abs(g - prev) > 4000:
                print(f"[play]   gripper {g}  @ {f[0]:.2f}s")
                prev = g

    if a.dry:
        print("[play] --dry：不动机电")
        return 0

    p = C_PiperInterface_V2.get_instance(can_name="can1", judge_flag=False)
    p.ConnectPort()
    time.sleep(1.0)
    # 退出示教模式，进 CAN 关节控制（否则 JointCtrl 被忽略）
    for _ in range(2):
        try:
            p.MotionCtrl_2(ctrl_mode=0x01, move_mode=0x01, move_spd_rate_ctrl=30,
                           is_mit_mode=0x00, residence_time=0, installation_pos=0x01)
        except Exception as e:
            print(f"[play] MotionCtrl_2 失败: {e}")
        time.sleep(0.3)
    st = p.GetArmStatus().arm_status
    print(f"[play] ctrl_mode={st.ctrl_mode}（应为 1=CAN_CTRL）", flush=True)
    if st.ctrl_mode != 1:
        print("[play] ⚠️ 没进 CAN 控制模式，可能是固件在示教模式；先继续试着下发")
    if not all(p.GetArmEnableStatus()):
        print("⛔ 未使能，退出")
        return 3

    # 1) 先把臂移到该段起点（限速 15°/s，余弦 S 曲线缓启缓停）
    cur = joints(p)
    dmax = max(abs(x - y) for x, y in zip(cur, j_start))
    print(f"[play] 当前 {[round(v,1) for v in cur]}  离起点 {dmax:.1f}°", flush=True)
    if dmax > 1.0:
        n = max(40, int(dmax / 15.0 * 50))
        print(f"[play] 先归位到起点：{dmax/15.0:.1f}s（15°/s S曲线）", flush=True)
        t_tick = time.monotonic()
        for i in range(n):
            k_lin = (i + 1) / n
            k = 0.5 - 0.5 * math.cos(math.pi * k_lin)
            step = clamp([c + (t - c) * k for c, t in zip(cur, j_start)])
            p.JointCtrl(*[int(round(v * 1000)) for v in step])
            t_tick += 0.02
            slp = t_tick - time.monotonic()
            if slp > 0:
                time.sleep(slp)
        time.sleep(0.4)
        print(f"[play] 起点就位 {[round(v,1) for v in joints(p)]}", flush=True)

    # 2) 按 50 Hz 精准节拍回放
    print("[play] 开始回放", flush=True)
    t_start = time.monotonic()
    t_tick = t_start
    last_g = None
    last_print = 0.0
    while True:
        el = (time.monotonic() - t_start) * a.speed
        t = frames[0][0] + el
        if t > frames[-1][0]:
            break
        j, g = lerp_frames(frames, t)
        j = clamp(j)
        p.JointCtrl(*[int(round(v * 1000)) for v in j])
        if a.gripper:
            # 开始闭合之前，一律全开；之后按录制的闭合曲线走
            gv = a.open_full if t <= t_close else int(g)
            gv = max(0, min(100000, gv))
            p.GripperCtrl(gv, 1200, 0x01, 0x00)
        now = time.monotonic()
        if now - last_print > 1.0:
            last_print = now
            print(f"[play]  {el:5.1f}/{frames[-1][0]-frames[0][0]:5.1f}s  "
                  f"J={[round(v,1) for v in j]}", flush=True)
        t_tick += 0.02
        slp = t_tick - time.monotonic()
        if slp > 0:
            time.sleep(slp)

    time.sleep(0.5)
    jj = joints(p)
    print(f"[play] 结束 {[round(v,1) for v in jj]}")
    e = p.GetArmEndPoseMsgs().end_pose
    print(f"[play] 末端 X={e.X_axis/1000:.1f} Y={e.Y_axis/1000:.1f} Z={e.Z_axis/1000:.1f} mm "
          f"err={p.GetArmStatus().arm_status.err_code}")
    p.DisconnectPort()
    return 0


if __name__ == "__main__":
    sys.exit(main())
