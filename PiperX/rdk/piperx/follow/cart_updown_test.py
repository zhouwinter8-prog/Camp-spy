#!/usr/bin/env python3
"""验证：上下往返是否可控、抬高后能不能回来、卡住能否恢复。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=25)
a.connect()
a.enter_cartesian(0x00)
home = a.read_pose()
z0 = home[2] / 1000.0
print(f"home Z={z0:.1f}")


def go(z, secs=2.0):
    tgt = list(home)
    tgt[2] = z * 1000.0
    t0 = time.time()
    while time.time() - t0 < secs:
        a.send_pose(tgt)
        time.sleep(0.05)
    time.sleep(0.7)
    return a.read_pose()[2] / 1000.0


for z in (z0 + 100, z0, z0 + 200, z0, z0 + 250, z0, z0 - 30, z0):
    got = go(z)
    print(f"目标 Z={z:6.1f} -> 实际 {got:6.1f}  (Δ{got-z:+6.1f})")

# 如果卡住，试恢复
if abs(a.read_pose()[2] / 1000.0 - z0) > 20:
    print("⚠️ 卡住了，试 待机->重进笛卡尔 恢复")
    a.p.DisablePiper()
    a.p.MotionCtrl_2(0x00, 0x00, 20, 0x00, 0, 0x01)
    time.sleep(1.0)
    a.enter_cartesian(0x00)
    print("  恢复后:", go(z0))

a.p.DisablePiper()
a.standby()
a.close()
print("done")
