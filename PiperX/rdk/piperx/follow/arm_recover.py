#!/usr/bin/env python3
"""Recover a gravity-rested PiPER-X back to the desktop test pose.

After a power loss the arm rests a few degrees outside the program range on
J2/J3, so the read-only startup check refuses to start and the live run cannot
begin. This is the only supported way back: it enables the motors while
holding the measured pose, raises J1-J3 before rotating the wrist, opens the
empty gripper, and aborts on the first sign that a joint is not following its
setpoint.

It never disables the motors, never returns to a startup pose on exit and
never closes the gripper. Without --apply it only reads and prints the plan.
"""

import argparse
import math
import signal
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from arm import JOINT_LIMITS, RECOVERY_LIMITS, PiperArm

SEND_HZ = 50.0
TRACK_TOLERANCE_DEG = 3.0
TRACK_GRACE = 0.15
LIFT_AXES = (0, 1, 2)
WRIST_AXES = (3, 4, 5)


class RecoveryError(RuntimeError):
    """Recovery stopped; the arm keeps holding the last commanded setpoint."""


def clamp(joints, limits):
    return [min(high, max(low, v)) for v, (low, high) in zip(joints, limits)]


def validate_target(target, limits=JOINT_LIMITS):
    """The desktop test pose must be six finite angles inside the program range."""
    if len(target) != 6 or any(not math.isfinite(v) for v in target):
        raise ValueError("目标必须是六个有限角度")
    for i, (v, (low, high)) in enumerate(zip(target, limits), start=1):
        if not low <= v <= high:
            raise ValueError(f"目标 J{i}={v:.2f}° 超出程序关节范围 {low:g}° 至 {high:g}°")
    return list(target)


def plan_phases(current, target, rate, min_seconds=0.4):
    """Raise J1-J3 before rotating the wrist, so the gripper leaves the table first."""
    if not 0.5 <= rate <= 15.0:
        raise ValueError("恢复速度应在 0.5°/s 至 15°/s 之间")
    if min_seconds < 0:
        raise ValueError("最短阶段时间不能为负")
    phases = []
    for name, axes in (("raise", LIFT_AXES), ("wrist", WRIST_AXES)):
        delta = max(abs(target[i] - current[i]) for i in axes)
        if delta <= 1e-9:
            continue
        phases.append({"name": name, "axes": axes, "delta": round(delta, 3),
                       "seconds": round(max(delta / rate, min_seconds), 2)})
    return phases


class RampMonitor:
    """Abort when a measured joint stops following the command."""

    def __init__(self, tolerance=TRACK_TOLERANCE_DEG, grace=TRACK_GRACE):
        if not 0 < tolerance <= 10.0 or grace < 0:
            raise ValueError("跟踪公差应在 0° 至 10° 内，宽限时间不能为负")
        self.tolerance = tolerance
        self.grace = grace
        self.since = None

    def check(self, now, setpoint, measured):
        worst = max(abs(a - b) for a, b in zip(setpoint, measured))
        if worst <= self.tolerance:
            self.since = None
            return worst
        if self.since is None:
            self.since = now
        elif now - self.since >= self.grace:
            raise RecoveryError(f"关节未跟随指令：最大偏差 {worst:.2f}°")
        return worst


def ramp_step(setpoint, goal, axes, step):
    nxt = list(setpoint)
    for i in axes:
        delta = goal[i] - nxt[i]
        nxt[i] += max(-step, min(step, delta))
    return nxt


def at_goal(setpoint, goal, axes, epsilon=1e-9):
    return all(abs(goal[i] - setpoint[i]) <= epsilon for i in axes)


def _stopped(stop):
    return stop is not None and stop.is_set()


def _wait(until, stop):
    delay = until - time.monotonic()
    if delay <= 0:
        return
    if stop is not None:
        stop.wait(delay)
    else:
        time.sleep(delay)


def read_state_retry(arm, *, stop=None, timeout=3.0):
    """A freshly opened socket needs a few frames before every axis pair is live."""
    why = "未收到实时反馈"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _stopped(stop):
            raise KeyboardInterrupt
        try:
            return arm.read_state(RECOVERY_LIMITS)
        except TimeoutError as exc:
            why = str(exc)
        _wait(time.monotonic() + 0.05, stop)
    raise RecoveryError(f"机械臂反馈未就绪：{why}")


def gripper_feedback(arm):
    """Return (width_mm, effort_nm, status) or None when the frame is missing or stale."""
    if arm.dry_run:
        return None
    try:
        msg = arm.p.GetArmGripperMsgs()
        stamp = msg.time_stamp
        state = msg.gripper_state
        if not stamp or not -0.02 <= time.time() - stamp <= 0.25:
            return None
        return state.grippers_angle / 1000.0, state.grippers_effort / 1000.0, state.status_code
    except (AttributeError, TypeError, ValueError, RuntimeError, OSError):
        return None


def open_gripper(arm, angle, effort, tolerance_mm, *, log=print, stop=None, deadline=None):
    """Open an empty gripper and confirm the jaws actually reached the target width."""
    target_mm = angle / 1000.0
    if arm.dry_run:
        arm.send_gripper(angle, effort)
        log(f"[recover] 夹爪张开 {target_mm:.1f}mm（模拟）")
        return target_mm
    last = None
    started = time.monotonic()
    while True:
        if _stopped(stop):
            raise KeyboardInterrupt
        if deadline is not None and time.monotonic() > deadline:
            raise RecoveryError("夹爪张开超时")
        arm.send_gripper(angle, effort)
        feedback = gripper_feedback(arm)
        if feedback is not None:
            width, torque, status = feedback
            if status & 0x3F:
                raise RecoveryError(f"夹爪驱动报错 0x{status:02x}")
            if status & 0x40:
                last = width
                if abs(width - target_mm) <= tolerance_mm:
                    log(f"[recover] 夹爪张开 {width:.2f}mm，扭矩 {torque:+.3f}Nm")
                    return width
        if time.monotonic() - started > 2.0:
            raise RecoveryError(f"夹爪未能张开到 {target_mm:.1f}mm（当前 {last}）")
        time.sleep(0.1)


def _ramp(arm, start, goal, axes, *, rate, stop, monitor, log, name, deadline=None):
    dt = 1.0 / SEND_HZ
    step = rate * dt
    setpoint = list(start)
    began = time.monotonic()
    last_report = began
    ticks = 0
    while not at_goal(setpoint, goal, axes):
        if _stopped(stop):
            raise KeyboardInterrupt
        if deadline is not None and time.monotonic() > deadline:
            raise RecoveryError(f"{name} 阶段超时")
        setpoint = ramp_step(setpoint, goal, axes, step)
        arm.send_joints(setpoint)
        ticks += 1
        now = time.monotonic()
        monitor.check(now, setpoint, arm.check_joint_hold(RECOVERY_LIMITS))
        if now - last_report >= 1.0:
            last_report = now
            log(f"[recover] {name} {[round(v, 1) for v in setpoint]}")
        _wait(began + ticks * dt, stop)
    return setpoint


def recover(arm, target, *, rate=6.0, log=print, stop=None, settle=0.4,
            gripper=None, deadline=None):
    """Hold the measured pose, raise J1-J3, open the gripper, then align the wrist."""
    monitor = RampMonitor()
    validate_target(target)
    joints, mode, _, enabled = read_state_retry(arm, stop=stop)
    log(f"[recover] 当前 {[round(v, 3) for v in joints]} mode=0x{mode:02X} enabled={enabled}")
    if mode not in (0x00, 0x01):
        raise RecoveryError(f"控制模式 0x{mode:02X}，需先退出示教模式")
    if max(abs(a - b) for a, b in zip(joints, target)) <= 3.0:
        log("[recover] 已在桌面测试位 3° 以内，不动机械臂")
        return list(joints)

    phases = plan_phases(joints, target, rate)
    plan = " | ".join(f"{p['name']} J{p['axes'][0] + 1}-J{p['axes'][-1] + 1} "
                      f"{p['delta']:.1f}° {p['seconds']:.1f}s" for p in phases)
    log(f"[recover] 计划 {plan} @ {rate:.1f}°/s")

    hold = clamp(joints, JOINT_LIMITS)
    arm.hold_pose(hold, limits=RECOVERY_LIMITS, stop_event=stop,
                  position_tolerance_deg=4.0)
    if settle:
        _wait(time.monotonic() + settle, stop)
    joints = arm.check_joint_hold(RECOVERY_LIMITS)
    log(f"[recover] 保持到位 {[round(v, 2) for v in joints]}")

    setpoint = list(joints)
    opened = False
    for phase in phases:
        axes = phase["axes"]
        if phase["name"] == "wrist" and not opened:
            if gripper:
                open_gripper(arm, *gripper, log=log, stop=stop, deadline=deadline)
            opened = True
        goal = [target[i] if i in axes else setpoint[i] for i in range(6)]
        setpoint = _ramp(arm, setpoint, goal, axes, rate=rate, stop=stop,
                         monitor=monitor, log=log, name=phase["name"], deadline=deadline)
        log(f"[recover] {phase['name']} 完成 {[round(v, 2) for v in setpoint]}")
        if phase["name"] == "raise" and not opened:
            if gripper:
                open_gripper(arm, *gripper, log=log, stop=stop, deadline=deadline)
            opened = True

    joints = arm.check_joint_hold(RECOVERY_LIMITS)
    error = max(abs(a - b) for a, b in zip(joints, target))
    log(f"[recover] 到位 {[round(v, 2) for v in joints]} 最大偏差 {error:.2f}°")
    if error > TRACK_TOLERANCE_DEG:
        raise RecoveryError(f"未到达桌面测试位，最大偏差 {error:.2f}°")
    return joints


def recovery_target(args):
    from run_dog import starting_pose

    return validate_target(starting_pose(SimpleNamespace(start_j1=args.start_j1,
                                                        start_j2=args.start_j2,
                                                        start_j3=args.start_j3)))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--can", default="can1")
    parser.add_argument("--apply", action="store_true", help="enable and move; default is read-only")
    parser.add_argument("--dry-run", action="store_true", help="simulate without touching CAN")
    parser.add_argument("--rate", type=float, default=6.0, help="degrees per second (0.5-15)")
    parser.add_argument("--speed", type=int, default=10, help="controller speed percent (1-30)")
    parser.add_argument("--settle", type=float, default=0.4)
    parser.add_argument("--start-j1", type=float, default=0.0)
    parser.add_argument("--start-j2", type=float, default=40.0)
    parser.add_argument("--start-j3", type=float, default=-30.0)
    parser.add_argument("--open-angle", type=int, default=70000)
    parser.add_argument("--effort", type=int, default=1200)
    parser.add_argument("--grip-tolerance-mm", type=float, default=2.5)
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args(argv)
    for name in ("rate", "settle", "timeout", "start_j1", "start_j2", "start_j3"):
        if not math.isfinite(getattr(args, name)):
            parser.error(f"--{name.replace('_', '-')} must be finite")
    if not 0.5 <= args.rate <= 15.0:
        parser.error("--rate must be within 0.5-15 deg/s")
    if not 1 <= args.speed <= 30:
        parser.error("--speed must be within 1-30 percent")
    if not 0 <= args.settle <= 5 or not 1 <= args.timeout <= 600:
        parser.error("--settle must be within 0-5 s and --timeout within 1-600 s")
    if not 0 <= args.open_angle <= 100000 or not 0 < args.effort <= 5000:
        parser.error("invalid gripper opening or effort")
    return args


def main(argv=None):
    args = parse_args(argv)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *a: stop.set())
    signal.signal(signal.SIGTERM, lambda *a: stop.set())
    try:
        target = recovery_target(args)
    except ValueError as exc:
        print(f"[recover] {exc}", flush=True)
        return 3
    print(f"[recover] 目标 {[round(v, 2) for v in target]} | {args.rate:.1f}°/s | "
          f"控制器速度 {args.speed}% | 夹爪张开 {args.open_angle / 1000:.1f}mm", flush=True)
    gripper = (args.open_angle, args.effort, args.grip_tolerance_mm)

    if not args.apply and not args.dry_run:
        arm = PiperArm(can=args.can, speed_rate=args.speed)
        try:
            arm.connect(passive=True)
            joints, mode, _, enabled = read_state_retry(arm, stop=stop)
            print(f"[recover] 当前 {[round(v, 3) for v in joints]} mode=0x{mode:02X} "
                  f"enabled={enabled}", flush=True)
            for phase in plan_phases(joints, target, args.rate):
                print(f"[recover] 阶段 {phase['name']} J{phase['axes'][0] + 1}-"
                      f"J{phase['axes'][-1] + 1} {phase['delta']:.1f}° {phase['seconds']:.1f}s",
                      flush=True)
            print("[recover] 未加 --apply，只读检查，未使能也未下发", flush=True)
            return 0
        except (RuntimeError, OSError, ValueError, TimeoutError) as exc:
            print(f"[recover] 检查失败：{exc}", flush=True)
            return 3
        finally:
            if arm.p is not None:
                arm.p.DisconnectPort()

    import fcntl

    with Path(__file__).with_name(".run_dog.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("[recover] 跟随程序仍占用控制器，先用 ./dog_fast2.sh --stop 退出", flush=True)
            return 3
        arm = PiperArm(can=args.can, speed_rate=args.speed, dry_run=args.dry_run)
        try:
            arm.connect(passive=True)
            deadline = time.monotonic() + args.timeout
            joints = recover(arm, target, rate=args.rate, log=print, stop=stop,
                             settle=args.settle, gripper=gripper, deadline=deadline)
        except KeyboardInterrupt:
            print("[recover] 被中断，保持最后指令", flush=True)
            return 130
        except (RecoveryError, RuntimeError, OSError, ValueError, TimeoutError) as exc:
            print(f"[recover] 中止：{exc}", flush=True)
            return 3
        finally:
            # Never disable: a disabled arm drops. Keep the last setpoint.
            try:
                arm.hold_joint_position(RECOVERY_LIMITS)
            except (RuntimeError, OSError, ValueError, TimeoutError):
                pass
            if arm.p is not None:
                arm.p.DisconnectPort()
        print(f"[recover] 完成 {[round(v, 2) for v in joints]}，机械臂保持使能并停在测试位", flush=True)
        print("[recover] 下一步：./dog_fast2.sh --check-arm && ./dog_fast2.sh --live", flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
