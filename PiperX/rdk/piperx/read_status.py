#!/usr/bin/env python3
"""PiperX arm status reader (read-only).

Usage:
    python3 read_status.py [can_iface] [--watch N]

Never enables or commands the arm. Prints joints, end pose, gripper and status.
"""
import argparse
import math
import time

from piper_sdk import C_PiperInterface_V2

UNIT_DEG = 0.001


def snapshot(p):
    j = p.GetArmJointMsgs()
    pose = p.GetArmEndPoseMsgs()
    grip = p.GetArmGripperMsgs()
    st = p.GetArmStatus()
    return j, pose, grip, st


def fmt(j, pose, grip, st):
    js = j.joint_state
    ep = pose.end_pose
    gs = grip.gripper_state
    s = st.arm_status
    joints = [js.joint_1, js.joint_2, js.joint_3, js.joint_4, js.joint_5, js.joint_6]
    lines = []
    lines.append(f"[t={time.strftime('%H:%M:%S')}] Hz joint={j.Hz:.0f} pose={pose.Hz:.0f} grip={grip.Hz:.0f}")
    lines.append("  joints(deg): " + "  ".join(f"J{i+1}={v*UNIT_DEG:8.3f}" for i, v in enumerate(joints)))
    lines.append(
        "  end pose  : "
        f"X={ep.X_axis*0.001:8.2f}mm Y={ep.Y_axis*0.001:8.2f}mm Z={ep.Z_axis*0.001:8.2f}mm "
        f"RX={ep.RX_axis*UNIT_DEG:8.2f} RY={ep.RY_axis*UNIT_DEG:8.2f} RZ={ep.RZ_axis*UNIT_DEG:8.2f}"
    )
    foc = getattr(gs, "foc_status", None)
    if foc is not None:
        enabled = foc.driver_enable_status
        flags = ("OVT" if foc.motor_overheating else "") + ("OC" if foc.driver_overcurrent else "") \
            + ("ERR" if foc.driver_error_status else "") + ("SENS" if foc.sensor_status else "")
    else:
        code = int(gs.status_code)
        enabled = bool(code >> 6 & 1)
        flags = ""
    lines.append(
        f"  gripper   : stroke={gs.grippers_angle*0.001:.2f} (raw {gs.grippers_angle}) "
        f"effort={gs.grippers_effort*0.001:.3f}Nm enabled={enabled} flags={flags or 'none'}"
    )
    lines.append(
        f"  status    : ctrl={s.ctrl_mode} arm={s.arm_status} mode={s.mode_feed} "
        f"motion={s.motion_status} err={s.err_code} teach={s.teach_status}"
    )
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("can", nargs="?", default="can1")
    ap.add_argument("--watch", type=float, default=0, help="seconds between repeats (0 = once)")
    ap.add_argument("--count", type=int, default=0, help="number of repeats (0 = infinite with --watch)")
    args = ap.parse_args()

    p = C_PiperInterface_V2(args.can)
    p.ConnectPort()
    time.sleep(1.5)

    if args.watch <= 0:
        print(fmt(*snapshot(p)))
        return

    n = 0
    try:
        while True:
            print(fmt(*snapshot(p)))
            n += 1
            if args.count and n >= args.count:
                break
            time.sleep(args.watch)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
