#!/usr/bin/env python3
"""机器狗/桌面统一程序（双相机版）

  335 (头部)      -> Pose  -> 机械臂跟随（J1/J2/J3 动，J4/J5/J6 锁死）
  腕部相机(12)    -> Hands -> 握拳夹紧 / 张手松开（深度 120-800mm 门控）
  腕部深度(6)     -> 只用来给手势做距离门控

一个进程控制一条 CAN，避免两个进程互抢。
预览：http://<板卡>:8080/  （335 跟随画面）
      http://<板卡>:8081/  （腕部手势画面）
"""
import argparse
import json
import os
import sys
import threading
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from camera import Camera
from pose_pool import PosePool
from hands_pool import HandsPool
from retarget import Retargeter
from joint_follow import JointFollow
from stream import MJPEGServer

ap = argparse.ArgumentParser()
ap.add_argument("--pose-source", default="auto", help="335 彩色节点")
ap.add_argument("--pose-name", default="335", help="按设备名找 335 彩色节点")
ap.add_argument("--wrist-name", default="Gemini(TM)", help="按设备名找腕部彩色节点")
ap.add_argument("--wrist-depth-fmt", default="Y16", help="腕部深度格式（Y16/Z16）")
ap.add_argument("--wrist-video", type=int, default=12)
ap.add_argument("--wrist-depth", type=int, default=6)
ap.add_argument("--can", default="can1")
ap.add_argument("--pose-fps", type=int, default=20)
ap.add_argument("--wrist-w", type=int, default=424)
ap.add_argument("--wrist-h", type=int, default=240)
ap.add_argument("--wrist-fps", type=int, default=15)
ap.add_argument("--workers-pose", type=int, default=3)
ap.add_argument("--workers-hands", type=int, default=2)
ap.add_argument("--pose-backend", choices=["bpu", "mediapipe"], default="bpu",
                help="人体姿态后端：bpu=RDK X5 硬件 YOLO11n-Pose(22ms)，mediapipe=旧版 CPU")
ap.add_argument("--tau", type=float, default=0.035,
                help="关节一阶低通时间常数（越小越跟手，旧版 0.07）")
ap.add_argument("--lift-bias", type=float, default=0.0,
                help="人体自然持剑高度偏置（例如 -0.30 把胸前持剑对齐到 J3=-70 中位，离 -40 狗头下限更远）")
ap.add_argument("--lead-sec", type=float, default=0.0,
                help="对打速度前馈预判秒数（例如 0.09s 提前迎剑，最终仍受原死限位硬钳位）")
ap.add_argument("--speed", type=int, default=50,
                help="控制器速度百分比；装到机器狗上后降到 50")
ap.add_argument("--j1-scale", type=float, default=60.0)
ap.add_argument("--j2-scale", type=float, default=7.5,
                help="J2 只做'保持前后距离'的补偿；实测 dX/dJ2=3.16mm/deg，dX/dJ3=-0.3mm/deg")
ap.add_argument("--j3-scale", type=float, default=80.0)
ap.add_argument("--max-deg-tick", type=float, default=3.0)
ap.add_argument("--input-rate", type=float, default=999.0,
                help="跟随输入每秒最大变化量（单位/秒），防止坏帧把臂甩出去")
# 初始姿态：示教模式下手摆的位置（2026-12-07 00:40 读取，回放后重新确认）
ap.add_argument("--start-j1", type=float, default=1.4)
ap.add_argument("--start-j2", type=float, default=60.1)
ap.add_argument("--start-j3", type=float, default=-28.3)
ap.add_argument("--j2-min", type=float, default=48.1,
                help="J2 后侧极限（示教实测 48.1°）：只能往前（增大），低于此值一律夹住")
ap.add_argument("--j1-span", type=float, default=90.0,
                help="J1 以初始位为中心的左右活动半角（度）；90 = 只在 180° 平面内动")
ap.add_argument("--j3-lo", type=float, default=-150.0,
                help="J3 数值下限（更负=更高）。默认 -150")
ap.add_argument("--j3-hi", type=float, default=0.0,
                help="J3 数值上限（更接近 0=更低）。默认 0；想限制下降就设成比如 -100")
ap.add_argument("--diag", action="store_true",
                help="把每帧 lift/side/目标角写进 /tmp/follow_diag.csv，用于分析 J1 偏置")
ap.add_argument("--reuse-neutral", action="store_true",
                help="复用上次存档的中立位（跳过 20 帧标定）；换站位/换相机角度必须重标")
ap.add_argument("--median-window", type=int, default=9,
                help="输入中值滤波窗口（帧）")
ap.add_argument("--ema", type=float, default=0.4,
                help="中值之后的指数平滑系数；越小越平滑但越滞后")
ap.add_argument("--no-cal", action="store_true",
                help="完全不标定：中立位按 0 处理，直接进 wait_grab")
ap.add_argument("--keep-wrist", action="store_true",
                help="进入跟随模式后仍保留腕部相机/手势（默认是关掉，把 CPU 让给跟随）")
ap.add_argument("--min-vis", type=float, default=0.25)
ap.add_argument("--open-angle", type=int, default=70000)
ap.add_argument("--close-angle", type=int, default=0)
ap.add_argument("--effort", type=int, default=1200)
ap.add_argument("--gesture-stability", type=int, default=4)
ap.add_argument("--hand-min-area", type=float, default=0.004)
ap.add_argument("--min-depth", type=float, default=120.0)
ap.add_argument("--max-depth", type=float, default=900.0)
ap.add_argument("--no-follow", action="store_true")
ap.add_argument("--auto-seq", dest="auto_seq", action="store_true", default=True,
                help="流程：先握拳夹住，再自动进入跟随")
ap.add_argument("--no-auto-seq", dest="auto_seq", action="store_false")
ap.add_argument("--no-grip", action="store_true")
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--port-pose", type=int, default=8080)
ap.add_argument("--port-wrist", type=int, default=8081)
ap.add_argument("--duration", type=float, default=0)
args = ap.parse_args()
print(f"[cfg] speed={args.speed} max_tick={args.max_deg_tick} "
      f"hand_min_area={args.hand_min_area} gate={args.min_depth}-{args.max_depth}mm "
      f"j1_span={args.j1_span} j2_min={args.j2_min} keep_wrist={args.keep_wrist}", flush=True)

pin = {"j4": 2.85, "j5": 0.0, "j6": 2.6}
p = os.path.expanduser("~/piperx/follow/pinned_pose.json")
if os.path.exists(p):
    try:
        d = json.load(open(p))
        for k in ("j4", "j5", "j6"):
            if k in d:
                pin[k] = d[k]
    except Exception:
        pass

# 跟随模式的初始位单独存档（和抓取回放的初始位分开），有就用它覆盖命令行默认值
p = os.path.expanduser("~/piperx/follow/follow_home.json")
if os.path.exists(p):
    try:
        h = json.load(open(p))["j"]
        args.start_j1, args.start_j2, args.start_j3 = h[0], h[1], h[2]
        pin["j4"], pin["j5"], pin["j6"] = h[3], h[4], h[5]
        print(f"[home] 跟随初始位取自 follow_home.json: "
              f"{[round(v,1) for v in h]}", flush=True)
    except Exception as e:
        print(f"[home] follow_home.json 读取失败（{e}），用命令行默认值", flush=True)
print(f"[pin] J4={pin['j4']} J5={pin['j5']} J6={pin['j6']}", flush=True)

# ---------------- 相机 ----------------
from camera import find_node_by_name
_ps = find_node_by_name(args.pose_name) or args.pose_source
_wv = find_node_by_name(args.wrist_name)
if _wv:
    args.wrist_video = int(str(_wv).replace("/dev/video", ""))
_wd = find_node_by_name(args.wrist_name, prefer=args.wrist_depth_fmt)
if _wd:
    args.wrist_depth = int(str(_wd).replace("/dev/video", ""))
print(f"[node] 335={_ps}  wrist_rgb={_wv or args.wrist_video}  "
      f"wrist_depth={_wd or ('video' + str(args.wrist_depth))}", flush=True)
cam335 = Camera(_ps, width=640, height=480, fps=args.pose_fps)
print(f"[cam] 335 -> {cam335.source}", flush=True)
if args.pose_backend == "bpu":
    try:
        from bpu_pose_pool import BpuPosePool
        pose_pool = BpuPosePool()
    except Exception as e:
        print(f"[pose] BPU 启动失败({e})，自动回退 MediaPipe", flush=True)
        pose_pool = PosePool(n_workers=args.workers_pose)
else:
    pose_pool = PosePool(n_workers=args.workers_pose)
hands_pool = HandsPool(n_workers=args.workers_hands)

stop_evt = threading.Event()
wrist_stop = threading.Event()          # 只停腕部那一路（进跟随模式时用）
wrist = {"off": False}
state = {"wrist_fps": 0.0, "pose_fps": 0.0, "wrist_frame": None}


def pose_capture():
    n, t = 0, time.time()
    while not stop_evt.is_set():
        f = cam335.read()
        if f is None:
            time.sleep(0.01); continue
        pose_pool.submit(f)
        n += 1
        if time.time() - t >= 2.0:
            state["pose_fps"] = n / (time.time() - t); n, t = 0, time.time()


def wrist_capture():
    cap = cv2.VideoCapture(args.wrist_video, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.wrist_w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.wrist_h)
    cap.set(cv2.CAP_PROP_FPS, args.wrist_fps)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    print(f"[cam] 腕部 {args.wrist_video} opened={cap.isOpened()}", flush=True)
    n, t = 0, time.time()
    while not stop_evt.is_set() and not wrist_stop.is_set():
        ok, f = cap.read()
        if not ok:
            time.sleep(0.01); continue
        hands_pool.submit(f)
        state["wrist_frame"] = f
        n += 1
        if time.time() - t >= 2.0:
            state["wrist_fps"] = n / (time.time() - t); n, t = 0, time.time()
    cap.release()
    state["wrist_fps"] = 0.0


def shutdown_wrist(why="进入跟随"):
    """关掉腕部相机 + 手势识别 + 深度，把 CPU 和 USB 带宽全让给跟随。"""
    if wrist["off"]:
        return
    wrist["off"] = True
    print(f"[wrist] {why}：关闭腕部相机/手势/深度，CPU 让给跟随", flush=True)
    wrist_stop.set()
    time.sleep(0.05)
    # 停深度
    try:
        depth.stop_evt.set()
    except Exception:
        pass
    # 停手势池
    try:
        hands_pool.close()
    except Exception:
        pass
    # 腕部预览给一帧提示，之后不再更新
    wf = state.get("wrist_frame")
    if wf is not None:
        try:
            wv = wf.copy()
            cv2.putText(wv, f"WRIST OFF ({why})", (8, 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2, cv2.LINE_AA)
            cv2.putText(wv, "CPU freed for follow", (8, 46),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 1, cv2.LINE_AA)
            o, b = cv2.imencode(".jpg", wv, [cv2.IMWRITE_JPEG_QUALITY, 70])
            if o:
                stream_wrist.push(b.tobytes(), "wrist off")
        except Exception:
            pass


class DepthThread(threading.Thread):
    def __init__(self, node):
        super().__init__(daemon=True)
        self.node = node
        self.stop_evt = threading.Event()
        self.lock = threading.Lock()
        self.last = None

    def run(self):
        cap = cv2.VideoCapture(self.node, cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"Y16 "))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 424)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 266)
        cap.set(cv2.CAP_PROP_FPS, 6)
        cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # 以驱动实际协商的分辨率为准（这块腕部相机给的是 320x200）
        W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.shape = (H, W)
        print(f"[depth] {self.node} opened={cap.isOpened()} {W}x{H}", flush=True)
        while not self.stop_evt.is_set():
            ok, f = cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            flat = f.reshape(-1)
            if flat.size % 2:
                continue
            arr = flat.view(np.uint16)
            img = None
            if arr.size == H * W:
                img = arr.reshape(H, W).astype(np.int32)
            else:
                for (hh, ww) in ((H, W), (200, 320), (266, 424), (400, 640), (270, 480), (240, 424)):
                    if arr.size == hh * ww:
                        img = arr.reshape(hh, ww).astype(np.int32)
                        self.shape = (hh, ww)
                        break
            if img is not None:
                with self.lock:
                    self.last = img

    def median_in(self, x0, y0, x1, y1):
        with self.lock:
            d = self.last
        if d is None:
            return None
        H, W = d.shape
        a, b = max(0, int(x0 * W)), min(W, int(x1 * W))
        c, e = max(0, int(y0 * H)), min(H, int(y1 * H))
        if b <= a or e <= c:
            return None
        roi = d[c:e, a:b]
        v = roi[(roi > 50) & (roi < 6000)]
        return float(np.median(v)) if v.size >= 20 else None

    def valid_ratio_in(self, x0=0.32, y0=0.28, x1=0.68, y1=0.72):
        with self.lock:
            d = self.last
        if d is None:
            return None
        H, W = d.shape
        roi = d[max(0, int(y0 * H)):min(H, int(y1 * H)), max(0, int(x0 * W)):min(W, int(x1 * W))]
        if roi.size == 0:
            return None
        return float(np.count_nonzero((roi > 50) & (roi < 3500))) / float(roi.size)


depth = DepthThread(args.wrist_depth)
depth.start()
threading.Thread(target=pose_capture, daemon=True).start()
time.sleep(1.0)
wrist_thread = threading.Thread(target=wrist_capture, daemon=True)
wrist_thread.start()

stream_pose = MJPEGServer(port=args.port_pose).start()
stream_wrist = MJPEGServer(port=args.port_wrist).start()

# ---------------- 机械臂 ----------------
arm = None
ctrl = None
home_j = None
grip_state = {"open": True}


def set_gripper(open_it):
    if arm is None:
        print(f"[grip] (dry) {'打开' if open_it else '夹紧'}", flush=True)
        return
    ang = args.open_angle if open_it else args.close_angle
    hold_sec = 0.45 if open_it else 0.35
    t0 = time.time()
    while time.time() - t0 < hold_sec:
        arm.p.GripperCtrl(ang, args.effort, 0x01, 0x00)
        time.sleep(0.04)
    print(f"[grip] {'打开' if open_it else '夹紧'} (effort={args.effort})", flush=True)


if not args.dry_run:
    from arm import PiperArm
    arm = PiperArm(can=args.can, speed_rate=args.speed)
    arm.max_step = args.max_deg_tick     # 解除 arm.py 默认 3.0°/拍 的隐藏限速锁！
    arm.connect()
    print("[arm] 固件", arm.firmware(), flush=True)
    if not arm.enter_can_control() or not arm.enable():
        print("[arm] 初始化失败"); sys.exit(3)
    arm.move_mode = 0x01
    arm.resend_mode()
    cur = arm.read_joints()
    home_j = [args.start_j1, args.start_j2, args.start_j3, pin["j4"], pin["j5"], pin["j6"]]
    # J2 只能在 [j2_min, 170] 内活动；j2_min 是示教出来的后侧硬极限（48.1°）
    j2_floor = args.j2_min
    home_j[1] = max(home_j[1], j2_floor)
    # J1 以中位为中心 ±span（默认 ±90 = 180° 平面），同时不超出硬件软限位 ±150
    j1_lim = (max(-150.0, home_j[0] - args.j1_span),
              min(150.0, home_j[0] + args.j1_span))
    j3_lim = (float(args.j3_lo), float(args.j3_hi))
    print(f"[arm] {[round(v,1) for v in cur]} -> 中位 {[round(v,1) for v in home_j]}"
          f"（J2 限位 [{j2_floor:.1f}, 170.0]，"
          f"J1 限位 [{j1_lim[0]:.1f}, {j1_lim[1]:.1f}]，J3 上限 {j3_lim[0]:.1f}°）", flush=True)
    for i in range(60):
        t = (i + 1) / 60
        step = [cur[k] + (home_j[k] - cur[k]) * t for k in range(6)]
        step[1] = max(step[1], j2_floor)     # 任何时候都不许低于后侧极限
        arm.send_joints(step)
        time.sleep(0.03)
    time.sleep(0.6)
    print(f"[arm] 就位 {[round(v,1) for v in arm.read_joints()]}", flush=True)
    ctrl = JointFollow(arm, home_j, max_deg_tick=args.max_deg_tick,
                       tau=args.tau,
                       j2_min=j2_floor, j1_lim=j1_lim, j3_lim=j3_lim)
    ctrl.start()
else:
    home_j = [args.start_j1, args.start_j2, args.start_j3, pin["j4"], pin["j5"], pin["j6"]]

_init_open = not (not args.auto_seq and not args.no_follow and not args.no_grip)
grip_state["open"] = _init_open
set_gripper(_init_open)

# ---------------- 标定 ----------------
rt = Retargeter(side="right", mirror=False, vector="offset", min_vis=args.min_vis)
NEUTRAL_FILE = os.path.expanduser("~/piperx/follow/neutral.json")
neutral = None
n_cal = 0
if args.no_cal:
    print("[cal] 跳过标定（--no-cal：中立位按 0 处理）", flush=True)
elif args.no_follow:
    print("[cal] 跳过标定（--no-follow：只测手势/夹爪）", flush=True)
elif args.reuse_neutral and os.path.exists(NEUTRAL_FILE):
    try:
        neutral = json.load(open(NEUTRAL_FILE))
        print(f"[cal] 复用上次中立位 {neutral}（--reuse-neutral）", flush=True)
        print("[cal] 换了站位/相机角度就必须重新标定，别复用", flush=True)
    except Exception as e:
        print(f"[cal] 读取中立位失败（{e}），转为正常标定", flush=True)
        neutral = None

if not args.no_follow and not args.no_cal and neutral is None:
    print("[cal] 把手臂平举到你挥动范围的中间位置（不是下垂），别动，采集中……", flush=True)
    t0 = time.time()
    last_push = 0.0
    last_hint = 0.0
    # 采不到人就不往下走：最多等 120 秒；采到 8 帧后 20 秒内收工
    while n_cal < 20:
        elapsed = time.time() - t0
        if elapsed > 120:
            print(f"[cal] ⚠️ 等了 120 秒只采到 {n_cal} 帧，放弃标定", flush=True)
            break
        if n_cal >= 8 and elapsed > 20:
            break
        if n_cal == 0 and time.time() - last_hint > 5:
            last_hint = time.time()
            print(f"[cal] 还没在 335 画面里看到你（已等 {elapsed:.0f}s），"
                  f"请站到相机前把手臂平举", flush=True)
        it = pose_pool.latest()
        if it:
            m = rt.measure(it[2])
            if rt.calibrate_add(m):
                n_cal += 1
            if time.time() - last_push > 0.12:
                last_push = time.time()
                _, fr, ps, _ = it
                vis = fr.copy()
                cv2.putText(vis, f"CALIBRATING {n_cal}/20  RAISE ARM TO MIDDLE", (12, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 255), 2, cv2.LINE_AA)
                o, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 60])
                if o:
                    stream_pose.push(buf.tobytes(), "cal")
                # 腕部预览在标定阶段也要出画面，否则用户以为相机坏了
                wf = state.get("wrist_frame")
                if wf is not None:
                    wv = wf.copy()
                    cv2.putText(wv, "WAITING CALIB (335 view)", (8, 18),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1, cv2.LINE_AA)
                    o2, b2 = cv2.imencode(".jpg", wv, [cv2.IMWRITE_JPEG_QUALITY, 55])
                    if o2:
                        stream_wrist.push(b2.tobytes(), "cal")
        time.sleep(0.03)
    neutral = rt.calibrate_finish()
    if neutral and n_cal >= 8:
        try:
            json.dump(neutral, open(NEUTRAL_FILE, "w"))
            print(f"[cal] 已存中立位 -> {NEUTRAL_FILE}", flush=True)
        except Exception:
            pass
print(f"[cal] {n_cal} 次 中立位={neutral}", flush=True)
n_lift = neutral["elev"] / 60.0 if neutral else 0.0
n_side = neutral["az"] / 60.0 if neutral else 0.0

TIPS, PIPS = [8, 12, 16, 20], [6, 10, 14, 18]


def classify(lm):
    def d(a, b):
        return float(np.hypot(lm[a][0] - lm[b][0], lm[a][1] - lm[b][1]))
    ext = sum(1 for t, q in zip(TIPS, PIPS) if d(t, 0) > d(q, 0) * 1.15)
    # 握拳放宽到 ≤2：实际握拳时中/无名指常被判成"微伸"，原来 ≤1 太严
    if ext <= 2:
        return "fist", ext
    if ext >= 4:
        return "open", ext
    return "other", ext


hist = []
last_pose_seq = last_hands_seq = -1
g_state, g_why = "none", ""
last_push_pose = last_push_wrist = 0.0
t_start = time.time()
n_ok = n_tot = 0
# 跟随输入的安全滤波状态
from collections import deque
buf_lift, buf_side = deque(), deque()
ema_state = {"lift": 0.0, "side": 0.0}
last_fo_t = 0.0
last_lift = last_side = 0.0
# 流程状态机：wait_grab(等握拳夹住) -> arming(夹住后 1.2s 缓冲) -> follow(跟随)
phase = "wait_grab" if (not args.no_follow and args.auto_seq) else \
        ("follow" if not args.no_follow else "idle")
phase_t = 0.0
import signal
def _on_sigterm(signum, frame):
    # 不屏蔽后续信号：重复停止指令仍然有效（之前的 SIG_IGN 会让第二次停止失效）
    raise KeyboardInterrupt()
signal.signal(signal.SIGTERM, _on_sigterm)
diag_fp = None
if args.diag:
    try:
        diag_fp = open("/tmp/follow_diag.csv", "a", buffering=1)
    except Exception:
        diag_fp = None
print(f"[seq] 初始阶段 = {phase}（握拳夹住后自动进入跟随）", flush=True)
if phase == "follow" and not args.keep_wrist:
    shutdown_wrist("直接以跟随启动")
try:
    while True:
        # 每 2 秒打一行统计，方便定位是哪一路卡住
        if time.time() - t_start > 0 and int(time.time() - t_start) % 2 == 0 and \
                time.time() - state.get("last_stat", 0) > 1.5:
            state["last_stat"] = time.time()
            print(f"[stat] pose_fps={state['pose_fps']:.1f} wrist_fps={state['wrist_fps']:.1f} "
                  f"pose_done={pose_pool.frames_done} hands_done={hands_pool.done} "
                  f"phase={phase} grip={'OPEN' if grip_state['open'] else 'CLOSED'} "
                  f"hands={g_state} why={g_why}", flush=True)

        # 状态机：夹住后 0.65s 快速缓冲进入跟随
        if phase == "arming" and time.time() - phase_t > 0.65:
            phase = "follow"
            print("[seq] 进入跟随模式", flush=True)
            if not args.keep_wrist:
                shutdown_wrist("进入跟随")

        # ---- 跟随 ----
        pitem = pose_pool.latest()
        if pitem and pitem[0] != last_pose_seq:
            last_pose_seq = pitem[0]
            _, frame, pose, _ = pitem
            if not args.no_follow and phase == "follow":
                m = rt.measure(pose) if pose else None
                ok = bool(m and m.get("ok"))
                n_tot += 1
                if ok:
                    n_ok += 1
                    raw_lift, raw_side = m["lift"], m["side"]
                    if ctrl:
                        lift = (m["lift"] - n_lift) - args.lift_bias
                        side = m["side"] - n_side
                        # ① 中值滤波：最近 N 帧取中值，压掉单帧跳变
                        buf_lift.append(lift)
                        buf_side.append(side)
                        while len(buf_lift) > args.median_window:
                            buf_lift.popleft(); buf_side.popleft()
                        lift = float(np.median(buf_lift))
                        side = float(np.median(buf_side))
                        # ② EMA：中值之后再平滑一层，压住连续坏帧造成的台阶
                        ema_lift = args.ema * lift + (1 - args.ema) * ema_state["lift"]
                        ema_side = args.ema * side + (1 - args.ema) * ema_state["side"]
                        ema_state["lift"], ema_state["side"] = ema_lift, ema_side
                        lift, side = ema_lift, ema_side
                        # ② 输入限速 + 单帧最大跳变硬护栏（防止丢帧恢复时猛甩）
                        now = time.time()
                        v_lift = v_side = 0.0
                        if last_fo_t > 0:
                            dt = min(now - last_fo_t, 0.5)
                            lim = min(args.input_rate * dt, 0.32)
                            if lift > last_lift + lim: lift = last_lift + lim
                            if lift < last_lift - lim: lift = last_lift - lim
                            if side > last_side + lim: side = last_side + lim
                            if side < last_side - lim: side = last_side - lim
                            if now - last_fo_t < 0.25:
                                v_lift = (lift - last_lift) / max(now - last_fo_t, 0.02)
                                v_side = (side - last_side) / max(now - last_fo_t, 0.02)
                        last_fo_t, last_lift, last_side = now, lift, side
                        # 对打速度预判提前量（不越过任何关节死限位）
                        lead_lift = lift + max(-0.22, min(0.22, v_lift * args.lead_sec))
                        lead_side = side + max(-0.22, min(0.22, v_side * args.lead_sec))
                        if diag_fp is not None:
                            try:
                                diag_fp.write(
                                    f"{now:.3f},{raw_lift:.4f},{raw_side:.4f},"
                                    f"{lead_lift:.4f},{lead_side:.4f},"
                                    f"{max(j1_lim[0], min(j1_lim[1], home_j[0] + args.j1_scale * lead_side)):.1f},"
                                    f"{max(j3_lim[0], min(j3_lim[1], home_j[2] - args.j3_scale * lead_lift)):.1f}\n")
                            except Exception:
                                pass
                        ctrl.submit(home_j[0] + args.j1_scale * lead_side,
                                    home_j[1] - args.j2_scale * lead_lift,
                                    home_j[2] - args.j3_scale * lead_lift)
            if time.time() - last_push_pose > 0.08:
                last_push_pose = time.time()
                vis = frame.copy()
                h, w = vis.shape[:2]
                if pose and pose.get("image"):
                    img = pose["image"]
                    for s_side in ("left", "right"):
                        pts = [img.get(f"{s_side}_{j}") for j in ("shoulder", "elbow", "wrist")]
                        for a, b in zip(pts, pts[1:]):
                            if a and b and a[3] > 0.3 and b[3] > 0.3:
                                cv2.line(vis, (int(a[0] * w), int(a[1] * h)),
                                         (int(b[0] * w), int(b[1] * h)), (30, 230, 40), 2)
                        for p in pts:
                            if p and p[3] > 0.3:
                                cv2.circle(vis, (int(p[0] * w), int(p[1] * h)), 4,
                                           (30, 230, 40), -1)
                js = ctrl.cur if ctrl else home_j
                lines = [f"FOLLOW det {100*n_ok/max(n_tot,1):3.0f}%  J1={js[0]:6.1f} J2={js[1]:6.1f} J3={js[2]:6.1f}",
                         f"{state['pose_fps']:4.1f} fps  {time.strftime('%H:%M:%S')}"]
                y = 24
                for s in lines:
                    cv2.putText(vis, s, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
                    cv2.putText(vis, s, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
                    y += 24
                o, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 65])
                if o:
                    stream_pose.push(buf.tobytes(), " | ".join(lines))

        # ---- 手势（腕部相机；进跟随模式后可选关掉）----
        hitem = None if wrist["off"] else hands_pool.get()
        if hitem and hitem[0] != last_hands_seq:
            last_hands_seq = hitem[0]
            _, hframe, lms, _ = hitem
            g, ext, why = "none", -1, "no_hand"
            if lms:
                for lm in lms:
                    xs = [p[0] for p in lm]
                    ys = [p[1] for p in lm]
                    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                    area = (x1 - x0) * (y1 - y0)
                    if area < args.hand_min_area:
                        why = f"small({area*100:.1f}%)"; continue
                    zd = depth.median_in(x0, y0, x1, y1)
                    if zd is not None and not (args.min_depth <= zd <= args.max_depth):
                        why = f"too_far({zd:.0f}mm)"; continue
                    g, ext = classify(lm)
                    why = f"ok d={zd:.0f}mm" if zd else "ok"
                    break
            # 双触发极速秒夹：① 手势握拳 OR ② 物体直接送到两指间近距（65~235mm 或贴近盲区）
            dc_now = depth.median_in(0.32, 0.28, 0.68, 0.72)
            vr_now = depth.valid_ratio_in(0.32, 0.28, 0.68, 0.72)
            if phase == "wait_grab" and grip_state["open"]:
                if state.get("base_vr") is None and vr_now is not None and vr_now > 0.35:
                    state["base_vr"] = vr_now
                near_hit = (dc_now is not None and 65 <= dc_now <= 235) or (
                    state.get("base_vr") and vr_now is not None and vr_now < state["base_vr"] * 0.52
                )
                state["near_cnt"] = state.get("near_cnt", 0) + 1 if near_hit else 0
            else:
                state["near_cnt"] = 0

            g_state, g_why = g, why
            hist.append(g)
            if len(hist) > args.gesture_stability:
                hist.pop(0)
            fist_trigger = (len(hist) == args.gesture_stability and len(set(hist)) == 1 and hist[0] == "fist")
            prox_trigger = (state.get("near_cnt", 0) >= 3)
            if not args.no_grip:
                want = None
                if (fist_trigger or prox_trigger) and grip_state["open"] and phase == "wait_grab":
                    want = False
                    if prox_trigger and not fist_trigger:
                        print(f"[seq] 近距物体到位 (d={dc_now}, vr={vr_now}) -> 极速秒夹", flush=True)
                elif len(hist) == args.gesture_stability and len(set(hist)) == 1 and hist[0] == "open" and not grip_state["open"] and phase not in ("arming", "follow"):
                    want = True
                if want is not None:
                    set_gripper(want)
                    grip_state["open"] = want
                    if not want and phase == "wait_grab":
                        phase = "arming"
                        phase_t = time.time()
                        print("[seq] 已夹住 -> 1.2 秒后开始跟随", flush=True)
                    elif want and phase in ("follow", "arming"):
                        phase = "wait_grab" if args.auto_seq else phase
                        print("[seq] 夹爪松开 -> 回到等待握拳", flush=True)

            if time.time() - last_push_wrist > 0.08:
                last_push_wrist = time.time()
                vis = hframe.copy()
                h, w = vis.shape[:2]
                cv2.rectangle(vis, (int(0.12 * w), int(0.12 * h)), (int(0.88 * w), int(0.88 * h)), (60, 60, 220), 2)
                if lms:
                    for lm in lms:
                        for i in TIPS + PIPS + [0]:
                            cv2.circle(vis, (int(lm[i][0] * w), int(lm[i][1] * h)), 4, (0, 255, 0), -1)
                lines = [f"HANDS={len(lms) if lms else 0}  gesture={g_state} fingers={ext}  {state['wrist_fps']:4.1f}fps",
                         f"{g_why}   gripper={'OPEN' if grip_state['open'] else 'CLOSED'}  gate {args.min_depth:.0f}-{args.max_depth:.0f}mm"]
                dc = depth.median_in(0.3, 0.3, 0.7, 0.7)
                lines.append(f"depth_center={('%.0fmm' % dc) if dc else 'n/a'}  phase={phase}")
                y = 24
                for s in lines:
                    cv2.putText(vis, s, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (255, 255, 255), 2, cv2.LINE_AA)
                    cv2.putText(vis, s, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
                    y += 22
                o, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 65])
                if o:
                    stream_wrist.push(buf.tobytes(), " | ".join(lines))

        # 持续夹持心跳：夹紧状态下每 0.5s 补发一次夹爪力矩，防止高速挥剑时松脱
        if arm is not None and not grip_state["open"] and time.time() - state.get("last_grip_hold", 0.0) > 0.5:
            state["last_grip_hold"] = time.time()
            try:
                arm.p.GripperCtrl(args.close_angle, args.effort, 0x01, 0x00)
            except Exception:
                pass

        if args.duration and time.time() - t_start > args.duration:
            break
        time.sleep(0.004)
except KeyboardInterrupt:
    print("\n[main] 中断", flush=True)
finally:
    stop_evt.set()
    if ctrl:
        ctrl.stop(); time.sleep(0.2)
    if arm is not None:
        try:
            import math as _math
            set_gripper(True)      # 退出时自动张开夹爪，方便下次放东西
            cur = arm.read_joints()
            for i in range(50):
                k = 0.5 - 0.5 * _math.cos(_math.pi * ((i + 1) / 50.0))
                step = [c + (h2 - c) * k for c, h2 in zip(cur, home_j)]
                step[1] = max(step[1], args.j2_min)
                arm.send_joints(step)
                time.sleep(0.025)
            print(f"[arm] 回中位 {[round(v,1) for v in arm.read_joints()]}，保持使能", flush=True)
        except Exception as e:
            print("[arm] 回位失败", e)
    if diag_fp is not None:
        try: diag_fp.close()
        except Exception: pass
    pose_pool.close()
    hands_pool.close()
    stream_pose.stop()
    stream_wrist.stop()
    cam335.close()
    print("[main] 结束", flush=True)
