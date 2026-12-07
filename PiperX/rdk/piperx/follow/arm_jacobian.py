#!/usr/bin/env python3
"""测 J2/J3 对末端 X（前后）、Z（高度）的偏导，用来做"只走 Z 不走 X"的补偿。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=20)
a.connect()
assert a.enter_can_control() and a.enable()
a.max_step = 0.6


def pose():
    e = a.p.GetArmEndPoseMsgs().end_pose
    return e.X_axis / 1000.0, e.Y_axis / 1000.0, e.Z_axis / 1000.0


def hold(j, secs=0.9):
    n = int(secs * 50)
    cur = a.read_joints()
    for i in range(1, n + 1):
        a.send_joints([c + (t - c) * i / n for c, t in zip(cur, j)])
        time.sleep(1 / 50)
    time.sleep(0.5)


def probe(base, idx, delta):
    tgt = list(base)
    tgt[idx] += delta
    hold(tgt)
    p = pose()
    hold(base)
    return p


base = a.read_joints()
p0 = pose()
print(f"基准 J={[round(v,1) for v in base]}")
print(f"     X={p0[0]:7.1f} Y={p0[1]:7.1f} Z={p0[2]:7.1f}")

for d in (5.0, -5.0):
    p = probe(base, 1, d)
    print(f"J2 {d:+5.1f}° -> dX={p[0]-p0[0]:+7.2f}  dZ={p[2]-p0[2]:+7.2f}")
for d in (5.0, -5.0):
    p = probe(base, 2, d)
    print(f"J3 {d:+5.1f}° -> dX={p[0]-p0[0]:+7.2f}  dZ={p[2]-p0[2]:+7.2f}")

# 抬起一段后再测一次，看偏导是否随位形变化
raised = list(base)
raised[1] += 40
raised[2] -= 40
hold(raised)
pr = pose()
print(f"\n抬起后 J={[round(v,1) for v in raised]}")
print(f"       X={pr[0]:7.1f} Z={pr[2]:7.1f}")
for d in (5.0,):
    p = probe(raised, 1, d)
    print(f"J2 {d:+5.1f}° -> dX={p[0]-pr[0]:+7.2f}  dZ={p[2]-pr[2]:+7.2f}")
    p = probe(raised, 2, d)
    print(f"J3 {d:+5.1f}° -> dX={p[0]-pr[0]:+7.2f}  dZ={p[2]-pr[2]:+7.2f}")

hold(base)
a.p.DisablePiper()
a.standby()
a.close()
print("done")
