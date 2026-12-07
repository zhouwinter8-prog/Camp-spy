#!/usr/bin/env python3
"""PiperX 跟随（笛卡尔版）：相机 -> MediaPipe -> 末端位姿 -> 机械臂。

关键点：用 EndPoseCtrl 走笛卡尔，控制器自己解 IK，
所以"手抬高"只改末端 Z，X/Y 不动 —— 不会出现往前伸的漂移。

用法：
  ~/piperx/follow/run.sh run.py --duration 60 --speed 40 --z-scale 400
"""
import argparse
import math
import os
import sys
import threading
import time

import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from camera import Camera, list_video_nodes
from pose_pool import PosePool
from retarget import Retargeter, draw_overlay


class CartesianFollow(threading.Thread):
    """50Hz：把 (z_mm, theta_deg) 目标转成末端位姿并下发。

    坐标系：以 home 时刻的末端为基准，
      - 高度 Z = z0 + z_scale*lift（X/Y 半径恒定，所以是纯竖直）
      - 方位 theta = th0 + th_scale*side（绕基座转动，末端沿圆弧走）
    """

    def __init__(self, arm, home_pose, rate_hz=50.0,
                 max_mm_tick=6.0, max_deg_tick=1.6, log=print):
        super().__init__(daemon=True)
        self.arm = arm
        self.dt = 1.0 / rate_hz
        self.max_mm = max_mm_tick
        self.max_deg = max_deg_tick
        self.log = log

        self.x0 = home_pose[0] / 1000.0
        self.y0 = home_pose[1] / 1000.0
        self.z0 = home_pose[2] / 1000.0
        self.r0 = max(math.hypot(self.x0, self.y0), 1.0)
        self.th0 = math.atan2(self.y0, self.x0) * 180 / math.pi
        self.rot = [home_pose[3], home_pose[4], home_pose[5]]

        self.z = self.z0
        self.th = self.th0
        self.tgt_z = self.z0
        self.tgt_th = self.th0
        self.raw_z = self.z0
        self.raw_th = self.th0
        self._sent_z = self.z0
        self._sent_th = self.th0
        self.tau = 0.08                 # 目标低通时间常数，抹平视觉 15-20Hz 的台阶
        self.target_ts = time.time()
        self.running = False
        self.lost_timeout = 0.8
        self.z_max = 450.0
        self._last_mode = 0.0

    def submit(self, z_mm, th_deg):
        z_lo = max(self.z0 - 110.0, 60.0)      # 别往桌子底下钻
        self.raw_z = max(z_lo, min(self.z_max, z_mm))
        self.raw_th = max(self.th0 - 120.0, min(self.th0 + 120.0, th_deg))
        self.target_ts = time.time()

    def run(self):
        self.running = True
        last = time.time()
        while self.running:
            t0 = time.time()
            dt = max(t0 - last, 1e-3)
            last = t0

            if time.time() - self.target_ts > self.lost_timeout:
                # 丢帧：目标停在当前实际位置，不跳变
                self.raw_z, self.raw_th = self.z, self.th

            # 一阶低通：把 15-20Hz 的台阶变成连续运动
            a = 1.0 - math.exp(-dt / self.tau)
            self.z += (self.raw_z - self.z) * a
            self.th += (self.raw_th - self.th) * a

            # 再叠一层 slew 限幅做安全兜底
            dz = self.z - self._sent_z
            if abs(dz) > self.max_mm:
                self.z = self._sent_z + math.copysign(self.max_mm, dz)
            dth = self.th - self._sent_th
            if abs(dth) > self.max_deg:
                self.th = self._sent_th + math.copysign(self.max_deg, dth)
            self._sent_z, self._sent_th = self.z, self.th

            th_r = math.radians(self.th)
            x = self.r0 * math.cos(th_r)
            y = self.r0 * math.sin(th_r)
            pose = [x * 1000.0, y * 1000.0, self.z * 1000.0,
                    self.rot[0], self.rot[1], self.rot[2]]
            try:
                self.arm.send_pose(pose)
            except Exception as e:
                self.log(f"[ctrl] 下发失败: {e}")

            if time.time() - self._last_mode > 1.0:
                self._last_mode = time.time()
                try:
                    self.arm.resend_mode()
                except Exception:
                    pass

            sleep = self.dt - (time.time() - t0)
            if sleep > 0:
                time.sleep(sleep)

    def stop(self):
        self.running = False


class Capture(threading.Thread):
    def __init__(self, source, pool, width=640, height=480, log=print):
        super().__init__(daemon=True)
        self.source = source
        self.pool = pool
        self.width = width
        self.height = height
        self.log = log
        self.running = True
        self.cam = None
        self.err = None
        self.fps = 0.0

    def run(self):
        try:
            self.cam = Camera(self.source, width=self.width, height=self.height)
        except Exception as e:
            self.err = str(e)
            return
        n = 0
        t = time.time()
        t_last_ok = time.time()
        while self.running:
            frame = self.cam.read()
            if frame is None:
                if time.time() - t_last_ok > 3.0:
                    self.err = "读不到画面（相机可能被其它进程占用）"
                    return
                time.sleep(0.02)
                continue
            t_last_ok = time.time()
            self.pool.submit(frame)
            n += 1
            if time.time() - t >= 2.0:
                self.fps = n / (time.time() - t)
                n = 0
                t = time.time()
        self.cam.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="auto")
    ap.add_argument("--can", default="can1")
    ap.add_argument("--no-arm", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--speed", type=int, default=70)
    ap.add_argument("--z-scale", type=float, default=150.0,
                    help="手每抬高 1 个归一化单位，末端 Z 抬多少 mm")
    ap.add_argument("--th-scale", type=float, default=70.0,
                    help="手每左右 1 个单位，底座转多少度")
    ap.add_argument("--z-flip", type=float, default=1.0, choices=[1.0, -1.0])
    ap.add_argument("--mirror", dest="mirror", action="store_true", default=False)
    ap.add_argument("--no-mirror", dest="mirror", action="store_false")
    ap.add_argument("--side", default="right", choices=["right", "left"])
    ap.add_argument("--max-mm-tick", type=float, default=10.0)
    ap.add_argument("--max-deg-tick", type=float, default=3.0)
    ap.add_argument("--min-vis", type=float, default=0.35)
    ap.add_argument("--calibrate", type=float, default=30.0)
    ap.add_argument("--ready-x", type=float, default=200.0, help="预备位末端 X(mm)")
    ap.add_argument("--ready-z", type=float, default=250.0, help="预备位末端 Z(mm)")
    ap.add_argument("--z-max", type=float, default=450.0, help="末端 Z 绝对上限(mm)")
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--stream-port", type=int, default=8080)
    ap.add_argument("--preview", default="")
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()

    print("[cam] /dev/video*:", [n["node"] for n in list_video_nodes()] or "无")

    pool = PosePool(n_workers=args.workers)
    cap = Capture(args.source, pool)
    cap.start()
    time.sleep(1.5)
    if cap.err:
        print(f"[cam] 打开失败: {cap.err}")
        return 2
    print(f"[cam] 采集中 {cap.fps:.1f} FPS")

    rt = Retargeter(side=args.side, mirror=args.mirror, vector="offset",
                    min_vis=args.min_vis)

    streamer = None
    if args.stream_port:
        from stream import MJPEGServer
        streamer = MJPEGServer(port=args.stream_port).start()

    arm = None
    ctrl = None
    home_pose = [0, -45000, 140000, -121000, 0, 0]
    if not args.no_arm:
        from arm import PiperArm
        arm = PiperArm(can=args.can, speed_rate=args.speed)
        arm.connect()
        print(f"[arm] 固件={arm.firmware()}")
        if not arm.enter_can_control():
            print("[arm] 进不了 CAN 控制模式"); return 3
        if not arm.enable():
            print("[arm] 使能失败"); return 3
        if not arm.enter_cartesian(0x00):
            print("[arm] 进不了笛卡尔模式"); return 3
        time.sleep(0.3)
        ctrl = CartesianFollow(arm, arm.read_pose(),
                               max_mm_tick=args.max_mm_tick,
                               max_deg_tick=args.max_deg_tick)

    # ---- 标定中立位（必须在机械臂移动到预备位之前做，否则手臂会挡住相机）----
    print("[cal] 站好、手臂自然下垂，采集中（最多等 30 秒，站进画面就行）……")
    t0 = time.time()
    n_cal = 0
    last_tip = 0.0
    while time.time() - t0 < max(args.calibrate, 30.0) and n_cal < 20:
        item = pool.latest()
        if item:
            m = rt.measure(item[2])
            if rt.calibrate_add(m):
                n_cal += 1
        if time.time() - last_tip > 3.0:
            last_tip = time.time()
            print(f"[cal]   已采 {n_cal}/20  （{'请站进画面' if n_cal == 0 else '继续保持'}）", flush=True)
        time.sleep(0.05)
    neutral = rt.calibrate_finish()
    print(f"[cal] 采样 {n_cal} 次，中立位 = {neutral}")
    if n_cal < 5:
        print("[cal] ❌ 没采到足够样本（人不在画面里），退出，不动机械臂")
        if streamer is not None:
            streamer.stop()
        cap.running = False
        pool.close()
        if arm is not None:
            print("[arm] 保持使能停在初始位（不失能）")
            arm.close()
        return 4
    n_lift = neutral["elev"] / 60.0 if neutral else 0.0

    # ---- 标定完成后再把机械臂伸到预备位 ----
    if arm is not None:
        hp = arm.read_pose()
        ready = list(hp)
        ready[0] = args.ready_x * 1000.0
        ready[2] = args.ready_z * 1000.0
        print(f"[arm] 移动到预备位 X={args.ready_x:.0f} Z={args.ready_z:.0f} ...")
        t0 = time.time()
        while time.time() - t0 < 3.0:
            arm.send_pose(ready)
            time.sleep(0.05)
        time.sleep(0.8)
        home_pose = arm.read_pose()
        print(f"[arm] home 末端 = X{home_pose[0]/1000:.1f} Y{home_pose[1]/1000:.1f} "
              f"Z{home_pose[2]/1000:.1f} RX{home_pose[3]/1000:.1f}")
        ctrl.z0 = home_pose[2] / 1000.0
        ctrl.z_max = args.z_max
        ctrl.x0 = home_pose[0] / 1000.0
        ctrl.y0 = home_pose[1] / 1000.0
        ctrl.r0 = max(math.hypot(ctrl.x0, ctrl.y0), 1.0)
        ctrl.th0 = math.atan2(ctrl.y0, ctrl.x0) * 180 / math.pi
        ctrl.z = ctrl.z0
        ctrl.th = ctrl.th0
        ctrl.tgt_z = ctrl.z0
        ctrl.tgt_th = ctrl.th0
        ctrl.rot = [home_pose[3], home_pose[4], home_pose[5]]
        ctrl.start()
    n_side = neutral["az"] / 60.0 if neutral else 0.0

    writer = None
    if args.preview:
        writer = cv2.VideoWriter(args.preview, cv2.VideoWriter_fourcc(*"mp4v"),
                                 15.0, (640, 480))

    t_start = time.time()
    last_seq = -1
    last_draw = 0.0
    last_log = 0.0
    n_det = 0
    n_tot = 0
    try:
        while True:
            item = pool.latest()
            if item is None:
                time.sleep(0.01)
                continue
            seq, bgr, pose, _ = item
            if seq != last_seq:
                last_seq = seq
                m = rt.measure(pose) if pose else None
                ok = bool(m and m.get("ok"))
                n_tot += 1
                zt = tht = None
                if ok:
                    lift = m["lift"] - n_lift
                    side = m["side"] - n_side
                    zt = home_pose[2] / 1000.0 + args.z_flip * args.z_scale * lift
                    tht = (ctrl.th0 if ctrl else -33.2) + args.th_scale * side * (-1 if args.mirror else 1)
                    n_det += 1
                    if ctrl is not None:
                        ctrl.submit(zt, tht)

                if time.time() - last_log > 1.0:
                    last_log = time.time()
                    el = time.time() - t_start
                    fps = pool.frames_done / max(el, 1e-3)
                    tag = "OK" if ok else (f"BLOCK {m.get('why')}" if m and "az" in m else "NOPOSE")
                    extra = ""
                    if ctrl is not None:
                        extra = (f" z={ctrl.z:6.1f}mm th={ctrl.th:6.1f}°")
                    print(f"[{el:5.1f}s] {fps:4.1f}fps det {100*n_det/max(n_tot,1):3.0f}% "
                          f"{tag:<22}{extra}", flush=True)

                if time.time() - last_draw > 0.05:
                    last_draw = time.time()
                    lines = [f"{pool.frames_done/max(time.time()-t_start,1e-3):4.1f} FPS | "
                             f"det {100*n_det/max(n_tot,1):3.0f}% | "
                             f"{'NO-ARM' if args.no_arm else 'CARTESIAN'}"]
                    if ok:
                        lines.append(f"lift {m['lift']-n_lift:+.2f}  side {m['side']-n_side:+.2f}")
                    elif m and "az" in m:
                        lines.append(f"BLOCKED {m.get('why')}")
                    else:
                        lines.append("NO POSE")
                    if ctrl is not None:
                        lines.append(f"Z {ctrl.z:6.1f} mm   th {ctrl.th:6.1f} deg")
                    vis = draw_overlay(bgr.copy(), pose, None, lines)
                    if writer is not None:
                        writer.write(vis)
                    if streamer is not None:
                        ok2, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 60])
                        if ok2:
                            streamer.push(buf.tobytes(), " | ".join(lines))
                    if not args.headless:
                        cv2.imshow("piper follow", vis)
                        if (cv2.waitKey(1) & 0xFF) == ord("q"):
                            break

            if args.duration and time.time() - t_start > args.duration:
                print("[main] 到时间，停止")
                break
    except KeyboardInterrupt:
        print("\n[main] 中断")
    finally:
        if ctrl is not None:
            ctrl.stop()
            time.sleep(0.25)
        # 回初始位（保持使能，绝不能失能——失能会砸下来）
        if arm is not None and home_pose is not None:
            try:
                cur = arm.read_pose()
                n = 60
                for i in range(1, n + 1):
                    t = i / n
                    pose = [cur[k] + (home_pose[k] - cur[k]) * t for k in range(6)]
                    arm.send_pose(pose)
                    time.sleep(0.03)
                time.sleep(0.5)
                print(f"[arm] 已回到初始位 "
                      f"X{home_pose[0]/1000:.1f} Z{home_pose[2]/1000:.1f}，保持使能")
            except Exception as e:
                print("[arm] 回初始位失败:", e)
        if writer is not None:
            writer.release()
        if streamer is not None:
            streamer.stop()
        cap.running = False
        pool.close()
        if arm is not None:
            print("[arm] 保持使能待机（不失能，避免砸落）")
            arm.close()
        print("[main] 结束")
    return 0


if __name__ == "__main__":
    sys.exit(main())
