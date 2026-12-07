#!/usr/bin/env python3
"""用 PosePool 重写预览服务：4 实例并行，画面从 ~4.6 FPS 提到 ~15 FPS。"""
import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from camera import Camera
from pose_pool import PosePool
from retarget import Retargeter, draw_overlay

ap = argparse.ArgumentParser()
ap.add_argument("--source", default="auto")
ap.add_argument("--port", type=int, default=8080)
ap.add_argument("--workers", type=int, default=4)
ap.add_argument("--side", default="right")
ap.add_argument("--width", type=int, default=640)
ap.add_argument("--height", type=int, default=480)
args = ap.parse_args()

latest_jpeg = b""
lock = threading.Lock()
stats = {"fps": 0.0, "det": 0, "total": 0, "status": "启动中", "workers": args.workers}
running = True


def capture_loop():
    global latest_jpeg
    try:
        cam = Camera(args.source, width=args.width, height=args.height)
    except Exception as e:
        with lock:
            stats["status"] = f"打不开视频源: {e}"
        return
    if not cam.cap.isOpened():
        with lock:
            stats["status"] = f"打不开视频源 {args.source}"
        return

    pool = PosePool(n_workers=args.workers)
    rt = Retargeter(side=args.side, mirror=True)
    with lock:
        stats["status"] = "运行中"

    t_fps = time.time()
    n_done = 0
    last_done = 0
    fps = 0.0
    last_draw_seq = -1
    while running:
        frame = cam.read()
        if frame is None:
            time.sleep(0.02)
            continue
        pool.submit(frame)

        item = pool.latest()
        if item is None:
            time.sleep(0.01)
            continue
        seq, bgr, pose, t_recv = item
        if seq == last_draw_seq:
            time.sleep(0.005)
            continue
        last_draw_seq = seq

        m = rt.measure(pose) if pose else None
        j = rt.to_joints(m) if (m and m.get("ok")) else None

        # 判断人是不是贴太近：可见关键点的包围盒高度占比
        too_close = False
        if pose and pose.get("image"):
            ys = [v[1] for v in pose["image"].values() if v[3] > 0.5]
            if ys and (max(ys) - min(ys)) > 0.55:
                too_close = True

        n_done += 1
        with lock:
            stats["total"] += 1
            if j is not None:
                stats["det"] += 1

        if j is not None:
            msg = f"az {m['az']:6.1f}  elev {m['elev']:6.1f}  flex {m['flex']:6.1f}"
            msg2 = "target " + " ".join(f"{v:6.1f}" for v in j[:3])
            color = (0, 200, 0)
        elif m and "az" in m:
            msg = f"az {m['az']:6.1f}  elev {m['elev']:6.1f}  flex {m['flex']:6.1f}"
            msg2 = f"GATE BLOCKED: {m.get('why')} - arm frozen"
            color = (0, 140, 255)
        else:
            msg = f"NO POSE: {(m or {}).get('why', 'no_pose')}"
            msg2 = "step back - keep shoulder/elbow/wrist inside frame"
            color = (0, 0, 255)

        now = time.time()
        if now - t_fps >= 1.0:
            done = pool.frames_done
            fps = (done - last_done) / max(now - t_fps, 1e-3)
            last_done = done
            t_fps = now
            with lock:
                stats["fps"] = fps

        lines = [
            f"pose={'Y' if j is not None else 'N'}  {fps:4.1f} FPS  "
            f"{args.workers} workers  {time.strftime('%H:%M:%S')}",
            msg,
            msg2,
        ]
        vis = draw_overlay(bgr.copy(), pose, j, lines)
        cv2.rectangle(vis, (0, 0), (vis.shape[1], 4), color, -1)
        cv2.rectangle(vis, (8, 8), (vis.shape[1] - 8, vis.shape[0] - 8), color, 1)
        if j is None:
            cv2.putText(vis, "STEP BACK 2.5-3m", (12, vis.shape[0] - 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2, cv2.LINE_AA)
        elif too_close:
            cv2.putText(vis, "TOO CLOSE - BACK UP !", (12, vis.shape[0] - 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 3, cv2.LINE_AA)
        ok2, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 72])
        if ok2:
            with lock:
                latest_jpeg = buf.tobytes()

    pool.close()
    cam.close()


PAGE = ("<!doctype html><html><head><meta charset=utf-8>"
        "<title>PiperX 姿态预览</title>"
        "<style>body{margin:0;background:#111;color:#eee;font-family:sans-serif;text-align:center}"
        "img{max-width:100%;height:auto}h3{font-weight:400;margin:8px}"
        "#s{margin:6px;font-size:13px;color:#9cf}</style></head>"
        "<body><h3>Gemini 335 + MediaPipe Pose &nbsp;|&nbsp; "
        "<a href=\"/snap\" style=\"color:#6cf\">单帧截图</a>"
        "&nbsp;|&nbsp;<a href=\"/stats\" style=\"color:#6cf\">状态JSON</a></h3>"
        "<div id=s>...</div><img src=\"/stream\">"
        "<script>setInterval(async()=>{try{const r=await fetch('/stats');const j=await r.json();"
        "document.getElementById('s').textContent="
        "`${j.fps.toFixed(1)} FPS ｜ ${j.workers} 实例并行 ｜ 已跟踪 ${j.det}/${j.total} 帧 ｜ ${j.status}`;}"
        "catch(e){}},1000)</script></body></html>").encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)
        elif self.path == "/stream":
            self.send_response(200)
            self.send_header("Cache-Control", "no-cache, private")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            try:
                while running:
                    with lock:
                        data = latest_jpeg
                    if not data:
                        time.sleep(0.02)
                        continue
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n")
                    self.wfile.write(f"Content-Length: {len(data)}\r\n\r\n".encode())
                    self.wfile.write(data)
                    self.wfile.write(b"\r\n")
                    time.sleep(1 / 30)
            except Exception:
                pass
        elif self.path == "/snap":
            with lock:
                data = latest_jpeg
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path == "/stats":
            with lock:
                body = json.dumps(stats).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)


if __name__ == "__main__":
    t_start = time.time()
    threading.Thread(target=capture_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print(f"预览: http://0.0.0.0:{args.port}/  ({args.workers} 实例)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        running = False
