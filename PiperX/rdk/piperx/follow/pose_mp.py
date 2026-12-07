"""MediaPipe Pose 封装。

优先用新版 Tasks API（pose_landmarker_*.task），
旧版 solutions.pose 存在时也能用。输出统一成
{name: (x, y, z, visibility, presence)} 的图像坐标 + 世界坐标两套。
"""
import os
import urllib.request

import numpy as np

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)
MODEL_DIR = os.path.expanduser("~/piperx/follow/models")

# MediaPipe 33 点里有用的那几个
IDX = {
    "nose": 0,
    "left_shoulder": 11, "right_shoulder": 12,
    "left_elbow": 13, "right_elbow": 14,
    "left_wrist": 15, "right_wrist": 16,
    "left_pinky": 17, "right_pinky": 18,
    "left_index": 19, "right_index": 20,
    "left_thumb": 21, "right_thumb": 22,
    "left_hip": 23, "right_hip": 24,
}


def ensure_model(path=None):
    path = path or os.path.join(MODEL_DIR, "pose_landmarker_lite.task")
    if os.path.isfile(path) and os.path.getsize(path) > 1_000_000:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    urllib.request.urlretrieve(MODEL_URL, path)
    return path


class PoseEstimator:
    def __init__(self, model_path=None, min_detection=0.5, min_tracking=0.5,
                 running_mode="video", num_poses=1, complexity=0):
        self.mode = None
        self.running_mode = running_mode
        self.complexity = complexity
        self._legacy = None
        self._landmarker = None

        try:
            import mediapipe as mp
        except Exception as e:  # pragma: no cover
            raise RuntimeError(f"mediapipe 未安装: {e}")

        self.mp = mp

        # 0) 优先用经典 solutions API（RDK X5 上 0.10.x 验证可用，无需 .task 模型）
        try:
            self._legacy = mp.solutions.pose.Pose(
                static_image_mode=(running_mode == "image"),
                model_complexity=complexity,
                smooth_landmarks=True,
                min_detection_confidence=min_detection,
                min_tracking_confidence=min_tracking,
            )
            self.mode = "solutions"
            return
        except Exception as e:
            self._sol_err = e

        # 1) 新版 Tasks API
        try:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            path = ensure_model(model_path)
            base = mp_python.BaseOptions(model_asset_path=path)
            opts = vision.PoseLandmarkerOptions(
                base_options=base,
                running_mode=getattr(vision.RunningMode, running_mode.upper()),
                num_poses=num_poses,
                min_pose_detection_confidence=min_detection,
                min_pose_presence_confidence=min_detection,
                min_tracking_confidence=min_tracking,
            )
            self._landmarker = vision.PoseLandmarker.create_from_options(opts)
            self.mode = "tasks"
            return
        except Exception as e:
            self._tasks_err = e

        raise RuntimeError(f"MediaPipe Pose 初始化失败: solutions={self._sol_err}; tasks={self._tasks_err}")

    # ------------------------------------------------------------------
    def process(self, frame_bgr, timestamp_ms=None):
        """返回 dict: {'image': {...}, 'world': {...}, 'raw': landmark_list}

        每个 landmark 是 (x, y, z, visibility)。
        image 坐标: x/y 归一化到 [0,1]（y 向下），z 相对深度。
        world 坐标: 米，原点在髋部中心，轴向跟相机一致（y 向下）。
        """
        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])
        if self.mode == "tasks":
            img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
            if self.running_mode == "image":
                res = self._landmarker.detect(img)
            else:
                ts = int(timestamp_ms if timestamp_ms is not None else 0)
                res = self._landmarker.detect_for_video(img, ts)
            if not res.pose_landmarks:
                return None
            lms = res.pose_landmarks[0]
            wlms = res.pose_world_landmarks[0] if res.pose_world_landmarks else None
            image = {
                k: (lms[i].x, lms[i].y, lms[i].z, lms[i].visibility)
                for k, i in IDX.items() if i < len(lms)
            }
            world = {}
            if wlms:
                world = {
                    k: (wlms[i].x, wlms[i].y, wlms[i].z, wlms[i].visibility)
                    for k, i in IDX.items() if i < len(wlms)
                }
            return {"image": image, "world": world, "raw": lms}

        # legacy
        rgb.flags.writeable = False
        res = self._legacy.process(rgb)
        if not res.pose_landmarks:
            return None
        lms = res.pose_landmarks.landmark
        wlms = res.pose_world_landmarks.landmark if res.pose_world_landmarks else None
        image = {k: (lms[i].x, lms[i].y, lms[i].z, lms[i].visibility) for k, i in IDX.items()}
        world = {}
        if wlms:
            world = {k: (wlms[i].x, wlms[i].y, wlms[i].z, wlms[i].visibility) for k, i in IDX.items()}
        return {"image": image, "world": world, "raw": lms}

    def close(self):
        try:
            if self._landmarker is not None:
                self._landmarker.close()
            if self._legacy is not None:
                self._legacy.close()
        except Exception:
            pass
