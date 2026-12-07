#!/usr/bin/env python3
"""小幅"点头"测试：每个关节 +3° 再回原位，确认方向与运动学正常。"""
import sys
import time

from arm import PiperArm

JOINTS = [int(x) for x in (sys.argv[1].split(",") if len(sys.argv) > 1 else ["0", "1", "2"])]
DEG = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0

a = PiperArm(can="can1", speed_rate=5)
a.connect()
if not a.enter_can_control():
    raise SystemExit("mode fail")
if not a.enable():
    raise SystemExit("enable fail")

home = a.read_joints()
print("home:", [round(v, 2) for v in home])

def ramp(target, secs=1.0, hz=50):
    cur = a.read_joints()
    n = max(1, int(secs * hz))
    for i in range(1, n + 1):
        step = [c + (t - c) * i / n for c, t in zip(cur, target)]
        a.send_joints(step)
        time.sleep(1.0 / hz)
    time.sleep(0.2)
    return a.read_joints()

try:
    for j in JOINTS:
        target = list(home)
        target[j] += DEG
        print(f"\n>>> J{j+1} +{DEG}°  (target {target[j]:.2f})")
        got = ramp(target, 1.0)
        print("   反馈:", [round(v, 2) for v in got], " 到位误差 %.2f" % (got[j] - target[j]))
        time.sleep(0.4)
        back = ramp(home, 1.0)
        print("   回位:", [round(v, 2) for v in back], " 误差 %.2f" % (back[j] - home[j]))
        time.sleep(0.3)
finally:
    print("\n回 home 并待机")
    ramp(home, 1.0)
    a.hold()
    try:
        a.p.DisablePiper()
    except Exception:
        pass
    a.standby()
    a.close()
