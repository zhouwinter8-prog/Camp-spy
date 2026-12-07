"""关节模式跟随：只动 J1(左右) 和 J3(上下)，J2/J4/J5/J6 全部锁死。

这样做的好处：J4 完全不动（笛卡尔模式为了保持末端姿态会让 J4 转 ±26°），
实测只动 J3 时末端前后漂移最大 37mm/350mm，可接受。
"""
import math
import threading
import time


class JointFollow(threading.Thread):
    def __init__(self, arm, home_joints, rate_hz=50.0, max_deg_tick=3.0,
                 tau=0.07, log=print, j2_min=None, j1_lim=None, j3_lim=None):
        super().__init__(daemon=True)
        self.arm = arm
        self.home = [float(v) for v in home_joints]
        self.dt = 1.0 / rate_hz
        self.max_step = max_deg_tick
        self.tau = tau
        self.log = log

        self.cur = list(self.home)
        self.raw = list(self.home)
        self.sent = list(self.home)
        self.target_ts = time.time()
        self.lost_timeout = 0.9          # 丢帧先保持，久了才冻结
        self.deadband_deg = 0.35         # 角度微抖死区（手几乎不动时不要抖）
        self.running = False
        self._lock = threading.Lock()
        self._last_mode = 0.0
        self._ema = [0.0, 0.0]
        self._ema_init = False
        # 可动：J1/J2/J3；锁死：J4/J5/J6（用 home 里的固定值）
        # J1 限位默认 ±140，装到狗上后改为"以初始位为中心 ±90°（180° 平面）"
        self.j1_lim = (float(j1_lim[0]), float(j1_lim[1])) if j1_lim else (-140.0, 140.0)
        # J2 装到机器狗上时已经顶在限位，只能往前（增大），不能往回靠
        self.j2_lim = (float(j2_min) if j2_min is not None else 0.0, 170.0)
        # J3 上限（更负 = 抬得更高）；默认 -150，可收紧
        self.j3_lim = (float(j3_lim[0]), float(j3_lim[1])) if j3_lim else (-150.0, 0.0)

    def submit(self, j1, j2, j3):
        with self._lock:
            self.raw[0] = max(self.j1_lim[0], min(self.j1_lim[1], j1))
            self.raw[1] = max(self.j2_lim[0], min(self.j2_lim[1], j2))
            self.raw[2] = max(self.j3_lim[0], min(self.j3_lim[1], j3))
            self.target_ts = time.time()

    def run(self):
        self.running = True
        last = time.time()
        while self.running:
            t0 = time.time()
            dt = max(t0 - last, 1e-3)
            last = t0

            with self._lock:
                if time.time() - self.target_ts > self.lost_timeout:
                    self.raw[0], self.raw[1], self.raw[2] = self.cur[0], self.cur[1], self.cur[2]
                target = (self.raw[0], self.raw[1], self.raw[2])

            a = 1.0 - math.exp(-dt / self.tau)
            for k in (0, 1, 2):
                if abs(target[k] - self.cur[k]) < self.deadband_deg:
                    continue
                self.cur[k] += (target[k] - self.cur[k]) * a
                d = self.cur[k] - self.sent[k]
                if abs(d) > self.max_step:
                    self.cur[k] = self.sent[k] + math.copysign(self.max_step, d)
                self.sent[k] = self.cur[k]

            cmd = list(self.home)
            cmd[0] = self.cur[0]
            cmd[1] = self.cur[1]
            cmd[2] = self.cur[2]
            try:
                self.arm.send_joints(cmd)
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
