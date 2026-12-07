#!/usr/bin/env python3
"""用新的 enter_cartesian（自包含序列）再测 Z 行程。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=20)
a.connect()
ok = a.enter_cartesian(0x00)
print("enter_cartesian ->", ok, "可以开始测")

home = a.read_pose()
print(f"home X={home[0]/1000:.1f} Y={home[1]/1000:.1f} Z={home[2]/1000:.1f}")

for dz in (20, 60, 120, 200, 300, -60, -120):
    tgt = list(home)
    tgt[2] = home[2] + dz * 1000
    t0 = time.time()
    while time.time() - t0 < 1.5:
        a.send_pose(tgt)
        time.sleep(0.05)
    time.sleep(0.6)
    e = a.read_pose()
    print(f"目标 Δ{dz:+5d}mm -> 实走 {e[2]/1000-home[2]/1000:+7.1f}mm  "
          f"X={e[0]/1000:6.1f} (ΔX={e[0]/1000-home[0]/1000:+5.1f}) err={a.p.GetArmStatus().arm_status.err_code}")
    t0 = time.time()
    while time.time() - t0 < 1.2:
        a.send_pose(home)
        time.sleep(0.05)
    time.sleep(0.5)

a.p.DisablePiper()
a.standby()
a.close()
print("done")
