"""相机取流封装：支持 UVC 摄像头索引、视频文件、GStreamer 管道。"""
import os
import time

import cv2


def find_color_node(prefer="YUYV"):
    """在 /dev/video* 里找带指定格式（默认 YUYV）的彩色节点。

    Orbbec 相机每插拔一次，节点号会变（见过 video6 / video7），所以不能写死。
    """
    import glob
    import subprocess

    nodes = sorted(glob.glob("/dev/video*"),
                   key=lambda p: int(p.replace("/dev/video", "") or 0))
    for n in nodes:
        try:
            r = subprocess.run(["v4l2-ctl", "-d", n, "--list-formats"],
                               capture_output=True, text=True, timeout=3)
        except Exception:
            continue
        if prefer in (r.stdout or ""):
            return n
    return None


def _has_format(node, prefer):
    """判断节点是否支持某个像素格式。

    优先用 v4l2-ctl；这块 S100P 系统没装 v4l-utils，就退化成"真开一次流看能不能出帧"。
    """
    import shutil
    import subprocess

    if shutil.which("v4l2-ctl"):
        try:
            r = subprocess.run(["v4l2-ctl", "-d", node, "--list-formats"],
                               capture_output=True, text=True, timeout=3)
            return prefer in (r.stdout or "")
        except Exception:
            pass

    # 退路：只有彩色节点能出 YUYV/MJPG 帧，深度/IR 节点读不出普通帧
    if prefer not in ("YUYV", "MJPG"):
        return False
    try:
        import cv2
        cap = cv2.VideoCapture(node, cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            return False
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*prefer))
        ok = False
        for _ in range(10):
            ok, _f = cap.read()
            if ok:
                break
        cap.release()
        return bool(ok)
    except Exception:
        return False


def find_node_by_name(substr, prefer="YUYV"):
    """按设备名找节点（节点号每次重启/插拔都会变，名字是稳定的）。

    例：find_node_by_name("335") 找头部 Gemini 335 的彩色节点；
        find_node_by_name("Gemini(TM)") 找腕部那台。
    """
    import glob

    nodes = sorted(glob.glob("/dev/video*"),
                   key=lambda p: int(p.replace("/dev/video", "") or 0))
    for n in nodes:
        base = n.split("/")[-1]
        try:
            name = open(f"/sys/class/video4linux/{base}/name").read().strip()
        except Exception:
            continue
        if substr not in name:
            continue
        if _has_format(n, prefer):
            return n
    return None


def resolve_source(source, prefer="YUYV"):
    if source in (None, "", "auto"):
        node = find_color_node(prefer)
        if node is None:
            raise RuntimeError("没找到彩色视频节点（相机没插或格式不对）")
        return node
    return source


class Camera:
    def __init__(self, source, width=640, height=480, fps=30, fourcc="YUYV"):
        source = resolve_source(source)
        self.source = source
        self.width = width
        self.height = height
        self.fps = fps
        self.is_file = isinstance(source, str) and os.path.isfile(source)

        if isinstance(source, str) and source.isdigit():
            source = int(source)

        if isinstance(source, str) and source.startswith(("v4l2://", "gst-launch")):
            pipeline = source[len("v4l2://"):] if source.startswith("v4l2://") else source
            self.cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
            self.backend = "gstreamer"
        else:
            if isinstance(source, int):
                self.cap = cv2.VideoCapture(source, cv2.CAP_V4L2)
                self.backend = "v4l2"
            else:
                self.cap = cv2.VideoCapture(source)
                self.backend = "default"
            if not self.is_file and self.cap.isOpened() and fourcc:
                # 注意：Gemini 335 只出 YUYV，设成 MJPG 会直接拿不到帧
                self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                self.cap.set(cv2.CAP_PROP_FPS, fps)
                self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not self.cap.isOpened():
            raise RuntimeError(f"无法打开视频源: {source!r} (backend={self.backend})")

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            return None
        if self.is_file and (frame.shape[1], frame.shape[0]) != (self.width, self.height):
            frame = cv2.resize(frame, (self.width, self.height))
        return frame

    def close(self):
        try:
            self.cap.release()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def list_video_nodes():
    """列出 /dev/video* 与 v4l2 设备名，便于确认相机是否在线。"""
    out = []
    if not os.path.isdir("/dev"):
        return out
    for name in sorted(os.listdir("/dev")):
        if not name.startswith("video"):
            continue
        path = os.path.join("/dev", name)
        info = {"node": path, "name": "", "formats": []}
        try:
            with open(f"/sys/class/video4linux/{name}/name") as f:
                info["name"] = f.read().strip()
        except Exception:
            pass
        out.append(info)
    return out


if __name__ == "__main__":
    nodes = list_video_nodes()
    if not nodes:
        print("没有 /dev/video* 设备：相机没插或没枚举")
    for n in nodes:
        print(f"{n['node']}\t{n['name']}")
