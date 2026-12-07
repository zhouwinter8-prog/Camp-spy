"""人体手臂姿态 -> 机械臂关节角 的映射（镜像跟随）。

输入：MediaPipe Pose 的 world landmarks（米，髋部原点，y 向下）。
输出：6 个关节角（度）。

核心三自由度：
  az   上臂在水平面内的方位角（绕竖直轴），对应 J1 底座旋转
  elev 上臂相对水平面的仰角（-90=自然下垂，0=平举，+90=举过头顶），对应 J2
  flex 上臂与前臂的夹角（0=完全伸直，90=弯 90°，越大越弯），对应 J3

J4/J5/J6 先固定，留接口。
"""
import math

import numpy as np

R2D = 180.0 / math.pi

# Piper 关节限位（度），留了一点余量
LIMITS = [
    (-148.0, 148.0),   # J1
    (2.0, 172.0),      # J2
    (-168.0, -3.0),    # J3
    (-98.0, 98.0),     # J4
    (-68.0, 68.0),     # J5
    (-118.0, 118.0),   # J6
]

SIDE_IDX = {
    "right": ("right_shoulder", "right_elbow", "right_wrist"),
    "left": ("left_shoulder", "left_elbow", "left_wrist"),
}


def _v(lm, key):
    """取 landmark 的 (x,y,z) 世界坐标。"""
    x, y, z, vis = lm[key]
    return np.array([x, y, z], dtype=float), vis


def _angle(u, v):
    nu = np.linalg.norm(u)
    nv = np.linalg.norm(v)
    if nu < 1e-6 or nv < 1e-6:
        return 0.0
    c = float(np.clip(np.dot(u, v) / (nu * nv), -1.0, 1.0))
    return math.acos(c) * R2D


class Retargeter:
    def __init__(self, side="right", mirror=True,
                 gain=(1.0, 1.0, 1.0), home=(0.0, 60.0, -60.0, 0.0, 0.0, 0.0),
                 min_vis=0.5, max_extrap=1.6, elev_to="j2", elev_sign=1.0,
                 vector="upper", g3_lift=0.0):
        self.side = side
        self.mirror = mirror
        self.gain = gain
        self.home = list(home)
        self.elev_to = elev_to      # "j2"=抬臂用 J2；"j3"=抬臂用 J3（本机实测 J3 才对）
        self.elev_sign = elev_sign  # -1 = 反过来（抬反了就翻这个）
        self.vector = vector        # "upper"=看上臂方向；"hand"=看肩->手，更像"跟着我的手"
        self.g3_lift = g3_lift      # 额外用"手的高度"驱动肘，让肘跟着劈砍大幅摆动
        self.min_vis = min_vis
        self.max_extrap = max_extrap
        self.limits = [tuple(x) for x in LIMITS]
        self.neutral = {"az": 0.0, "elev": -60.0, "flex": 170.0}
        self._cal = {"az": [], "elev": [], "flex": []}

    def set_home(self, home, span=30.0):
        """以真实姿态为 home，并把每关节限制收紧到 home±span（不越过机械限位）。"""
        self.home = [float(v) for v in home]
        lims = []
        for h, (lo, hi) in zip(self.home, LIMITS):
            lo2 = max(lo, h - span)
            hi2 = min(hi, h + span)
            # 若当前姿态本身超出标称限位，至少把它包含进来
            lo2 = min(lo2, h)
            hi2 = max(hi2, h)
            lims.append((lo2, hi2))
        self.limits = lims
        return lims

    # ------------------------------------------------------------------
    def measure(self, pose):
        """返回 {'az','elev','flex','ok','vis'} 或 None。"""
        if not pose or not pose.get("world"):
            return None
        w = pose["world"]
        img = pose.get("image") or {}
        s_key, e_key, w_key = SIDE_IDX[self.side]
        try:
            S, vs = _v(w, s_key)
            E, ve = _v(w, e_key)
            W, vw = _v(w, w_key)
        except KeyError:
            return None
        vis = min(vs, ve, vw)

        upper = E - S
        fore = W - E
        if np.linalg.norm(upper) < 1e-4 or np.linalg.norm(fore) < 1e-4:
            return {"ok": False, "vis": vis, "why": "degenerate"}

        # 跟随的"指向"：上臂方向 / 肩->手腕方向 / 手腕相对肩的偏移（最稳）
        if self.vector == "offset":
            d = W - S
            r = max(float(np.linalg.norm(d)), 0.25)
            lift = -d[1] / r          # >0 表示手比肩高
            side = d[0] / r           # 左右
            fwd = -d[2] / r
            az = side * 60.0          # 折算成"度当量"，后面乘 gain
            elev = lift * 60.0
            flex = _angle(E - S, W - E)
            out = {"az": az, "elev": elev, "flex": flex, "lift": lift, "side": side,
                   "fwd": fwd, "vis": vis, "ok": True, "why": ""}
        else:
            vec = (W - S) if self.vector == "hand" else upper
            horiz = math.hypot(vec[0], vec[2])
            az = math.atan2(vec[0], -vec[2]) * R2D
            elev = math.atan2(-vec[1], horiz) * R2D
            flex = _angle(upper, fore)
            out = {"az": az, "elev": elev, "flex": flex, "vis": vis, "ok": True, "why": ""}

        # 前臂相对上臂的偏摆（左右摆），用于 J5，暂存
        fore_h = np.array([fore[0], 0.0, fore[2]])
        up_h = np.array([upper[0], 0.0, upper[2]])
        out["yaw_fore"] = _angle(fore_h, up_h)

        # —— 安全门：不满足就不让机械臂跟，但角度照样返回给预览 ——
        if vis < self.min_vis:
            out.update(ok=False, why=f"vis_low({vis:.2f})")
            return out
        if img:
            # 只硬性要求肩膀在画面里；手腕允许稍微出界（手挥到边上时不要冻结）
            if s_key in img:
                x, y, _, v = img[s_key]
                if not (-0.05 < x < 1.05 and -0.05 < y < 1.05) or v < 0.25:
                    out.update(ok=False, why=f"out_of_frame:{s_key}")
                    return out
            if w_key in img:
                x, y, _, v = img[w_key]
                if not (-0.15 < x < 1.15 and -0.15 < y < 1.15) or v < 0.2:
                    out.update(ok=False, why=f"out_of_frame:{w_key}")
                    return out
        return out

    # ------------------------------------------------------------------
    def calibrate_add(self, m):
        if m and m.get("ok"):
            self._cal["az"].append(m["az"])
            self._cal["elev"].append(m["elev"])
            self._cal["flex"].append(m["flex"])
            return True
        return False

    def calibrate_finish(self):
        if not self._cal["az"]:
            return None
        self.neutral = {
            "az": float(np.median(self._cal["az"])),
            "elev": float(np.median(self._cal["elev"])),
            "flex": float(np.median(self._cal["flex"])),
        }
        return dict(self.neutral)

    # ------------------------------------------------------------------
    def to_joints(self, m):
        """测量值 -> 6 个关节角（度）。"""
        if not m or not m.get("ok"):
            return None
        n = self.neutral
        g1, g2, g3 = self.gain

        az = self._clip_delta(m["az"] - n["az"])
        elev = self._clip_delta(m["elev"] - n["elev"])
        flex = m["flex"]                       # 绝对角度，不受标定影响

        sign = -1.0 if self.mirror else 1.0
        j1 = self.home[0] + sign * g1 * az
        g2 = self.gain[1]
        if self.elev_to == "j3":
            # J3 变负 = 末端抬高（-25° 抬 148 mm）；elev_sign 可整体翻转方向
            j2 = self.home[1]
            j3 = self.home[2] - self.elev_sign * g2 * elev
        else:
            j2 = self.home[1] + self.elev_sign * g2 * elev
            # flex 越大（越弯）-> J3 越负（Piper 的 0 是伸直）
            # 另外可叠加"手的高度"驱动肘，让肘随劈砍一起大幅摆动
            j3 = (self.home[2]
                  - g3 * (flex - n["flex"])
                  - self.g3_lift * elev)

        j = [j1, j2, j3, self.home[3], self.home[4], self.home[5]]
        return [float(np.clip(v, lo, hi)) for v, (lo, hi) in zip(j, self.limits)]

    def _clip_delta(self, d):
        lim = self.max_extrap * 90.0
        return float(np.clip(d, -lim, lim))


def draw_overlay(frame, pose, joints, status_lines):
    """把骨架和关节目标画到帧上，方便调参。"""
    import cv2

    h, w = frame.shape[:2]
    if pose and pose.get("image"):
        img = pose["image"]
        bones = [
            ("left_shoulder", "right_shoulder"),
            ("left_shoulder", "left_elbow"), ("left_elbow", "left_wrist"),
            ("right_shoulder", "right_elbow"), ("right_elbow", "right_wrist"),
            ("left_shoulder", "left_hip"), ("right_shoulder", "right_hip"),
        ]
        for a, b in bones:
            if a in img and b in img:
                pa = (int(img[a][0] * w), int(img[a][1] * h))
                pb = (int(img[b][0] * w), int(img[b][1] * h))
                cv2.line(frame, pa, pb, (0, 255, 0), 2)
        for k in ("left_shoulder", "right_shoulder", "left_elbow",
                  "right_elbow", "left_wrist", "right_wrist"):
            if k in img:
                p = (int(img[k][0] * w), int(img[k][1] * h))
                cv2.circle(frame, p, 5, (0, 0, 255), -1)

    y = 22
    for line in status_lines:
        cv2.putText(frame, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(frame, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 0, 0), 1, cv2.LINE_AA)
        y += 22
    return frame
