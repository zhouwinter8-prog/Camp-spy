"""Regression checks for grasp-to-follow transitions and stale vision input."""

import unittest

from follow_sequence import FollowSequence, GestureStability, NeutralPose, PoseWindow
from run_dog import MotionInput, parse_args, wrist_gesture


class FakeGrasp:
    def __init__(self):
        self.state = "idle"
        self.detail = "fixture"
        self.completed = None
        self.contact = True
        self.commands = []

    def start(self, opening, now):
        self.state = "opening" if opening else "closing"
        self.commands.append(opening)

    def update(self, now):
        if self.completed:
            self.state, self.completed = self.completed, None
            return self.state
        return None

    def check_held(self, now):
        return self.contact


class FollowSequenceTests(unittest.TestCase):
    def setUp(self):
        self.gripper = FakeGrasp()
        self.sequence = FollowSequence(self.gripper, True, True, report=lambda *a, **kw: None)
        self.sequence.ready(0)
        self.gripper.completed = "open"
        self.sequence.update(0.5, True)
        self.assertEqual(self.sequence.phase, "wait_grab")

    def test_follow_requires_contact_delay_and_fresh_pose(self):
        self.sequence.gesture("fist", 1)
        self.assertEqual(self.sequence.phase, "closing")
        self.sequence.update(10, True)
        self.assertEqual(self.sequence.phase, "closing")
        self.gripper.completed = "held"
        self.sequence.update(11, True)
        self.assertEqual(self.sequence.phase, "arming")
        self.sequence.update(12, True)
        self.assertEqual(self.sequence.phase, "arming")
        self.sequence.update(13, False)
        self.assertEqual(self.sequence.phase, "arming")
        self.sequence.update(13, True)
        self.assertEqual(self.sequence.phase, "follow")
        self.sequence.gesture("open", 13)
        self.assertEqual(self.sequence.phase, "follow")
        self.sequence.gesture("clear", 14)
        self.sequence.gesture("open", 15)
        self.assertEqual(self.sequence.phase, "opening")
        self.gripper.completed = "open"
        self.sequence.update(15.5, False)
        self.assertEqual(self.sequence.phase, "wait_grab")
        self.assertEqual(self.gripper.commands, [True, False, True])

    def test_empty_grip_reopens_and_requires_new_hand_entry(self):
        self.sequence.gesture("fist", 1)
        self.gripper.completed = "empty"
        self.sequence.update(1.5, True)
        self.assertEqual(self.sequence.phase, "opening")
        self.gripper.completed = "open"
        self.sequence.update(2, True)
        self.sequence.gesture("fist", 2.1)
        self.assertEqual(self.sequence.phase, "wait_grab")
        self.sequence.gesture("clear", 3)
        self.sequence.gesture("fist", 4)
        self.assertEqual(self.sequence.phase, "closing")

    def test_grip_loss_holds_without_opening(self):
        self.sequence.gesture("fist", 1)
        self.gripper.completed = "held"
        self.sequence.update(2, True)
        self.sequence.update(4, True)
        self.gripper.contact = False
        self.sequence.update(4.1, True)
        self.assertEqual(self.sequence.phase, "fault")
        self.sequence.gesture("clear", 5)
        self.sequence.gesture("open", 6)
        self.assertEqual(self.gripper.commands, [True, False])


class VisionGateTests(unittest.TestCase):
    def test_duplicate_and_stale_hand_frames_do_not_trigger(self):
        stability = GestureStability(4)
        for t in (1.0, 1.05, 1.1, 1.1, 1.09, 2.0, 2.05, 2.1):
            self.assertIsNone(stability.accept("fist", t))
        self.assertEqual(stability.accept("fist", 2.15), "fist")

    def test_bad_pose_clears_target_and_requires_three_fresh_frames(self):
        samples = PoseWindow()
        measurement = {"ok": True, "lift": -0.5, "side": 0.1}
        for t in (1.0, 1.1, 1.2):
            samples.accept(measurement, t, t)
        self.assertEqual(samples.target(1.3), (-0.5, 0.1))
        self.assertIsNone(samples.target(1.7))
        samples.accept(None, 1.71, 1.71)
        for t in (1.8, 1.9):
            samples.accept(measurement, t, t)
        self.assertIsNone(samples.target(1.9))

    def test_neutral_requires_unique_consecutive_samples(self):
        neutral = NeutralPose()
        measurement = {"ok": True, "lift": -0.96, "side": 0.06}
        for _ in range(30):
            neutral.accept(measurement, 1.0)
        self.assertIsNone(neutral.value)
        for i in range(1, 20):
            neutral.accept(measurement, 1 + i * 0.05)
        self.assertEqual(neutral.value, (-0.96, 0.06))

    def test_missing_depth_blocks_gesture(self):
        landmarks = [[(0.4 if i % 2 else 0.6, 0.4 if i % 3 else 0.6) for i in range(21)]]
        args = parse_args([])
        state, _ = wrist_gesture(landmarks, (360, 640, 3), lambda *a: None, args)
        self.assertEqual(state, "blocked")
        state, _ = wrist_gesture(landmarks, (360, 640, 3), lambda *a: 1700, args)
        self.assertEqual(state, "clear")

    def test_first_target_is_limited_and_lift_only_above_start(self):
        args = parse_args([])
        home = [0, 40, -30, 2.85, 0, 2.6]
        motion = MotionInput(args, home, (-0.9, 0.0))
        first = motion.target((0.2, 0.5), 1, home[:3])
        self.assertLessEqual(first[0], 2.4 + 1e-8)
        self.assertEqual(first[1], 40)
        self.assertGreaterEqual(first[2], -33.2)
        self.assertIsNone(motion.target((0.2, 0.5), 1, home[:3]))
        motion.reset()
        self.assertEqual(motion.target((-1.0, 0.0), 2, home[:3])[2], -30)


if __name__ == "__main__":
    unittest.main()
