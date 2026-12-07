"""Single Vbot posture change using the VBOT Lab EDU 2026.11.18 interfaces."""

import argparse
import json
import time
import uuid
from collections import deque
from contextlib import ExitStack
from threading import Condition

import aorta
import lowlevel_action_schema_meta
import set_run_mode_schema_meta
from aorta.services.locomotion import LowlevelActionRequest, SetRunModeRequest, TractionUserParam
from aorta.services.locomotion.LowlevelActionMode import LowlevelActionMode
from aorta.services.locomotion.LowlevelActionResponse import LowlevelActionResponse
from aorta.services.locomotion.RunMode import RunMode
from aorta.services.locomotion.SetRunModeResponse import SetRunModeResponse
from aorta.topic.task.LocomotionTaskResult import LocomotionTaskResult
from aorta.topic.task.LocomotionTaskStage import LocomotionTaskStage
from aorta.topic.task.TaskReport import TaskReport
from aorta.topic.task.TaskReportKind import TaskReportKind
from aorta.topic.task.TaskResultPayload import TaskResultPayload
from bms.BmsState import BmsState
from locomotion.ActionReport import ActionReport
from locomotion.LocomotionStatus import LocomotionStatus


def perform_posture(posture):
    standing = posture == "stand"
    target = 1 if standing else 2
    request_id = "dashboard-posture-" + uuid.uuid4().hex
    sequence = deque(maxlen=3)
    changed = Condition()
    charger = None
    report_status = None
    submitted = False

    def result(outcome, detail=""):
        return {"outcome": outcome, "detail": detail, "request_id": request_id}

    def read_battery(payload, _):
        nonlocal charger
        state = BmsState.GetRootAs(bytes(payload), 0)
        with changed:
            charger = (state.IsChargerConnected(), time.monotonic())
            changed.notify_all()

    def read_posture(payload, _):
        state = LocomotionStatus.GetRootAs(bytes(payload), 0)
        heartbeat = state.HeartbeatSeq()
        with changed:
            if not sequence or heartbeat > sequence[-1][0]:
                sequence.append((heartbeat, state.Posture(), state.Motion(), state.CurrentAction()))
                changed.notify_all()

    def read_report(payload, _):
        nonlocal report_status
        data = bytes(payload)
        if standing:
            report = TaskReport.GetRootAs(data, 0)
            if (report.ReqId() != request_id.encode()
                    or report.Kind() != TaskReportKind.TERMINAL
                    or report.ResultType() != TaskResultPayload.LocomotionTaskResult):
                return
            table = report.Result()
            context = LocomotionTaskResult()
            context.Init(table.Bytes, table.Pos)
            if context.Stage() != LocomotionTaskStage.EXECUTE:
                return
            status = report.Status()
        else:
            report = ActionReport.GetRootAs(data, 0)
            if report.ReqId() != request_id.encode() or report.ActionFamily() != 0:
                return
            status = report.TerminalStatus() or report.ErrorCode()
        with changed:
            report_status = status
            changed.notify_all()

    def fill_request(builder, header):
        identifier = builder.CreateString(request_id)
        if standing:
            TractionUserParam.Start(builder)
            TractionUserParam.AddIsUserParam(builder, False)
            traction = TractionUserParam.End(builder)
            SetRunModeRequest.Start(builder)
            SetRunModeRequest.AddAortaHeader(builder, header)
            SetRunModeRequest.AddTargetState(builder, 1)
            SetRunModeRequest.AddMode(builder, RunMode.MANUAL)
            SetRunModeRequest.AddReqId(builder, identifier)
            SetRunModeRequest.AddTractionUserParam(builder, traction)
            return SetRunModeRequest.End(builder)
        LowlevelActionRequest.Start(builder)
        LowlevelActionRequest.AddAortaHeader(builder, header)
        LowlevelActionRequest.AddTargetState(builder, 1)
        LowlevelActionRequest.AddMode(builder, LowlevelActionMode.SAFE_LAYDOWN_SEQUENCE)
        LowlevelActionRequest.AddReqId(builder, identifier)
        return LowlevelActionRequest.End(builder)

    def observed_target():
        return len(sequence) == 3 and all(
            heartbeat > previous and pose == target and motion == 0 and (not standing or action == b"RL_TROT")
            for heartbeat, pose, motion, action in sequence
        )

    if standing:
        route, schema, response_type = "/locomotion/set_run_mode", set_run_mode_schema_meta, SetRunModeResponse
        report_topic = "/locomotion/body/task_report"
    else:
        route, schema, response_type = "/locomotion/lowlevel_action", lowlevel_action_schema_meta, LowlevelActionResponse
        report_topic = "/locomotion/action_report"

    try:
        with aorta.Node("edu_sdk") as node, ExitStack() as stack:
            options = aorta.SubscriberOptions(receive_depth=8)
            for topic, callback in (
                ("/bms_state", read_battery), ("/locomotion/status", read_posture), (report_topic, read_report)
            ):
                stack.enter_context(node.create_subscriber(topic, callback, options=options))
            client = stack.enter_context(node.create_client_typed(
                route, response_type.GetRootAs, request_schema_meta=schema,
                options=aorta.ClientOptions(timeout_ms=3500, enforce_single_provider=True, allow_retry=False),
            ))
            with changed:
                if not changed.wait_for(lambda: charger is not None and len(sequence) >= 2, timeout=4):
                    return result("blocked", "未收到实时充电或姿态回报，指令未发送。")
                previous, current, motion, _ = sequence[-1]
                if charger[0] or time.monotonic() - charger[1] > 3:
                    return result("blocked", "充电器仍连接或充电状态未确认，指令未发送。")
                if motion != 0 or current not in (1, 2):
                    return result("blocked", "机器狗当前姿态或静止状态未确认，指令未发送。")
                if current == target:
                    return result("already_at_target")

            submitted = True
            response = client.call(fill_request).decode()
            if response.Status() != 0 or response.ErrorCode() != 0:
                message = response.Message() or b""
                return result("rejected", message.decode("utf-8", "replace") or "设备拒绝了姿态指令。")

            with changed:
                if not changed.wait_for(lambda: report_status is not None, timeout=18):
                    return result("unknown", "设备已接收指令，未收到匹配的动作结果。请查看现场与真机状态。")
                if report_status != 0:
                    return result("rejected", f"设备报告姿态指令失败（状态 {report_status}）。")
                if changed.wait_for(observed_target, timeout=6):
                    return result("verified")
                return result("unknown", "设备有动作回报，尚未确认目标姿态。请查看现场与真机状态。")
    except Exception as error:
        if submitted:
            return result("unknown", "动作结果未确认。请查看现场与真机状态，避免重复指令。")
        return result("blocked", f"无法准备姿态接口，指令未发送：{error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("posture", choices=("stand", "down"))
    print(json.dumps(perform_posture(parser.parse_args().posture), ensure_ascii=False), flush=True)
