#!/usr/bin/env python3
"""测笛卡尔模式下，固定 X/Y 时 Z 到底能走多远（判断是不是目标不可达被忽略）。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=25)
a.connect()
assert a.enter_can_control() and a.enable()
assert a.enter_cartesian(0x02)
time.sleep(0.4)

home = a.read_pose()
print(f"home: X={home[0]/1000:.1f} Y={home[1]/1000:.1f} Z={home[2]/1000:.1f}")


def goto_z(z_mm, hold=1.6):
    tgt = list(home)
    tgt[2] = z_mm * 1000.0
    t0 = time.time()
    while time.time() - t0 < hold:
        a.send_pose(tgt)
        time.sleep(0.05)
    time.sleep(0.5)
    e = a.read_pose()
    st = a.p.GetArmStatus().arm_status
    return e, st


for dz in (20, 50, 100, 150, 200, 300, 400, -50, -100):
    z = home[2] / 1000.0 + dz
    e, st = goto_z(z)
    print(f"目标 Z={z:6.1f} (Δ{dz:+4d}) -> 实际 Z={e[2]/1000:6.1f} "
          f"(实走 {e[2]/1000-home[2]/1000:+6.1f})  X={e[0]/1000:6.1f} err={st.err_code}")
    # 回 home
    goto_z(home[2] / 1000.0, hold=1.2)

a.p.DisablePiper()
a.standby()
a.close()
print("done")
