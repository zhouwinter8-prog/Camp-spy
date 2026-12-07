"""State transitions shared by live operation and offline tests."""

from collections import deque
from statistics import median


class GestureStability:
    def __init__(self, count):
        self.count = count
        self.last_frame = None
        self.gesture = None
        self.frames = 0

    def reset(self):
        self.last_frame = None
        self.gesture = None
        self.frames = 0

    def accept(self, gesture, captured_at):
        if self.last_frame is not None and captured_at <= self.last_frame:
            return None
        if (gesture != self.gesture or self.last_frame is None
                or captured_at - self.last_frame > 0.30):
            self.frames = 0
        self.last_frame = captured_at
        self.gesture = gesture
        self.frames += 1
        return gesture if self.frames >= self.count else None


class FollowSequence:
    """The gripper owns contact detection. Only verified contact arms following."""

    def __init__(self, grasp, follow, auto_sequence, report=print):
        self.grasp = grasp
        self.follow = follow
        self.auto_sequence = auto_sequence and grasp is not None and follow
        self.report = report
        self.phase = "preflight"
        self.follow_at = None
        self.release_ready = False
        self.retry_ready = True
        self.fault = None

    def change(self, phase):
        if phase != self.phase:
            self.phase = phase
            self.report(f"[seq] {phase}", flush=True)

    def ready(self, now):
        if self.grasp:
            self.grasp.start(True, now)
            self.change("opening")
        else:
            self.change("follow" if self.follow else "idle")

    def gesture(self, gesture, now):
        if not self.grasp or self.fault:
            return
        if gesture == "clear":
            self.retry_ready = True
            if self.phase in ("arming", "follow", "held"):
                self.release_ready = True
        elif (gesture == "fist" and self.retry_ready
              and self.phase in ("wait_grab", "follow") and self.grasp.state == "open"):
            self.retry_ready = False
            self.release_ready = False
            self.grasp.start(False, now)
            self.change("closing")
        elif (gesture == "open" and self.release_ready and self.phase in ("follow", "held")
              and self.grasp.state == "held"):
            self.release_ready = False
            self.grasp.start(True, now)
            self.change("opening")

    def fail(self, reason):
        if self.fault is None:
            self.fault = str(reason)
            self.report(f"[fault] {self.fault}", flush=True)
            self.change("fault")

    def update(self, now, pose_ready):
        if self.fault or self.phase == "preflight":
            return
        if self.grasp:
            result = self.grasp.update(now)
            if result == "fault":
                self.fail(self.grasp.detail)
                return
            if result == "open":
                self.change("wait_grab" if self.auto_sequence or not self.follow else "follow")
            elif result == "empty":
                self.report("[grip] empty; reopen and wait for a new gesture", flush=True)
                self.grasp.start(True, now)
                self.change("opening")
            elif result == "held":
                self.report(f"[grip] held: {self.grasp.detail}", flush=True)
                if self.auto_sequence:
                    self.follow_at = now + 1.2
                    self.change("arming")
                else:
                    self.change("follow" if self.follow else "held")
            if self.grasp.state == "held" and not self.grasp.check_held(now):
                self.fail(self.grasp.detail)
                return
        if self.phase == "arming" and now >= self.follow_at and pose_ready:
            self.change("follow")

    def accepts_pose(self, now):
        return self.phase == "follow" or (
            self.phase == "arming" and now >= self.follow_at
        )


class PoseWindow:
    """Keep only fresh, consecutive pose measurements for motion."""

    def __init__(self, max_age=0.45, frames=5):
        if frames < 3:
            raise ValueError("姿态窗口至少 3 帧")
        if not 0.1 <= max_age <= 2.0:
            raise ValueError("姿态有效期应在 0.1 至 2.0 秒之间")
        self.max_age = max_age
        self.samples = deque(maxlen=frames)

    def clear(self):
        self.samples.clear()

    def accept(self, measurement, captured_at, now):
        if not measurement or not measurement.get("ok") or now - captured_at > self.max_age:
            self.clear()
            return
        if self.samples and captured_at <= self.samples[-1][0]:
            return
        if self.samples and captured_at - self.samples[-1][0] > self.max_age:
            self.clear()
        self.samples.append((captured_at, measurement["lift"], measurement["side"]))

    def target(self, now):
        if len(self.samples) < 3 or now - self.samples[-1][0] > self.max_age:
            return None
        return median(row[1] for row in self.samples), median(row[2] for row in self.samples)


class NeutralPose:
    def __init__(self):
        self.samples = deque(maxlen=20)
        self.value = None

    def accept(self, measurement, captured_at):
        if self.value is not None:
            return
        if self.samples and captured_at <= self.samples[-1][0]:
            return
        if not measurement or not measurement.get("ok"):
            self.samples.clear()
            return
        if self.samples and captured_at - self.samples[-1][0] > 0.45:
            self.samples.clear()
        self.samples.append((captured_at, measurement["lift"], measurement["side"]))
        if len(self.samples) == self.samples.maxlen:
            lifts = [row[1] for row in self.samples]
            sides = [row[2] for row in self.samples]
            if max(lifts) - min(lifts) <= 0.22 and max(sides) - min(sides) <= 0.22:
                self.value = median(lifts), median(sides)
