#!/usr/bin/env python3
import sys
sys.path.insert(0, "/home/sunrise/piperx/follow")
from arm import PiperArm

a = PiperArm()
a.connect()
print("mode", a.ctrl_mode(), "enable", a.p.GetArmEnableStatus())
e = a.read_pose()
print("pose(mm/deg)", [round(v / 1000.0, 1) for v in e])
print("joints", [round(v, 1) for v in a.read_joints()])
print("err", a.p.GetArmStatus().arm_status.err_code)
a.close()
