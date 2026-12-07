#!/usr/bin/env python3
"""标定方向：J2+ / J3- 时末端 Z、X 怎么变（判断哪个方向是"抬大臂"/"弯肘"）。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=20)
a.connect()
assert a.enter_can_control() and a.enable(), "模式/使能失败"
a.max_step = 0.5


def pose():
    ep = a.p.GetArmEndPoseMsgs().end_pose
    return (ep.X_axis / 1000.0, ep.Y_axis / 1000.0, ep.Z_axis / 1000.0)


def move(j_idx, delta, secs=1.2):
    cur = a.read_joints()
    tgt = list(cur)
    tgt[j_idx] += delta
    n = int(secs * 50)
    for i in range(1, n + 1):
        step = [c + (t - c) * i / n for c, t in zip(cur, tgt)]
        a.send_joints(step)
        time.sleep(1 / 50)
    time.sleep(0.4)
    return a.read_joints()


home = a.read_joints()
p0 = pose()
print(f"初始 J={[round(v,1) for v in home]}")
print(f"     末端 X={p0[0]:7.1f} Y={p0[1]:7.1f} Z={p0[2]:7.1f} mm")

try:
    # J2 +15
    j = move(1, 15)
    p = pose()
    print(f"\nJ2 +15 -> J={[round(v,1) for v in j[:3]]}")
    print(f"     末端 X={p[0]:7.1f} Y={p[1]:7.1f} Z={p[2]:7.1f}   dZ={p[2]-p0[2]:+7.1f} dX={p[0]-p0[0]:+7.1f}")
    move(1, -15)

    # J2 -15（往反方向）
    j = move(1, -15)
    p = pose()
    print(f"\nJ2 -15 -> J={[round(v,1) for v in j[:3]]}")
    print(f"     末端 X={p[0]:7.1f} Y={p[1]:7.1f} Z={p[2]:7.1f}   dZ={p[2]-p0[2]:+7.1f} dX={p[0]-p0[0]:+7.1f}")
    move(1, 15)

    # J3 -25
    j = move(2, -25)
    p = pose()
    print(f"\nJ3 -25 -> J={[round(v,1) for v in j[:3]]}")
    print(f"     末端 X={p[0]:7.1f} Y={p[1]:7.1f} Z={p[2]:7.1f}   dZ={p[2]-p0[2]:+7.1f} dX={p[0]-p0[0]:+7.1f}")
    move(2, 25)
finally:
    cur = a.read_joints()
    for i in range(40):
        step = [c + (h - c) * (i + 1) / 40 for c, h in zip(cur, home)]
        a.send_joints(step)
        time.sleep(0.03)
    a.hold()
    a.p.DisablePiper()
    a.standby()
    a.close()
    print("\n已回 home 并待机")
