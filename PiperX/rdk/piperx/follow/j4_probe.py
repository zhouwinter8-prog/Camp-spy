#!/usr/bin/env python3
"""在笛卡尔模式下扫 Z / θ，看 J4（腕部旋转）会不会自己变。"""
import math
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=40)
a.connect()
a.enter_cartesian(0x00)
home = a.read_pose()
x0, y0, z0 = home[0] / 1000, home[1] / 1000, home[2] / 1000
r0 = math.hypot(x0, y0)
th0 = math.atan2(y0, x0)
print(f"home X={x0:.1f} Y={y0:.1f} Z={z0:.1f}  r={r0:.1f} th={math.degrees(th0):.1f}")
print(f"{'Z':>6} {'θ':>6} | {'J1':>7}{'J2':>7}{'J3':>7}{'J4':>7}{'J5':>7}{'J6':>7}")


def goto(z, dth_deg, secs=1.6):
    tgt = list(home)
    th = th0 + math.radians(dth_deg)
    tgt[0] = r0 * math.cos(th) * 1000
    tgt[1] = r0 * math.sin(th) * 1000
    tgt[2] = z * 1000
    t0 = time.time()
    while time.time() - t0 < secs:
        a.send_pose(tgt)
        time.sleep(0.05)
    time.sleep(0.5)
    j = a.read_joints()
    e = a.read_pose()
    print(f"{e[2]/1000:6.1f} {dth_deg:6.1f} | " + "".join(f"{v:7.1f}" for v in j))
    return j


for z in (z0, z0 + 80, z0 + 160, z0 + 240, z0 + 160, z0):
    goto(z, 0)
for dth in (0, 40, 80, 40, 0, -40, -80):
    goto(z0, dth)

a.close()
