"""Piper 机械臂控制封装：切模式、使能、关节目标下发、速率限制、急停。"""
import math
import time

D2R = math.pi / 180.0


class PiperArm:
    def __init__(self, can="can1", speed_rate=10, dry_run=False,
                 installation_pos=0x01, log=print):
        self.can = can
        self.speed_rate = speed_rate
        self.dry_run = dry_run
        self.installation_pos = installation_pos
        self.move_mode = 0x01        # 0x01=MOVE_J 关节；0x02=MOVE_L 直线（笛卡尔）
        self.log = log
        self.p = None
        self.connected = False
        self.enabled = False
        self.last_cmd = None
        self.mode = "idle"

    # ------------------------------------------------------------------
    def connect(self):
        if self.dry_run:
            self.connected = True
            self.mode = "dry"
            self.log("[arm] dry-run：不连总线")
            return True
        from piper_sdk import C_PiperInterface_V2

        # EDU 的外设 CAN 是 vcan 桥接（can-edu）：operstate 永远是 unknown，
        # 且必须 local_loopback=True 桥接进程才能收到我们的帧。
        # 所以这里一律跳过 SDK 的"接口是否 UP / 波特率"看门检查。
        try:
            self.p = C_PiperInterface_V2.get_instance(can_name=self.can, judge_flag=False)
            self.log(f"[arm] {self.can} 用 judge_flag=False 打开（vcan 桥接兼容）")
        except Exception as e:
            self.log(f"[arm] judge_flag=False 失败（{e}），退回默认初始化")
            self.p = C_PiperInterface_V2(self.can)
        self.p.ConnectPort()
        time.sleep(1.0)
        self.connected = True
        self.mode = "connected"
        self.log(f"[arm] 已连接 {self.can}")
        return True

    def firmware(self):
        if self.dry_run:
            return "dry-run"
        try:
            return self.p.GetPiperFirmwareVersion()
        except Exception:
            return "?"

    def enable_status(self):
        if self.dry_run:
            return [True] * 6
        return self.p.GetArmEnableStatus()

    def read_joints(self):
        """返回当前关节角（度）。"""
        if self.dry_run:
            return list(self.last_cmd or [0, 60, -60, 0, 0, 0])
        j = self.p.GetArmJointMsgs().joint_state
        return [j.joint_1 / 1000.0, j.joint_2 / 1000.0, j.joint_3 / 1000.0,
                j.joint_4 / 1000.0, j.joint_5 / 1000.0, j.joint_6 / 1000.0]

    def ctrl_mode(self):
        if self.dry_run:
            return 0x01
        st = self.p.GetArmStatus().arm_status
        return int(getattr(st, "_ctrl_mode").value) if hasattr(getattr(st, "_ctrl_mode"), "value") else int(st.ctrl_mode)

    # ------------------------------------------------------------------
    def enter_can_control(self, timeout=5.0):
        """切到 CAN 指令控制模式并等回读确认。"""
        if self.dry_run:
            self.mode = "can_ctrl"
            return True
        self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=0x01,
                            move_spd_rate_ctrl=self.speed_rate,
                            is_mit_mode=0x00, residence_time=0,
                            installation_pos=self.installation_pos)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.ctrl_mode() == 0x01:
                self.mode = "can_ctrl"
                self.log(f"[arm] 已进入 CAN 控制模式（{(time.time()-t0)*1000:.0f} ms）")
                return True
            time.sleep(0.1)
        self.log("[arm] ⚠️ 切 CAN 控制模式超时，当前模式=%s" % self.ctrl_mode())
        return False

    def enable(self, timeout=5.0, retries=3):
        if self.dry_run:
            self.enabled = True
            return True
        for attempt in range(1, retries + 1):
            self.p.EnablePiper()
            t0 = time.time()
            while time.time() - t0 < timeout:
                st = self.enable_status()
                if all(st):
                    self.enabled = True
                    self.log(f"[arm] 六轴已使能（第 {attempt} 次）")
                    self.resend_mode()
                    self.log("[arm] 已重发 MotionCtrl_2（使能后必须）")
                    return True
                time.sleep(0.1)
            st = self.enable_status()
            self.log(f"[arm] 使能第 {attempt} 次失败: {st}，重试")
            try:
                self.p.DisablePiper()
            except Exception:
                pass
            time.sleep(0.4)
        self.log(f"[arm] ⚠️ 使能最终失败: {self.enable_status()}")
        return False

    def resend_mode(self):
        if self.dry_run:
            return
        self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=self.move_mode,
                            move_spd_rate_ctrl=self.speed_rate,
                            is_mit_mode=0x00, residence_time=0,
                            installation_pos=self.installation_pos)

    # ---------------- 笛卡尔（末端位姿）控制 ----------------
    def enter_cartesian(self, move_mode=0x00, timeout=6.0):
        """进入笛卡尔模式（自包含：待机 -> 使能 -> 切模式 -> 再使能 -> 重发）。

        ⚠️ 实测必须按这个顺序，少一步 EndPoseCtrl 就会被静默忽略：
           先 EnablePiper（此时还在待机），再 MotionCtrl_2 切模式，
           再 EnablePiper 一次，再补一帧 MotionCtrl_2。
        """
        if self.dry_run:
            self.mode = "cart"
            return True

        # 如果已经使能且处于 CAN 模式，就只补发模式帧——绝不能走 standby/disable，
        # 否则电机会失能、机械臂直接砸下来。
        if all(self.enable_status()) and self.ctrl_mode() == 0x01:
            self.move_mode = move_mode
            self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=move_mode,
                                move_spd_rate_ctrl=self.speed_rate, is_mit_mode=0x00,
                                residence_time=0, installation_pos=self.installation_pos)
            time.sleep(0.3)
            self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=move_mode,
                                move_spd_rate_ctrl=self.speed_rate, is_mit_mode=0x00,
                                residence_time=0, installation_pos=self.installation_pos)
            time.sleep(0.2)
            self.mode = "cart"
            self.log(f"[arm] 已在 CAN 模式，直接切 move_mode=0x{move_mode:02X}（不失能）")
            return True

        # 1) 回待机（仅在未使能时才做）
        self.p.MotionCtrl_2(ctrl_mode=0x00, move_mode=0x01,
                            move_spd_rate_ctrl=self.speed_rate, is_mit_mode=0x00,
                            residence_time=0, installation_pos=self.installation_pos)
        time.sleep(0.6)
        # 2) 先使能
        self.p.EnablePiper()
        time.sleep(0.7)
        # 3) 切到目标模式
        self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=move_mode,
                            move_spd_rate_ctrl=self.speed_rate, is_mit_mode=0x00,
                            residence_time=0, installation_pos=self.installation_pos)
        time.sleep(0.5)
        # 4) 再使能 + 重发模式帧
        self.p.EnablePiper()
        time.sleep(0.6)
        self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=move_mode,
                            move_spd_rate_ctrl=self.speed_rate, is_mit_mode=0x00,
                            residence_time=0, installation_pos=self.installation_pos)
        time.sleep(0.4)

        self.move_mode = move_mode
        st = self.enable_status()
        self.enabled = all(st)
        ok = self.ctrl_mode() == 0x01 and self.enabled
        self.mode = "cart" if ok else "failed"
        self.log(f"[arm] 笛卡尔模式 move_mode=0x{move_mode:02X} "
                 f"ctrl={self.ctrl_mode()} 使能={st}")
        return ok

    def read_pose(self):
        """末端位姿：[X,Y,Z,RX,RY,RZ]，单位 0.001mm / 0.001°。"""
        if self.dry_run:
            return [0, -45000, 140000, -121000, 0, 0]
        e = self.p.GetArmEndPoseMsgs().end_pose
        return [e.X_axis, e.Y_axis, e.Z_axis, e.RX_axis, e.RY_axis, e.RZ_axis]

    def send_pose(self, pose):
        if self.dry_run:
            return pose
        self.p.EndPoseCtrl(*[int(round(v)) for v in pose])
        return pose

    def set_speed(self, pct):
        self.speed_rate = int(max(1, min(100, pct)))
        if not self.dry_run:
            self.p.MotionCtrl_2(ctrl_mode=0x01, move_mode=self.move_mode,
                                move_spd_rate_ctrl=self.speed_rate,
                                is_mit_mode=0x00, residence_time=0,
                                installation_pos=self.installation_pos)

    # ------------------------------------------------------------------
    def send_joints(self, joints_deg):
        """下发关节角（度），内部做速率限制。"""
        cmd = list(joints_deg)
        if self.last_cmd is not None:
            cmd = self.slew(self.last_cmd, cmd)
        self.last_cmd = cmd
        if self.dry_run:
            return cmd
        vals = [int(round(v * 1000.0)) for v in cmd]
        self.p.JointCtrl(*vals)
        return cmd

    def slew(self, prev, target, max_deg_per_tick=None):
        if max_deg_per_tick is None:
            max_deg_per_tick = getattr(self, "max_step", 3.0)
        out = []
        for a, b in zip(prev, target):
            d = max(-max_deg_per_tick, min(max_deg_per_tick, b - a))
            out.append(a + d)
        return out

    def hold(self):
        """保持当前（用反馈值刷新 last_cmd，避免松开后回弹）。"""
        try:
            self.last_cmd = self.read_joints()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def emergency_stop(self):
        if self.dry_run:
            self.log("[arm] dry-run 急停")
            return
        try:
            self.p.MotionCtrl_1(emergency_stop=0x01)
            self.log("[arm] ⛔ 已发急停")
        except Exception as e:
            self.log(f"[arm] 急停失败: {e}")

    def standby(self):
        if self.dry_run or not self.connected:
            return
        try:
            self.p.MotionCtrl_1(emergency_stop=0x02)   # 解除急停
        except Exception:
            pass
        try:
            self.p.MotionCtrl_2(ctrl_mode=0x00, move_mode=self.move_mode,
                                move_spd_rate_ctrl=self.speed_rate,
                                is_mit_mode=0x00, residence_time=0,
                                installation_pos=self.installation_pos)
            self.log("[arm] 已回待机模式")
        except Exception:
            pass

    def close(self):
        try:
            if self.p is not None:
                self.p.DisconnectPort()
        except Exception:
            pass
        self.connected = False
