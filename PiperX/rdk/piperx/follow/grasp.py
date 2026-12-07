"""Verify a commanded grip using PiPER gripper position and torque feedback."""

import math
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class GripperFeedback:
    stamp: float
    width_mm: float
    effort_nm: float
    status: int

    @property
    def enabled(self):
        return bool(self.status & 0x40)

    @property
    def faults(self):
        return self.status & 0x3F


class GraspController:
    # The CAN reader is shared with MediaPipe inference; widen the windows so a
    # scheduling burst is not reported as a lost or stale gripper.
    FEEDBACK_AGE = 0.8
    COMMAND_INTERVAL = 0.05
    ACTION_TIMEOUT = 2.0
    STABLE_TIME = 0.20
    STABLE_WIDTH_MM = 0.75
    OPEN_TOLERANCE_MM = 2.5
    HOLD_LOSS_GRACE = 0.5

    def __init__(self, arm, open_angle=70000, close_angle=0, effort=1200,
                 min_gap_mm=6.0, min_effort_nm=0.25):
        if not 0 <= close_angle < open_angle <= 150000:
            raise ValueError("Require 0 <= close angle < open angle <= 150000")
        if not 0 < effort <= 5000:
            raise ValueError("Gripper effort must be in 1..5000")
        if not 0 < min_gap_mm < (open_angle - close_angle) / 1000:
            raise ValueError("Minimum grip gap must fit within the commanded stroke")
        if not 0 < min_effort_nm <= effort / 1000:
            raise ValueError("Minimum grip torque must be positive and at most the commanded effort")
        self.arm = arm
        self.open_angle = open_angle
        self.close_angle = close_angle
        self.effort = effort
        self.min_gap_mm = min_gap_mm
        self.min_effort_nm = min_effort_nm
        self.state = "idle"
        self.detail = "waiting for a gripper command"

    def start(self, opening: bool, now: float):
        self.state = "opening" if opening else "closing"
        self.detail = f"{self.state} (simulated)" if self.arm is None else f"{self.state}: waiting for feedback"
        self._started = now
        self._last_stamp = None
        self._last_sample_at = now
        self._last_command = None
        self._start_width = None
        self._candidate = None
        self._hold_loss_since = None

    def update(self, now: float):
        if self.state not in ("opening", "closing"):
            return None

        opening = self.state == "opening"
        if self.arm is None:
            if now - self._started >= self.STABLE_TIME:
                result = "open" if opening else "held"
                return self._finish(result, f"{result} (simulated)")
            return None

        if now - self._started >= self.ACTION_TIMEOUT:
            return self._finish("fault", f"{self.state} timed out: {self.detail}")

        feedback = self._feedback()
        if feedback is None:
            self._candidate = None
            return None
        if feedback.faults:
            return self._finish("fault", f"gripper driver fault 0x{feedback.faults:02x}")
        if not opening and not feedback.enabled:
            return self._finish("fault", "gripper driver disabled during close")
        if feedback.stamp == self._last_stamp:
            self.detail = "waiting for a new gripper feedback frame"
            return None
        if self._last_stamp is not None and (
                feedback.stamp < self._last_stamp or now - self._last_sample_at > self.FEEDBACK_AGE):
            self._candidate = None
        self._last_stamp = feedback.stamp
        self._last_sample_at = now
        self.detail = self._describe(feedback)

        if self._last_command is not None:
            candidate = self._classify(feedback, opening)
            if self._stable(candidate, feedback.width_mm, now):
                return self._finish(candidate, self.detail)
            if now - self._last_command < self.COMMAND_INTERVAL:
                return None
        elif not opening:
            self._start_width = feedback.width_mm
            if self._start_width < self.close_angle / 1000 + self.min_gap_mm + self.STABLE_WIDTH_MM:
                return self._finish("fault", f"insufficient initial gripper opening: {self.detail}")

        try:
            angle = self.open_angle if opening else self.close_angle
            self.arm.send_gripper(angle, self.effort)
        except Exception as exc:
            return self._finish("fault", f"gripper command failed: {exc}")
        self._last_command = now
        return None

    def check_held(self, now: float) -> bool:
        if self.state != "held":
            return False
        if self.arm is None:
            return True
        feedback = self._feedback()
        if feedback is not None:
            self.detail = self._describe(feedback)
            if feedback.faults or not feedback.enabled:
                self._finish("fault", f"grip driver fault or disabled: {self.detail}")
                return False
            if feedback.stamp != self._last_stamp:
                self._last_stamp = feedback.stamp
                self._last_sample_at = now
            if now - self._last_sample_at <= self.FEEDBACK_AGE and self._classify(feedback, False) == "held":
                self._hold_loss_since = None
                return True
        if self._hold_loss_since is None:
            self._hold_loss_since = now
        if (now - self._last_sample_at <= self.FEEDBACK_AGE
                and now - self._hold_loss_since < self.HOLD_LOSS_GRACE):
            return True
        self._finish("fault", f"grip feedback lost: {self.detail}")
        return False

    def _feedback(self):
        try:
            msg = self.arm.p.GetArmGripperMsgs()
            stamp = msg.time_stamp
            state = msg.gripper_state
            feedback = GripperFeedback(stamp, state.grippers_angle / 1000,
                                       state.grippers_effort / 1000, state.status_code)
            if stamp != msg.time_stamp:
                self.detail = "gripper feedback changed during read"
                return None
            # SocketCAN timestamps use the board's realtime clock, even without an RTC.
            if not stamp > 0 or not -0.02 <= time.time() - stamp <= self.FEEDBACK_AGE:
                self.detail = "missing or stale gripper feedback"
                return None
            if (not -2 <= feedback.width_mm <= 150 or not math.isfinite(feedback.effort_nm)
                    or not isinstance(feedback.status, int) or not 0 <= feedback.status <= 0xFF):
                self.detail = "invalid gripper feedback"
                return None
            return feedback
        except (AttributeError, TypeError, ValueError, RuntimeError, OSError) as exc:
            self.detail = f"gripper feedback unavailable: {exc}"
            return None

    @staticmethod
    def _describe(feedback):
        return (f"gap={feedback.width_mm:.2f}mm torque={feedback.effort_nm:+.3f}Nm "
                f"status=0x{feedback.status:02x}")

    def _classify(self, feedback, opening):
        if not feedback.enabled or feedback.faults:
            return None
        if opening:
            if abs(feedback.width_mm - self.open_angle / 1000) <= self.OPEN_TOLERANCE_MM:
                return "open"
            return None

        gap = feedback.width_mm - self.close_angle / 1000
        if abs(gap) <= min(2.0, self.min_gap_mm / 2):
            return "empty"
        if (gap >= self.min_gap_mm and feedback.width_mm <= self._start_width - self.STABLE_WIDTH_MM
                and abs(feedback.effort_nm) >= self.min_effort_nm):
            return "held"
        return None

    def _stable(self, candidate, width_mm, now):
        if candidate is None:
            self._candidate = None
            return False
        if candidate != self._candidate or abs(width_mm - self._stable_width) > self.STABLE_WIDTH_MM:
            self._candidate = candidate
            self._stable_width = width_mm
            self._stable_since = now
            self._stable_samples = 1
            return False
        self._stable_samples += 1
        return self._stable_samples >= 3 and now - self._stable_since >= self.STABLE_TIME

    def _finish(self, result, detail):
        self.state = result
        self.detail = detail
        return result
