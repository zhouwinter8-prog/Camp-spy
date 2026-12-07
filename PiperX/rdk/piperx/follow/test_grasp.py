import unittest
from types import SimpleNamespace
from unittest.mock import patch

from grasp import GraspController


class FakeArm:
    def __init__(self):
        self.commands = []
        self.feedback = SimpleNamespace(time_stamp=0)
        self.p = SimpleNamespace(GetArmGripperMsgs=lambda: self.feedback)

    def send_gripper(self, angle, effort):
        self.commands.append((angle, effort))


class GraspControllerTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.wall = 946685000.0  # The board can boot with a wall clock in 2000.
        clock = patch("grasp.time.time", side_effect=lambda: self.wall)
        clock.start()
        self.addCleanup(clock.stop)
        self.arm = FakeArm()
        self.grip = GraspController(self.arm)

    def frame(self, width, torque=0.0, status=0x40, *, step=0.06):
        self.now += step
        self.wall += step
        self.arm.feedback = SimpleNamespace(
            time_stamp=self.wall,
            gripper_state=SimpleNamespace(grippers_angle=round(width * 1000),
                                          grippers_effort=round(torque * 1000),
                                          status_code=status),
        )
        return self.grip.update(self.now)

    def close_from_open(self):
        self.grip.start(False, self.now)
        self.assertIsNone(self.frame(70))
        self.assertEqual(self.arm.commands, [(0, 1200)])

    def test_open_waits_for_enabled_feedback_at_target(self):
        self.grip.start(True, self.now)
        self.assertIsNone(self.frame(3.4, status=0))
        self.assertEqual(self.arm.commands, [(70000, 1200)])
        for _ in range(6):
            self.assertIsNone(self.frame(70, status=0))
        for _ in range(4):
            self.assertIsNone(self.frame(69))
        self.assertEqual(self.frame(69), "open")
        sent = len(self.arm.commands)
        self.assertIsNone(self.frame(69))
        self.assertEqual(len(self.arm.commands), sent)

    def test_held_requires_position_and_load_and_freezes_after_loss(self):
        self.close_from_open()
        for _ in range(5):
            self.assertIsNone(self.frame(25, torque=-0.1))
        for _ in range(4):
            self.assertIsNone(self.frame(21, torque=-0.6))
        self.assertEqual(self.frame(21, torque=-0.6), "held")
        self.assertTrue(self.grip.check_held(self.now))
        sent = len(self.arm.commands)
        self.assertIsNone(self.frame(2, torque=-0.8))
        self.assertTrue(self.grip.check_held(self.now))
        self.assertIsNone(self.frame(21, torque=-0.6))
        self.assertTrue(self.grip.check_held(self.now))
        self.assertIsNone(self.frame(2, torque=-0.8))
        self.assertTrue(self.grip.check_held(self.now))
        self.assertIsNone(self.frame(2, torque=-0.8, step=self.grip.HOLD_LOSS_GRACE + 0.06))
        self.assertFalse(self.grip.check_held(self.now))
        self.assertEqual(self.grip.state, "fault")
        self.assertEqual(len(self.arm.commands), sent)

    def test_disabled_driver_during_hold_faults_immediately(self):
        self.close_from_open()
        for _ in range(4):
            self.assertIsNone(self.frame(21, torque=-0.6))
        self.assertEqual(self.frame(21, torque=-0.6), "held")
        self.assertIsNone(self.frame(21, torque=-0.6, status=0))
        self.assertFalse(self.grip.check_held(self.now))

    def test_stale_hold_feedback_expires_without_starting_a_new_grace_period(self):
        self.close_from_open()
        for _ in range(4):
            self.assertIsNone(self.frame(21, torque=-0.6))
        self.assertEqual(self.frame(21, torque=-0.6), "held")
        self.assertFalse(self.grip.check_held(self.now + self.grip.FEEDBACK_AGE + 0.01))

    def test_loaded_end_stop_is_empty(self):
        self.close_from_open()
        for _ in range(4):
            self.assertIsNone(self.frame(1, torque=-1.1))
        self.assertEqual(self.frame(1, torque=-1.1), "empty")

    def test_ambiguous_feedback_times_out_without_opening(self):
        self.close_from_open()
        for _ in range(30):
            self.assertIsNone(self.frame(3.4, torque=-0.5))
        self.assertEqual(self.frame(3.4, torque=-0.5, step=0.2), "fault")
        self.assertIn("timed out", self.grip.detail)
        self.assertTrue(all(angle == 0 for angle, _ in self.arm.commands))

    def test_duplicate_frame_does_not_confirm_contact(self):
        self.close_from_open()
        self.assertIsNone(self.frame(20, torque=-0.5))
        sent = len(self.arm.commands)
        for _ in range(5):
            self.now += 0.05
            self.wall += 0.05
            self.assertIsNone(self.grip.update(self.now))
        self.assertEqual(len(self.arm.commands), sent)
        self.assertIsNone(self.frame(20, torque=-0.5))

    def test_stale_feedback_prevents_first_command(self):
        self.frame(70)
        self.wall += 3
        self.grip.start(False, self.now)
        self.assertIsNone(self.grip.update(self.now))
        self.assertEqual(self.arm.commands, [])
        self.assertEqual(self.grip.update(self.now + 2.1), "fault")

    def test_open_position_with_torque_does_not_indicate_contact(self):
        self.close_from_open()
        for _ in range(5):
            self.assertIsNone(self.frame(70, torque=-0.6))
        self.assertEqual(self.grip.state, "closing")

    def test_driver_fault_stops_gripper_commands(self):
        self.close_from_open()
        self.assertEqual(self.frame(20, torque=-0.8, status=0x44), "fault")
        self.assertEqual(self.arm.commands, [(0, 1200)])

    def test_arm_none_simulates_open_and_held(self):
        self.grip = GraspController(None)
        self.grip.start(True, self.now)
        self.assertEqual(self.grip.update(self.now + 0.3), "open")
        self.grip.start(False, self.now + 1.0)
        self.assertEqual(self.grip.update(self.now + 1.3), "held")
        self.assertTrue(self.grip.check_held(self.now + 1.4))


if __name__ == "__main__":
    unittest.main()
