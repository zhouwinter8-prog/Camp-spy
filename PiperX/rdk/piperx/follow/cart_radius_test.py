#!/usr/bin/env python3
"""在更大半径下测 Z 行程：先把末端移到 X≈200 的位置，再看能上下多少。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=30)
a.connect()
a.enter_cartesian(0x00)
home = a.read_pose()
print(f"home X={home[0]/1000:.1f} Y={home[1]/1000:.1f} Z={home[2]/1000:.1f}")


def go(x_mm, z_mm, secs=2.0):
    tgt = list(home)
    tgt[0] = x_mm * 1000.0
    tgt[2] = z_mm * 1000.0
    t0 = time.time()
    while time.time() - t0 < secs:
        a.send_pose(tgt)
        time.sleep(0.05)
    time.sleep(0.6)
    e = a.read_pose()
    return e[0] / 1000.0, e[2] / 1000.0


# 先往外伸（X 变大），同时抬高一点
print("\n-- 往外伸展 --")
for x in (120, 160, 200, 240):
    gx, gz = go(x, 250)
    print(f"  目标 X={x} Z=250 -> 实际 X={gx:6.1f} Z={gz:6.1f}")

# 在新位置上下扫
print("\n-- 在 X≈200 处上下扫 Z --")
base_x = 200
for z in (200, 240, 280, 320, 360, 400, 360, 320, 280, 240, 200, 180, 160):
    gx, gz = go(base_x, z, secs=1.6)
    print(f"  目标 Z={z:4d} -> 实际 Z={gz:6.1f}  (X={gx:6.1f})")

a.p.DisablePiper()
a.standby()
a.close()
print("done")
