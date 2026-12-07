#!/usr/bin/env python3
"""扫 J2，看大臂到底怎么动（末端 Z/X/Y 轨迹），为大幅跟随定标。"""
import sys
import time

from arm import PiperArm

TARGET = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
STEP = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0

a = PiperArm(can="can1", speed_rate=25)
a.connect()
assert a.enter_can_control() and a.enable()
a.max_step = 0.8


def ep():
    e = a.p.GetArmEndPoseMsgs().end_pose
    return e.X_axis / 1000.0, e.Y_axis / 1000.0, e.Z_axis / 1000.0, e.RX_axis / 1000.0


def ramp_to(j_idx, value, secs=1.2):
    cur = a.read_joints()
    tgt = list(cur)
    tgt[j_idx] = value
    n = max(1, int(secs * 50))
    for i in range(1, n + 1):
        a.send_joints([c + (t - c) * i / n for c, t in zip(cur, tgt)])
        time.sleep(1 / 50)
    time.sleep(0.35)


home = a.read_joints()
print(f"home J={[round(v,1) for v in home]}")
x, y, z, rx = ep()
print(f"     X={x:7.1f} Y={y:7.1f} Z={z:7.1f} RX={rx:6.1f}")

print(f"\n{'J2':>6} {'X':>8} {'Y':>8} {'Z':>8} {'dZ':>8}")
j2 = home[1]
try:
    while j2 < TARGET - 0.1:
        j2 = min(TARGET, j2 + STEP)
        ramp_to(1, j2, 1.0)
        cur = a.read_joints()
        x, y, z, rx = ep()
        print(f"{cur[1]:6.1f} {x:8.1f} {y:8.1f} {z:8.1f} {z-home[0]*0:8.1f}")
        if z < -50:
            print("⚠️ Z 掉太低，停")
            break
finally:
    print("\n回 home…")
    cur = a.read_joints()
    for i in range(50):
        a.send_joints([c + (h - c) * (i + 1) / 50 for c, h in zip(cur, home)])
        time.sleep(0.03)
    a.hold()
    a.p.DisablePiper()
    a.standby()
    a.close()
