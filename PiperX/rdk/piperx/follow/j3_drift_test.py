#!/usr/bin/env python3
"""只动 J3（肘）时末端 X 漂多少？决定能不能用"固定 J4/J2"的关节模式。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=40)
a.connect()
if not a.enter_can_control():
    raise SystemExit("mode fail")
a.enable()
a.move_mode = 0x01
a.resend_mode()
a.max_step = 1.0

base = a.read_joints()
e0 = a.read_pose()
print(f"基准 X={e0[0]/1000:7.1f} Z={e0[2]/1000:7.1f}  J={[round(v,1) for v in base]}")
print(f"{'dJ3':>6} {'X':>9} {'Z':>9} {'dX':>8} {'dZ':>8} {'J4':>7}")


def ramp_j3(delta, secs=1.5):
    tgt = list(base)
    tgt[2] = base[2] + delta
    n = int(secs * 50)
    t0 = time.time()
    for i in range(1, n + 1):
        step = [c + (t - c) * i / n for c, t in zip(base, tgt)]
        a.send_joints(step)
        time.sleep(1 / 50)
    time.sleep(0.6)
    e = a.read_pose()
    j = a.read_joints()
    print(f"{delta:6.0f} {e[0]/1000:9.1f} {e[2]/1000:9.1f} "
          f"{(e[0]-e0[0])/1000:8.1f} {(e[2]-e0[2])/1000:8.1f} {j[3]:7.1f}")


for d in (-15, -30, -45, -60):
    ramp_j3(d)
# 回位
ramp_j3(0)

a.close()
