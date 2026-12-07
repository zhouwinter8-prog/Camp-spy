#!/usr/bin/env python3
"""关节模式跟随（J4 固定）：J1 左右、J3 上下，其余锁死。"""
import argparse
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from camera import Camera, list_video_nodes
from pose_pool import PosePool
from retarget import Retargeter, draw_overlay
from joint_follow import JointFollow


class Capture:
    """简单采集线程。"""


def _capture(pool, source, width, height, stop_evt, state):
    try:
        cam = Camera(source, width=width, height=height)
    except Exception as e:
        state["err"] = str(e)
        return
    t_last = time.time()
    while not stop_evt.is_set():
        f = cam.read()
        if f is None:
            if time.time() - t_last > 3:
                state["err"] = "读不到画面"
                return
            time.sleep(0.02)
            continue
        t_last = time.time()
        pool.submit(f)
    cam.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="auto")
    ap.add_argument("--can", default="can1")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--speed", type=int, default=60)
    ap.add_argument("--j1-scale", type=float, default=60.0, help="手左右 1 单位 -> J1 多少度")
    ap.add_argument("--j3-scale", type=float, default=80.0, help="手抬高 1 单位 -> J3 多少度")
    ap.add_argument("--j2-scale", type=float, default=35.0, help="手抬高 1 单位 -> J2 多少度（抬大臂）")
    ap.add_argument("--max-deg-tick", type=float, default=3.0)
    # 固定关节值：优先从 pinned_pose.json 读（用户摆好的姿势，永久生效）
    import json
    pin_path = os.path.expanduser("~/piperx/follow/pinned_pose.json")
    pin = {"j2": 54.0, "j4": -42.8, "j5": -50.2, "j6": 5.8}
    if os.path.exists(pin_path):
        try:
            pin.update(json.load(open(pin_path)))
            print(f"[pin] 已加载固定姿态 {pin}")
        except Exception as e:
            print("[pin] 读取失败", e)
    ap.add_argument("--fix-j2", type=float, default=pin["j2"])
    ap.add_argument("--fix-j4", type=float, default=pin["j4"])
    ap.add_argument("--fix-j5", type=float, default=pin["j5"])
    ap.add_argument("--fix-j6", type=float, default=pin["j6"])
    ap.add_argument("--min-vis", type=float, default=0.25)
    ap.add_argument("--start-j1", type=float, default=0.0, help="起始/中位 J1（正前方=0）")
    ap.add_argument("--start-j2", type=float, default=40.0, help="起始 J2（抬大臂）")
    ap.add_argument("--start-j3", type=float, default=-30.0, help="起始 J3（肘）")
    ap.add_argument("--calibrate", type=float, default=60.0)
    ap.add_argument("--duration", type=float, default=120.0)
    ap.add_argument("--stream-port", type=int, default=8080)
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()

    pool = PosePool(n_workers=args.workers)
    stop_evt = __import__("threading").Event()
    state = {}
    import threading
    th = threading.Thread(target=_capture,
                          args=(pool, args.source, 640, 480, stop_evt, state),
                          daemon=True)
    th.start()
    time.sleep(2.0)
    if state.get("err"):
        print("[cam] 打开失败:", state["err"])
        return 2
    print("[cam] 采集中")

    rt = Retargeter(side="right", mirror=False, vector="offset", min_vis=args.min_vis)

    from stream import MJPEGServer
    streamer = MJPEGServer(port=args.stream_port).start()

    from arm import PiperArm
    arm = PiperArm(can=args.can, speed_rate=args.speed)
    arm.connect()
    print("[arm] 固件", arm.firmware())
    if not arm.enter_can_control():
        print("[arm] 切 CAN 失败"); return 3
    if not arm.enable():
        print("[arm] 使能失败"); return 3
    arm.move_mode = 0x01
    arm.resend_mode()
    cur_j = arm.read_joints()
    # 中位：J1 固定在正前方，J2/J3 用指定起始角，J4/J5/J6 锁死
    home_j = [args.start_j1, args.start_j2, args.start_j3,
              args.fix_j4, args.fix_j5, args.fix_j6]
    print(f"[arm] 当前 {[round(v,1) for v in cur_j]}")
    print(f"[arm] 中位 J1={args.start_j1} J2={args.start_j2} J3={args.start_j3} | "
          f"锁定 J4={args.fix_j4} J5={args.fix_j5} J6={args.fix_j6}")
    # 缓慢摆到中位
    for i in range(60):
        t = (i + 1) / 60
        step = [cur_j[k] + (home_j[k] - cur_j[k]) * t for k in range(6)]
        arm.send_joints(step)
        time.sleep(0.03)
    time.sleep(0.8)
    real = arm.read_joints()
    print(f"[arm] 就位 {[round(v,1) for v in real]}（J1 应≈{args.start_j1}）")

    # 标定
    print("[cal] 站好、手臂自然下垂，采集中……", flush=True)
    t0 = time.time()
    n = 0
    last_push = 0.0
    while time.time() - t0 < args.calibrate and n < 20:
        item = pool.latest()
        if item:
            seq, bgr, pose, _ = item
            m = rt.measure(pose) if pose else None
            if rt.calibrate_add(m):
                n += 1
            # 标定期间也要推流，否则网页一片空白（用户会以为相机打不开）
            if time.time() - last_push > 0.1:
                last_push = time.time()
                vis = draw_overlay(bgr.copy(), pose, None,
                                   [f"CALIBRATING {n}/20 - stand in frame",
                                    f"{args.calibrate - (time.time()-t0):.0f}s left"])
                o, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 60])
                if o:
                    streamer.push(buf.tobytes(), "calibrating")
        time.sleep(0.05)
    neutral = rt.calibrate_finish()
    print(f"[cal] 采样 {n} 次，中立位={neutral}")
    if n < 5:
        print("[cal] ❌ 人不在画面，退出")
        streamer.stop(); stop_evt.set(); pool.close(); arm.close()
        return 4
    n_lift = neutral["elev"] / 60.0
    n_side = neutral["az"] / 60.0

    ctrl = JointFollow(arm, home_j, max_deg_tick=args.max_deg_tick)
    ctrl.start()

    t_start = time.time()
    last_seq = -1
    last_draw = 0.0
    last_log = 0.0
    n_ok = n_tot = 0
    sm_lift = sm_side = 0.0
    sm_init = False
    ALPHA = 0.45          # 输入低通，压掉视觉抖动
    DEAD = 0.012          # 死区，手不动时不抖
    try:
        while True:
            item = pool.latest()
            if item is None:
                time.sleep(0.01); continue
            seq, bgr, pose, _ = item
            if seq != last_seq:
                last_seq = seq
                m = rt.measure(pose) if pose else None
                ok = bool(m and m.get("ok"))
                n_tot += 1
                if ok:
                    n_ok += 1
                    lift = m["lift"] - n_lift
                    side = m["side"] - n_side
                    if not sm_init:
                        sm_lift, sm_side, sm_init = lift, side, True
                    else:
                        sm_lift += (lift - sm_lift) * ALPHA
                        sm_side += (side - sm_side) * ALPHA
                    lf = 0.0 if abs(sm_lift) < DEAD else sm_lift
                    sd = 0.0 if abs(sm_side) < DEAD else sm_side
                    j1 = home_j[0] + args.j1_scale * sd
                    j2 = home_j[1] + args.j2_scale * lf
                    j3 = home_j[2] - args.j3_scale * lf
                    ctrl.submit(j1, j2, j3)

                if time.time() - last_log > 1.0:
                    last_log = time.time()
                    el = time.time() - t_start
                    cur = ctrl.cur
                    print(f"[{el:5.1f}s] det {100*n_ok/max(n_tot,1):3.0f}% "
                          f"{'OK' if ok else 'BLOCK'}  J1={cur[0]:6.1f} J2={cur[1]:6.1f} J3={cur[2]:6.1f} "
                          f"(J4={home_j[3]:.1f} 固定)", flush=True)

                if time.time() - last_draw > 0.06:
                    last_draw = time.time()
                    lines = [f"{'OK' if ok else 'BLOCK'} | det {100*n_ok/max(n_tot,1):3.0f}% | JOINT",
                             f"J1 {ctrl.cur[0]:6.1f}  J2 {ctrl.cur[1]:6.1f}  J3 {ctrl.cur[2]:6.1f}  | J4/J5/J6 fixed"]
                    vis = draw_overlay(bgr.copy(), pose, None, lines)
                    o, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 60])
                    if o:
                        streamer.push(buf.tobytes(), " | ".join(lines))

            if args.duration and time.time() - t_start > args.duration:
                break
    except KeyboardInterrupt:
        pass
    finally:
        ctrl.stop(); time.sleep(0.2)
        try:
            cur = arm.read_joints()
            for i in range(50):
                a = [c + (h - c) * (i + 1) / 50 for c, h in zip(cur, home_j)]
                arm.send_joints(a); time.sleep(0.03)
            print(f"[arm] 回初始关节 {[round(v,1) for v in arm.read_joints()]}，保持使能")
        except Exception as e:
            print("[arm] 回位失败", e)
        streamer.stop(); stop_evt.set(); pool.close(); arm.close()
        print("[main] 结束")
    return 0


if __name__ == "__main__":
    sys.exit(main())
