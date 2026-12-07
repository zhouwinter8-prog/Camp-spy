#!/usr/bin/env python3
"""小步下降测试：从 home 抬到 +200，再每 20mm 往下走，看能不能下来。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=30)
a.connect()
a.enter_cartesian(0x00)
home = a.read_pose()
z0 = home[2] / 1000.0
print(f"home Z={z0:.1f}")


def go(z, secs=1.2):
    tgt = list(home)
    tgt[2] = z * 1000.0
    t0 = time.time()
    while time.time() - t0 < secs:
        a.send_pose(tgt)
        time.sleep(0.05)
    time.sleep(0.4)
    return a.read_pose()[2] / 1000.0


print("\n-- 往上 --")
for dz in (50, 100, 150, 200):
    got = go(z0 + dz)
    print(f"  +{dz:3d} -> {got:6.1f} (Δ{got-z0:+6.1f})")

print("\n-- 每 20mm 往下 --")
for dz in (180, 160, 140, 120, 100, 80, 60, 40, 20, 0):
    got = go(z0 + dz)
    print(f"  +{dz:3d} -> {got:6.1f} (Δ{got-z0:+6.1f})")

a.p.DisablePiper()
a.standby()
a.close()
print("done")
