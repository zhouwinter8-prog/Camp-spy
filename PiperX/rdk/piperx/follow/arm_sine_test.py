#!/usr/bin/env python3
"""不接相机，用正弦目标验证整条控制链（FollowController + slew + 模式补发）。"""
import math
import time

from arm import PiperArm
from run import FollowController

a = PiperArm(can="can1", speed_rate=10)
a.connect()
assert a.enter_can_control(), "模式切换失败"
assert a.enable(), "使能失败"
a.max_step = 0.6

home = a.read_joints()
print("home:", [round(v, 2) for v in home])

ctrl = FollowController(a, max_step_deg=0.6)
ctrl.start()
rt = None

AMP = 8.0
DUR = 12.0
t0 = time.time()
track = []
try:
    while time.time() - t0 < DUR:
        t = time.time() - t0
        tgt = list(home)
        tgt[0] = home[0] + AMP * math.sin(2 * math.pi * 0.15 * t)   # J1 慢摆
        tgt[2] = home[2] - AMP * math.sin(2 * math.pi * 0.1 * t)    # J3 同相位相反
        ctrl.submit(tgt)
        track.append((t, tgt[0], a.read_joints()[0], tgt[2], a.read_joints()[2]))
        time.sleep(0.2)
finally:
    ctrl.stop()
    time.sleep(0.2)
    # 回 home
    cur = a.read_joints()
    for i in range(40):
        step = [c + (h - c) * (i + 1) / 40.0 for c, h in zip(cur, home)]
        a.send_joints(step)
        time.sleep(0.05)
    a.hold()
    try:
        a.p.DisablePiper()
    except Exception:
        pass
    a.standby()
    a.close()

print("\n t     cmdJ1   fbJ1   err    cmdJ3   fbJ3   err")
for t, c1, f1, c3, f3 in track[::5]:
    print(f"{t:5.1f} {c1:7.2f} {f1:7.2f} {f1-c1:6.2f}  {c3:7.2f} {f3:7.2f} {f3-c3:6.2f}")
errs = [abs(f1 - c1) for _, c1, f1, _, _ in track]
print(f"\nJ1 跟踪误差: 均值 {sum(errs)/len(errs):.2f}°  最大 {max(errs):.2f}°")
