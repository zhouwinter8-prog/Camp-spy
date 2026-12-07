"""Regression checks for the gravity-rested arm recovery entry point."""

import math
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import arm_recover
from arm import JOINT_LIMITS, RECOVERY_LIMITS, PiperArm

COLLAPSED = [4.09, -2.875, 2.776, 33.679, -9.217, -12.045]
HELD = [4.09, 0.0, 0.0, 33.679, -9.217, -12.045]
TEST_POSE = [0.0, 40.0, -30.0, 2.85, 0.0, 2.6]


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeArm:
    """Stand-in for PiperArm that tracks commands the way a healthy arm would."""

    def __init__(self, joints, *, dry_run=False, width=3.4):
        self.joints = list(joints)
        self.enabled = False
        self.mode = 0x00
        self.dry_run = dry_run
        self.sent = []
        self.holds = []
        self.gripper_cmds = []
        self.width = width
        self.status = 0x40
        self.lag = 0.0
        self.events = []
        self.p = SimpleNamespace(GetArmGripperMsgs=self._gripper_msg)

    def _gripper_msg(self):
        state = SimpleNamespace(grippers_angle=int(round(self.width * 1000)),
                                grippers_effort=0, status_code=self.status)
        return SimpleNamespace(time_stamp=time.time(), gripper_state=state)

    def read_joints(self):
        return list(self.joints)

    def read_state(self, limits=JOINT_LIMITS):
        PiperArm._validate_joints(self.joints, limits)
        return list(self.joints), self.mode, 0x01, self.enabled

    def hold_pose(self, hold, *, limits=JOINT_LIMITS, stop_event=None,
                  position_tolerance_deg=1.0):
        PiperArm._validate_joints(hold, limits)
        if not 0 < position_tolerance_deg <= 5:
            raise ValueError("保持姿态公差应在 0° 至 5° 内")
        self.holds.append(list(hold))
        self.joints = list(hold)
        self.enabled = True
        self.mode = 0x01
        self.events.append(("hold", list(hold)))
        return list(hold)

    def check_joint_hold(self, limits=JOINT_LIMITS):
        PiperArm._validate_joints(self.joints, limits)
        return [v + self.lag for v in self.joints]

    def send_joints(self, joints):
        self.sent.append(list(joints))
        self.joints = list(joints)
        self.events.append(("send", list(joints)))
        return list(joints)

    def send_gripper(self, angle, effort):
        self.gripper_cmds.append((angle, effort))
        self.width = min(70.0, self.width + 25.0)
        self.events.append(("grip", angle))

    def hold_joint_position(self, limits=JOINT_LIMITS):
        return list(self.joints)


class FastMonitor(arm_recover.RampMonitor):
    def __init__(self, tolerance=3.0, grace=0.0):
        super().__init__(tolerance, grace)


class PlanTests(unittest.TestCase):
    def test_raise_phase_precedes_wrist_phase(self):
        phases = arm_recover.plan_phases(COLLAPSED, TEST_POSE, 6.0)
        self.assertEqual([p["name"] for p in phases], ["raise", "wrist"])
        self.assertEqual(phases[0]["axes"], (0, 1, 2))
        self.assertEqual(phases[1]["axes"], (3, 4, 5))
        self.assertAlmostEqual(phases[0]["delta"], 42.875, places=3)
        self.assertAlmostEqual(phases[0]["seconds"], 7.15, places=2)
        self.assertAlmostEqual(phases[1]["delta"], 30.829, places=3)
        self.assertAlmostEqual(phases[1]["seconds"], 5.14, places=2)

    def test_phase_is_skipped_when_axis_group_already_matches(self):
        phases = arm_recover.plan_phases([0, 40, -30, 33.0, 0, 0], TEST_POSE, 6.0)
        self.assertEqual([p["name"] for p in phases], ["wrist"])

    def test_rate_and_minimum_duration_are_validated(self):
        for rate in (0.0, 0.4, 15.1, math.nan):
            with self.assertRaises(ValueError):
                arm_recover.plan_phases(COLLAPSED, TEST_POSE, rate)
        with self.assertRaises(ValueError):
            arm_recover.plan_phases(COLLAPSED, TEST_POSE, 6.0, min_seconds=-1)

    def test_clamp_only_touches_out_of_range_axes(self):
        self.assertEqual(arm_recover.clamp(COLLAPSED, JOINT_LIMITS), HELD)

    def test_ramp_step_is_bounded_and_stops_exactly_on_target(self):
        goal = list(TEST_POSE)
        near = [0.0, 39.95, -30.0, 2.85, 0.0, 2.6]
        stepped = arm_recover.ramp_step(near, goal, (0, 1, 2), 0.02)
        self.assertTrue(arm_recover.at_goal(stepped, goal, (0, 1, 2)))
        self.assertEqual(stepped[1], 40.0)
        far = arm_recover.ramp_step(COLLAPSED, goal, (0, 1, 2), 0.12)
        self.assertAlmostEqual(far[0] - COLLAPSED[0], 0.12, places=9)
        self.assertEqual(far[3:], COLLAPSED[3:])


class MonitorTests(unittest.TestCase):
    def test_transient_deviation_is_tolerated_but_sustained_one_is_not(self):
        monitor = arm_recover.RampMonitor(tolerance=3.0, grace=0.15)
        setpoint = [0, 40, -30, 0, 0, 0]
        monitor.check(10.0, setpoint, [0, 40, -30, 0, 0, 0])
        monitor.check(10.1, setpoint, [0, 44, -30, 0, 0, 0])
        monitor.check(10.2, setpoint, [0, 40, -30, 0, 0, 0])
        monitor.check(10.3, setpoint, [0, 44, -30, 0, 0, 0])
        with self.assertRaises(arm_recover.RecoveryError):
            monitor.check(10.5, setpoint, [0, 44, -30, 0, 0, 0])

    def test_monitor_rejects_invalid_setup(self):
        for tolerance, grace in ((0, 0.1), (11, 0.1), (3, -1)):
            with self.assertRaises(ValueError):
                arm_recover.RampMonitor(tolerance=tolerance, grace=grace)


class RecoverTests(unittest.TestCase):
    def setUp(self):
        for name, value in (("SEND_HZ", 1000.0),):
            patcher = mock.patch.object(arm_recover, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(arm_recover, "RampMonitor", FastMonitor)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_lifts_before_it_rotates_the_wrist_and_opens_the_gripper(self):
        arm = FakeArm(COLLAPSED)
        joints = arm_recover.recover(arm, TEST_POSE, rate=15.0, log=lambda *a: None,
                                     settle=0, gripper=(70000, 1200, 2.5))
        self.assertEqual([round(v, 6) for v in joints], TEST_POSE)
        self.assertEqual(arm.holds, [HELD])
        first_wrist_send = next(i for i, (kind, cmd) in enumerate(arm.events)
                                if kind == "send" and cmd[3:] != HELD[3:])
        first_grip = next(i for i, (kind, _) in enumerate(arm.events) if kind == "grip")
        self.assertLess(first_grip, first_wrist_send)
        wrist_sends = [cmd for kind, cmd in arm.events
                       if kind == "send" and cmd[3:] != HELD[3:]]
        self.assertTrue(wrist_sends)
        self.assertTrue(all(cmd[:3] == TEST_POSE[:3] for cmd in wrist_sends))
        self.assertEqual(arm.gripper_cmds[0], (70000, 1200))
        self.assertGreaterEqual(arm.width, 67.5)

    def test_raise_phase_never_touches_the_wrist_axes(self):
        arm = FakeArm(COLLAPSED)
        arm_recover.recover(arm, TEST_POSE, rate=15.0, log=lambda *a: None,
                            settle=0, gripper=None)
        raise_sends = [cmd for kind, cmd in arm.events
                       if kind == "send" and cmd[:3] != TEST_POSE[:3]]
        self.assertTrue(raise_sends)
        self.assertTrue(all(cmd[3:] == HELD[3:] for cmd in raise_sends))

    def test_aborts_when_a_joint_stops_following(self):
        arm = FakeArm(COLLAPSED)
        original = FakeArm.hold_pose

        def hold_then_stick(self, hold, **kwargs):
            result = original(self, hold, **kwargs)
            self.lag = 6.0
            return result

        with mock.patch.object(FakeArm, "hold_pose", hold_then_stick):
            with self.assertRaises(arm_recover.RecoveryError):
                arm_recover.recover(arm, TEST_POSE, rate=15.0, log=lambda *a: None,
                                    settle=0, gripper=None)
        self.assertLessEqual(len(arm.sent), 2)

    def test_skipped_when_already_at_the_test_pose(self):
        arm = FakeArm([0.5, 39.0, -29.5, 2.9, 0.2, 2.7])
        joints = arm_recover.recover(arm, TEST_POSE, rate=6.0, log=lambda *a: None,
                                     settle=0, gripper=(70000, 1200, 2.5))
        self.assertEqual(joints, arm.read_joints())
        self.assertEqual(arm.sent, [])
        self.assertEqual(arm.holds, [])
        self.assertEqual(arm.gripper_cmds, [])

    def test_refuses_a_teaching_mode_arm(self):
        arm = FakeArm(COLLAPSED)
        arm.mode = 0x02
        with self.assertRaises(arm_recover.RecoveryError):
            arm_recover.recover(arm, TEST_POSE, rate=6.0, log=lambda *a: None, settle=0)
        self.assertEqual(arm.sent, [])

    def test_refuses_a_measured_pose_outside_the_recovery_envelope(self):
        arm = FakeArm([4.09, -20.0, 2.776, 33.679, -9.217, -12.045])
        with self.assertRaises(ValueError):
            arm_recover.recover(arm, TEST_POSE, rate=6.0, log=lambda *a: None, settle=0)
        self.assertEqual(arm.sent, [])

    def test_hold_pose_uses_the_recovery_envelope(self):
        arm = FakeArm(COLLAPSED)
        arm_recover.recover(arm, TEST_POSE, rate=15.0, log=lambda *a: None,
                            settle=0, gripper=None)
        self.assertTrue(arm.enabled)
        self.assertEqual(arm.mode, 0x01)


class GripperTests(unittest.TestCase):
    def test_opens_until_the_reported_width_is_reached(self):
        arm = FakeArm(COLLAPSED)
        width = arm_recover.open_gripper(arm, 70000, 1200, 2.5, log=lambda *a: None)
        self.assertEqual(width, 70.0)

    def test_gripper_that_cannot_open_stops_recovery(self):
        arm = FakeArm(COLLAPSED)
        clock = FakeClock()
        with mock.patch.object(arm_recover, "gripper_feedback", lambda a: (3.4, 0.0, 0x00)):
            with mock.patch.object(arm_recover, "time", clock):
                with self.assertRaises(arm_recover.RecoveryError):
                    arm_recover.open_gripper(arm, 70000, 1200, 2.5, log=lambda *a: None)
        self.assertGreater(clock.now, 2.0)

    def test_driver_fault_during_open_stops_recovery(self):
        arm = FakeArm(COLLAPSED)
        with mock.patch.object(arm_recover, "gripper_feedback", lambda a: (3.4, 0.0, 0x02)):
            with self.assertRaises(arm_recover.RecoveryError):
                arm_recover.open_gripper(arm, 70000, 1200, 2.5, log=lambda *a: None)

    def test_dry_run_opens_without_feedback(self):
        arm = FakeArm(COLLAPSED, dry_run=True)
        width = arm_recover.open_gripper(arm, 70000, 1200, 2.5, log=lambda *a: None)
        self.assertEqual(width, 70.0)
        self.assertEqual(arm.gripper_cmds, [(70000, 1200)])


class ArgumentTests(unittest.TestCase):
    def test_rejects_out_of_spec_rate_speed_and_timeout(self):
        for argv in (["--rate", "0.4"], ["--rate", "16"], ["--speed", "0"],
                     ["--speed", "31"], ["--timeout", "0"], ["--settle", "6"]):
            with self.assertRaises(SystemExit):
                arm_recover.parse_args(argv)

    def test_target_uses_the_program_start_pose_and_stays_in_range(self):
        args = arm_recover.parse_args(["--start-j1", "2", "--start-j2", "40",
                                       "--start-j3", "-30"])
        target = arm_recover.recovery_target(args)
        self.assertEqual(target[:3], [2.0, 40.0, -30.0])
        self.assertTrue(all(low <= v <= high
                            for v, (low, high) in zip(target, JOINT_LIMITS)))
        with self.assertRaises(ValueError):
            arm_recover.recovery_target(arm_recover.parse_args(["--start-j2", "-5"]))

    def test_recovery_envelope_contains_the_rested_pose(self):
        for v, (low, high) in zip(COLLAPSED, RECOVERY_LIMITS):
            self.assertTrue(low <= v <= high)


if __name__ == "__main__":
    unittest.main()
