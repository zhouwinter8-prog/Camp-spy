#!/usr/bin/env python3
"""复现成功序列：先回待机(ctrl=0)，再切 0x02 并重新使能，然后发末端位姿。"""
import time

from arm import PiperArm

a = PiperArm(can="can1", speed_rate=20)
a.connect()

# 1) 先回待机，让 ctrl_mode 从 0 起步
a.p.MotionCtrl_2(0x00, 0x01, 20, 0x00, 0, 0x01)
time.sleep(0.6)
print("待机后 ctrl_mode =", a.ctrl_mode())

# 2) 切笛卡尔
a.p.MotionCtrl_2(0x01, 0x02, 20, 0x00, 0, 0x01)
time.sleep(0.5)
print("切模式后 ctrl_mode =", a.ctrl_mode())

# 3) 使能 + 重发模式
a.p.EnablePiper()
time.sleep(0.7)
a.p.MotionCtrl_2(0x01, 0x02, 20, 0x00, 0, 0x01)
time.sleep(0.4)
print("使能 =", a.enable_status(), " ctrl_mode =", a.ctrl_mode())

home = a.read_pose()
print(f"home X={home[0]/1000:.1f} Y={home[1]/1000:.1f} Z={home[2]/1000:.1f}")

for dz in (20, 60, 120, 200):
    tgt = list(home)
    tgt[2] = home[2] + dz * 1000
    t0 = time.time()
    while time.time() - t0 < 1.5:
        a.p.EndPoseCtrl(*[int(round(v)) for v in tgt])
        time.sleep(0.05)
    time.sleep(0.6)
    e = a.read_pose()
    print(f"目标 Δ{dz:+4d}mm -> 实走 {e[2]/1000-home[2]/1000:+6.1f}mm  X={e[0]/1000:6.1f} "
          f"err={a.p.GetArmStatus().arm_status.err_code}")
    # 回 home
    t0 = time.time()
    while time.time() - t0 < 1.2:
        a.p.EndPoseCtrl(*[int(round(v)) for v in home])
        time.sleep(0.05)
    time.sleep(0.5)

a.p.DisablePiper()
a.standby()
a.close()
