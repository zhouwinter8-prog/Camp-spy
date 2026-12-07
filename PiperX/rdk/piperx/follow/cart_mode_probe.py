#!/usr/bin/env python3
"""逐个试 move_mode，并打印 mode_feed，找出哪个模式下 EndPoseCtrl 真的生效。"""
import time

from arm import PiperArm

for mm in (0x00, 0x02, 0x01):
    a = PiperArm(can="can1", speed_rate=20)
    a.connect()
    # 完全照搬已验证可行的序列
    a.p.EnablePiper()
    time.sleep(0.6)
    a.p.MotionCtrl_2(0x01, mm, 20, 0x00, 0, 0x01)
    time.sleep(0.5)
    a.p.EnablePiper()
    time.sleep(0.5)
    a.p.MotionCtrl_2(0x01, mm, 20, 0x00, 0, 0x01)
    time.sleep(0.4)

    st = a.p.GetArmStatus().arm_status
    home = a.read_pose()
    print(f"\n=== move_mode=0x{mm:02X} === ctrl={a.ctrl_mode()} mode_feed={st.mode_feed} "
          f"en={a.enable_status()}")
    print(f"  home Z={home[2]/1000:.1f}")

    tgt = list(home)
    tgt[2] = home[2] + 30000
    t0 = time.time()
    while time.time() - t0 < 1.6:
        a.p.EndPoseCtrl(*[int(round(v)) for v in tgt])
        time.sleep(0.05)
    time.sleep(0.6)
    e = a.read_pose()
    print(f"  +30mm -> 实走 {e[2]/1000-home[2]/1000:+6.1f}mm  ΔX={e[0]/1000-home[0]/1000:+5.1f}")

    a.p.DisablePiper()
    a.standby()
    a.close()
    time.sleep(1.0)
