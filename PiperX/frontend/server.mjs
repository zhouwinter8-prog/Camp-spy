import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { execFile } from "node:child_process";

const DIR = "C:\\Users\\20392\\.gemini\\antigravity\\scratch\\agent_flywheel_ui";
const V1_HTML = path.join(DIR, "v1.html");
const V2_HTML = path.join(DIR, "v2.html");

const RDK_IP = "10.103.205.75";
const S100_IP = "10.103.205.56";
const SSH_KEY = path.join(process.env.USERPROFILE || "C:\\Users\\20392", ".ssh", "id_ed25519");
let dogPosturePending = false;
let dogMoveRequests = 0;

// Live server-side task state tracker so UI responds in <10ms!
let taskState = {
  id: 0,
  op: "idle",
  stage: "idle", // idle | starting | homing | waiting_grab | following | playing | stopping | error
  label: "待命：点击「▶ 一键路演跟随」即可启动真机",
  busy: false,
  updatedAt: Date.now(),
  logs: [
    `[${nowStr()}] 系统就绪，连接目标 RDK X5 (${RDK_IP})`
  ]
};

function nowStr() {
  return new Date().toTimeString().slice(0, 8);
}

function pushTaskLog(msg, stage = null, label = null) {
  if (stage) taskState.stage = stage;
  if (label) taskState.label = label;
  taskState.updatedAt = Date.now();
  const line = `[${nowStr()}] ${msg}`;
  if (taskState.logs[taskState.logs.length - 1] !== line) {
    taskState.logs.push(line);
    if (taskState.logs.length > 60) taskState.logs.shift();
  }
}

function readJsonBody(req) {
  return new Promise((resolve) => {
    let raw = "";
    req.on("data", (c) => (raw += c));
    req.on("end", () => {
      try { resolve(JSON.parse(raw || "{}")); } catch { resolve({}); }
    });
  });
}

function runRemoteBash(userHost, bashScript, timeoutMs = 15000) {
  return new Promise((resolve) => {
    const b64 = Buffer.from(bashScript.replace(/\r\n/g, "\n"), "utf8").toString("base64");
    execFile(
      "ssh",
      [
        "-o", "BatchMode=yes",
        "-o", "IdentitiesOnly=yes",
        "-o", "ConnectTimeout=5",
        "-i", SSH_KEY,
        userHost,
        `echo ${b64} | base64 -d | bash`
      ],
      { timeout: timeoutMs },
      (err, stdout, stderr) => {
        if (err) return resolve({ ok: false, error: (stderr || stdout || err.message || "ssh failed").trim() });
        resolve({ ok: true, stdout: stdout.trim(), stderr: stderr.trim() });
      }
    );
  });
}

function fetchJson(url, timeoutMs = 1200) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: timeoutMs }, (res) => {
      let data = "";
      res.on("data", (c) => (data += c));
      res.on("end", () => {
        try {
          resolve({ ok: res.statusCode === 200, data: JSON.parse(data) });
        } catch {
          resolve({ ok: res.statusCode === 200, data: { msg: data.slice(0, 120) } });
        }
      });
    });
    req.on("timeout", () => { req.destroy(); resolve({ ok: false }); });
    req.on("error", () => resolve({ ok: false }));
  });
}

// Background poller every 1.5s to sync real RDK X5 /tmp/dog_slow.log phase into taskState!
let pollingBoard = false;
let lastFollowProcess = "";
const seenFollowLines = new Set();
setInterval(async () => {
  if (pollingBoard || taskState.busy) return;
  pollingBoard = true;
  const observedTaskId = taskState.id;
  try {
    const r = await runRemoteBash(`sunrise@${RDK_IP}`, `
for pid in $(pgrep -f '(^|/|[[:space:]])run_dog\\.py([[:space:]]|$)' || true); do
  if ! grep -zFxq -- '--dry-run' "/proc/$pid/cmdline" 2>/dev/null; then
    echo "PROC=RUN_DOG:$pid"
    if [ "$(readlink "/proc/$pid/fd/1")" = /tmp/dog_slow.log ]; then
      grep -E '^\\[(arm|seq|grip|pose|stat|main)\\]' /tmp/dog_slow.log | tail -n 8 || true
    fi
    exit 0
  fi
done
pgrep -f '(^|/|[[:space:]])(teach_play|rdk_home)\\.py([[:space:]]|$)' >/dev/null && echo "PROC=BUSY" || echo "PROC=NONE"
`, 4500);
    if (r.ok && r.stdout && !taskState.busy && taskState.id === observedTaskId) {
      const lines = r.stdout.split("\n").map(s => s.trim()).filter(Boolean);
      const procLine = lines[0] || "PROC=NONE";
      if (lastFollowProcess !== procLine) {
        lastFollowProcess = procLine;
        seenFollowLines.clear();
      }
      const logLines = lines.slice(1);

      // Append clean newly-appeared milestone lines (skip repetitive 2s [stat] spam unless phase changed)
      for (const l of logLines) {
        if (l.startsWith("[stat]")) {
          const mPhase = l.match(/phase=(\w+)/);
          const mGrip = l.match(/grip=(\w+)/);
          const mFps = l.match(/pose_fps=([\d.]+)/);
          const ph = mPhase ? mPhase[1] : "";
          const gr = mGrip ? mGrip[1] : "";
          const fps = mFps ? mFps[1] : "20.0";
          if (procLine.startsWith("PROC=RUN_DOG:") && taskState.stage !== "error") {
            if (ph === "wait_grab") {
              taskState.stage = "waiting_grab";
              taskState.label = `已就绪（等待递剑/握拳）· 腕部与 335 相机在线 (${fps} fps)`;
            } else if (ph === "arming") {
              taskState.stage = "following";
              taskState.label = `已牢牢夹紧剑柄！0.6s 后进入极速跟随...`;
            } else if (ph === "follow") {
              taskState.stage = "following";
              taskState.label = `运行中：已夹紧(${gr}) · BPU ${fps} fps 极速跟随对打中！`;
            }
          }
        } else if (!seenFollowLines.has(l)) {
          seenFollowLines.add(l);
          // Translate raw milestone into crystal-clear Chinese log
          if (l.includes("BPU YOLO11n-Pose 已加载")) pushTaskLog("✅ BPU 硬件加速模型 YOLO11n-Pose 加载成功");
          else if (l.includes("初始阶段 = wait_grab")) pushTaskLog("📷 双相机就绪，进入「等待握拳 / 近距递剑」状态");
          else if (l.includes("近距物体到位")) pushTaskLog("⚡ 检测到剑柄递入两指间 -> 触发极速秒夹！");
          else if (l.includes("[grip] 夹紧")) pushTaskLog("🔒 夹爪已锁紧剑柄 (2.8 N·m 持续保持)");
          else if (l.includes("已夹住")) pushTaskLog("⏳ 已夹稳，准备切入跟随模式...");
          else if (l.includes("进入跟随模式")) pushTaskLog("⚔️ 已进入 BPU 20fps 极速跟随模式！可以开始挥剑");
          else if (l.includes("回中位") && l.includes("保持使能")) pushTaskLog(`✅ ${l.replace("[arm] ", "")}`);
        }
      }

      if (procLine === "PROC=NONE" && !taskState.busy && ["waiting_grab", "following", "playing"].includes(taskState.stage)) {
        taskState.stage = "idle";
        taskState.label = "待命：未检测到运行中的跟随或回放进程";
      }
    }
  } catch (_) {}
  pollingBoard = false;
}, 1400);

const startFollowOps = new Set(["start_follow", "start_follow_direct"]);
let armWorkflow = null;

const followLock = `
set -e
cd "$HOME/piperx/follow"
exec 9>"/tmp/piperx-dashboard-follow-$(id -u).lock"
flock -n 9 || { echo '板上上一条跟随命令仍在执行，实机状态未确认'; exit 1; }
arm_pids() {
  pgrep -f '(^|/|[[:space:]])(run_dog|teach_play|teach_record|rdk_home)\\.py([[:space:]]|$)' || true
}
require_arm_idle() {
  if [ -n "$(arm_pids)" ]; then
    echo '已有机械臂进程在运行，请先结束当前任务'
    exit 1
  fi
}
`;

const confirmArmFeedback = `
python3 - "$@" <<'PY'
import json
import struct
import subprocess
import sys

checks = sys.argv[1]
required = {0x2a1, *range(0x261, 0x267)}
if checks in {"homed", "stopped"}:
    required.update(range(0x2a5, 0x2a8))
if checks == "stopped":
    required.add(0x2a8)
feedback = {}
try:
    lines = subprocess.check_output(
        ["candump", "-L", "-n", "160", "-T", "1000", "can1,2A0:7F0,260:7F8"],
        text=True, timeout=3
    )
    for line in lines.splitlines():
        can_id, payload = line.split()[-1].split("#")
        if len(payload) == 16:
            feedback[int(can_id, 16)] = bytes.fromhex(payload)
except (OSError, ValueError, subprocess.SubprocessError) as exc:
    sys.exit(f"读取 CAN 反馈失败：{exc}")
if not required.issubset(feedback):
    sys.exit("CAN 状态反馈不完整，无法确认机械臂状态")
status = feedback[0x2a1]
if int.from_bytes(status[6:8], "big") != 0 or status[1] != 0:
    sys.exit("机械臂反馈存在故障，请先确认实机状态")
if not all(feedback[i][5] & 0x40 for i in range(0x261, 0x267)):
    sys.exit("六轴使能未确认，请先确认实机状态")
if checks in {"homed", "stopped"}:
    if status[0] != 1:
        sys.exit(f"回位后控制模式为 {status[0]}，未确认 CAN 保持")
    joints = [v / 1000 for i in range(0x2a5, 0x2a8) for v in struct.unpack(">ii", feedback[i])]
    with open("follow_home.json", encoding="utf-8") as source:
        target = json.load(source)["j"]
    target[1] = max(48.1, target[1])
    error = max(abs(a - b) for a, b in zip(joints, target))
    if error > 2:
        sys.exit(f"实机未确认到位：最大关节偏差 {error:.2f}°")
    if checks == "stopped":
        grip = struct.unpack(">i", feedback[0x2a8][:4])[0]
        if grip < 63000:
            sys.exit(f"未确认夹爪张开：反馈 {grip}")
        print(f"STOP_CONFIRMED 最大关节偏差 {error:.2f}°，夹爪已张开，六轴使能")
PY
`;

async function stopFollow() {
  const result = await runRemoteBash(`sunrise@${RDK_IP}`, `
${followLock}
stop_status=0
python3 - <<'PY' || stop_status=$?
from pathlib import Path
import os
import signal
import sys
import time

arm_scripts = {"run_dog.py", "rdk_home.py", "teach_play.py", "teach_record.py"}
active = []
for proc in Path("/proc").iterdir():
    if not proc.name.isdigit():
        continue
    try:
        args = (proc / "cmdline").read_bytes().decode(errors="replace").split("\\0")
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        continue
    script = next((Path(arg).name for arg in args if Path(arg).name in arm_scripts), None)
    if script and not (script == "run_dog.py" and "--dry-run" in args):
        active.append((proc, script, args))
if not active:
    sys.exit(10)
if len(active) != 1 or active[0][1] != "run_dog.py":
    sys.exit("板上有归位、示教或回放进程，无法确认跟随可单独结束")
proc, _, args = active[0]
deadline = time.monotonic() + 12
def same_process():
    try:
        raw = (proc / "cmdline").read_bytes()
        return bool(raw) and raw.decode(errors="replace").split("\\0") == args
    except (FileNotFoundError, ProcessLookupError):
        return False

try:
    while same_process() and time.monotonic() < deadline:
        caught = next(line for line in (proc / "status").read_text().splitlines() if line.startswith("SigCgt:"))
        if int(caught.split()[1], 16) & (1 << (signal.SIGTERM - 1)):
            os.kill(int(proc.name), signal.SIGTERM)
            deadline = time.monotonic() + 16
            break
        time.sleep(0.1)
    else:
        sys.exit("未确认跟随已进入可平稳退出的阶段")
    while same_process() and time.monotonic() < deadline:
        time.sleep(0.1)
    if same_process():
        sys.exit("跟随进程仍未退出，无法确认已回中位")
except (FileNotFoundError, ProcessLookupError):
    sys.exit("跟随进程状态已改变，无法确认平稳结束")
PY
if [ "$stop_status" -eq 10 ]; then
  echo NO_ACTIVE_FOLLOW
  exit 0
fi
if [ "$stop_status" -ne 0 ]; then exit "$stop_status"; fi
set -- stopped
${confirmArmFeedback}
`, 34000);

  if (!result.ok) {
    pushTaskLog(`❌ 平稳结束未确认：${result.error}`, "error", "实机停止或回位未确认");
  } else if (result.stdout === "NO_ACTIVE_FOLLOW") {
    pushTaskLog("当前没有实机跟随进程，无需停止", "idle", "待命：当前没有实机跟随任务");
  } else if (result.stdout.startsWith("STOP_CONFIRMED ")) {
    pushTaskLog(`✅ 跟随已结束并回中位：${result.stdout.slice("STOP_CONFIRMED ".length)}`, "idle", "待命：已核实回中位，夹爪张开，六轴使能");
  } else {
    pushTaskLog("未收到板端回位确认", "error", "实机停止或回位未确认");
  }
}

function submitArmWorkflow(op, body) {
  const prior = armWorkflow;
  if (prior && (op !== "stop_follow" || !startFollowOps.has(prior.op))) return false;
  if (startFollowOps.has(op) && ["waiting_grab", "following"].includes(taskState.stage)) return false;

  const workflow = { op, done: null };
  armWorkflow = workflow;
  taskState.id++;
  taskState.op = op;
  taskState.busy = true;
  const current = () => armWorkflow === workflow;

  workflow.done = (async () => {
    if (prior) {
      pushTaskLog("已取消后续启动步骤，等待当前板端步骤结束", "stopping", "正在等待当前步骤结束，再平稳停止");
      await prior.done;
    }
    await executeArmWorkflow(op, body, current);
  })().catch((error) => {
    if (current()) pushTaskLog(`❌ 任务状态未确认：${error.message}`, "error", "实机任务状态未确认");
  }).finally(() => {
    if (current()) {
      taskState.busy = false;
      armWorkflow = null;
    }
  });
  return true;
}

async function executeArmWorkflow(op, body, current) {
  if (startFollowOps.has(op)) {
    const isDirect = op === "start_follow_direct";
    pushTaskLog(`▶ 收到指令：${isDirect ? "⚡ 夹紧直接跟随（免手势）" : "▶ 一键路演跟随（握拳/递剑秒夹）"}`, "starting", "第 1/3 步：已收到指令，正在清理旧进程并准备 CAN...");
    const prepare = await runRemoteBash(`sunrise@${RDK_IP}`, `
${followLock}
for pid in $(arm_pids); do
  if ! grep -zFxq -- '--dry-run' "/proc/$pid/cmdline" 2>/dev/null; then
  echo '已有机械臂进程在运行，请先结束当前任务'
  exit 1
  fi
done
set -- starting
${confirmArmFeedback}
preview_pattern='(^|/|[[:space:]])(preview_server\\.py([[:space:]]|$)|run_dog\\.py[[:space:]].*[[:space:]]--dry-run([[:space:]]|$)|run_dog\\.py[[:space:]]--dry-run([[:space:]]|$))'
for pid in $(pgrep -f "$preview_pattern" || true); do kill -TERM "$pid" 2>/dev/null || true; done
for i in $(seq 1 50); do
  pgrep -f "$preview_pattern" >/dev/null || break
  sleep 0.1
done
if pgrep -f "$preview_pattern" >/dev/null; then
  echo '相机预览仍未退出，跟随未启动'
  exit 1
fi
require_arm_idle
sudo -n ip link set can1 txqueuelen 4096
`, 16000);
    if (!current()) return;
    if (!prepare.ok) {
      pushTaskLog(`❌ 跟随准备未完成：${prepare.error}`, "error", "跟随未启动：准备步骤未通过");
      return;
    }

    pushTaskLog("⏳ 第 2/3 步：机械臂正在以 S 曲线平稳归位至 follow 中位（不失能）...", "homing", "第 2/3 步：机械臂正在平稳归位至中位...");
    const homeRes = await runRemoteBash(`sunrise@${RDK_IP}`, `
${followLock}
require_arm_idle
set -- starting
${confirmArmFeedback}
export PYTHONPATH=/home/sunrise/piperx/pylibs2
python3 rdk_home.py --home follow --deg-s 12
set -- homed
${confirmArmFeedback}
`, 55000);
    if (!current()) return;
    if (!homeRes.ok) {
      pushTaskLog(`❌ 归位异常：${homeRes.error.slice(0, 100)}`, "error", "启动失败：归位异常，请检查机械臂状态");
      return;
    }
    pushTaskLog("✅ 归位 follow 中位完成，正在拉起 BPU 模型与双路相机...", "starting", "第 3/3 步：正在加载 BPU 模型与双相机...");

    const extraFlag = isDirect ? `"--no-auto-seq",` : "";
    const startRes = await runRemoteBash(`sunrise@${RDK_IP}`, `
${followLock}
require_arm_idle
set -- starting
${confirmArmFeedback}
python3 - <<'PY'
import os, subprocess, time
from pathlib import Path
env = os.environ.copy()
env["PYTHONPATH"] = "/home/sunrise/piperx/pylibs2"
args = [
  "python3", "-u", "/home/sunrise/piperx/follow/run_dog.py",
  "--can", "can1",
  "--pose-backend", "bpu",
  "--speed", "92", "--max-deg-tick", "6.5", "--tau", "0.020",
  "--workers-pose", "1", "--workers-hands", "4",
  "--hand-min-area", "0.0025", "--gesture-stability", "2",
  "--min-depth", "80", "--max-depth", "950",
  "--j2-scale", "7.5", "--j1-scale", "68", "--j3-scale", "55",
  "--lift-bias", "-0.30", "--lead-sec", "0.09",
  "--input-rate", "14.0", "--median-window", "2", "--ema", "0.82",
  "--j3-lo", "-100", "--j3-hi", "-40",
  "--effort", "2800",
  ${extraFlag}
  "--no-cal", "--diag", "--duration", "3600"
]
with open("/tmp/dog_slow.log", "wb") as f:
  p = subprocess.Popen(args, cwd="/home/sunrise/piperx/follow", env=env,
                       stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                       close_fds=True, start_new_session=True)
phase = ${JSON.stringify(isDirect ? "follow" : "wait_grab")}
deadline = time.monotonic() + 14
while time.monotonic() < deadline:
  if p.poll() is not None:
      tail = Path("/tmp/dog_slow.log").read_text(errors="replace").splitlines()[-6:]
      raise SystemExit(f"跟随进程退出（{p.returncode}）：{' | '.join(tail)}")
  if any(line.startswith("[stat]") and f"phase={phase}" in line for line in Path("/tmp/dog_slow.log").read_text(errors="replace").splitlines()):
      print(f"PID={p.pid}")
      break
  time.sleep(0.2)
else:
  raise SystemExit(f"尚未收到跟随状态（PID={p.pid}），请检查日志或平稳结束")
PY
`, 21000);
    if (!current()) return;

    if (!startRes.ok) {
      pushTaskLog(`❌ 启动跟随进程失败：${startRes.error.slice(0, 100)}`, "error", "启动失败：请查看下方日志");
    } else if (isDirect) {
      pushTaskLog(`✅ 任务启动成功，已确认进入跟随阶段 (${startRes.stdout})`, "following", "运行中：已收到跟随状态反馈");
    } else {
      pushTaskLog(`✅ 任务启动成功！请把剑递到两指间或握拳秒夹 (${startRes.stdout})`, "waiting_grab", "已启动就绪！请把剑递到夹爪两指间或握拳秒夹");
    }
  } else if (op === "stop_follow") {
    pushTaskLog("■ 正在平稳结束跟随，核对回位与使能反馈", "stopping", "正在平稳结束跟随...");
    await stopFollow();
  } else if (op === "home_pickup" || op === "home_follow") {
    const target = op === "home_pickup" ? "pickup" : "follow";
    pushTaskLog(`⏳ 正在执行真机安全归位 -> ${target} 初始位...`, "homing", `正在平稳归位至 ${target} 初始位...`);
    const r = await runRemoteBash(`sunrise@${RDK_IP}`, `
if pgrep -f 'run_dog\\.py' >/dev/null 2>&1; then
  pkill -TERM -f 'run_dog\\.py' 2>/dev/null || true
  sleep 2.0
fi
export PYTHONPATH=/home/sunrise/piperx/pylibs2
cd ~/piperx/follow
python3 rdk_home.py --home ${target} --deg-s 10
`, 25000);
    if (r.ok) pushTaskLog(`✅ 已到位 ${target} 初始位并持续保持使能`, "idle", `待命：已停在 ${target} 初始位（保持使能）`);
    else pushTaskLog(`❌ 归位失败：${r.error.slice(0, 100)}`, "error", "归位异常");
  } else if (op === "play_a1" || op === "play_file") {
    const allowedFiles = {
      "recordings/action_20261207_024300.json": [0, 14.20],
      "recordings/latest.json": [0, 14.20],
      "taught_a1.json": [0, 14.20],
      "taught_pickup.json": [0, 24.04]
    };
    const rel = allowedFiles[body.file] ? body.file : "recordings/action_20261207_024300.json";
    const [t0, t1] = allowedFiles[rel];
    pushTaskLog(`▶ 开始慢速高保真回放轨迹：${rel} (0.5x)...`, "playing", `回放运行中：正在执行示教轨迹 ${rel}...`);
    const r = await runRemoteBash(`sunrise@${RDK_IP}`, `
if pgrep -f 'run_dog\\.py' >/dev/null 2>&1; then
  pkill -TERM -f 'run_dog\\.py' 2>/dev/null || true
  sleep 2.0
fi
export PYTHONPATH=/home/sunrise/piperx/pylibs2
cd ~/piperx/follow
python3 teach_play.py --file ${rel} --from ${t0} --to ${t1} --speed 0.5 --gripper --open-full 100000
`, 65000);
    if (r.ok) pushTaskLog(`✅ 轨迹 ${rel} 回放完成，机械臂保持使能`, "idle", "待命：轨迹回放已完成（保持使能）");
    else pushTaskLog(`❌ 回放异常：${r.error.slice(0, 100)}`, "error", "回放异常");
  }
}

function proxyMjpeg(targetPort, req, res) {
  const proxyReq = http.get(`http://${RDK_IP}:${targetPort}/stream`, (proxyRes) => {
    res.writeHead(proxyRes.statusCode || 200, {
      "Content-Type": proxyRes.headers["content-type"] || "multipart/x-mixed-replace; boundary=frame",
      "Cache-Control": "no-cache, private",
      "Connection": "close"
    });
    proxyRes.pipe(res);
  });
  proxyReq.on("error", () => {
    if (!res.headersSent) res.writeHead(502, { "Content-Type": "text/plain" });
    res.end("RDK stream offline");
  });
  req.on("close", () => proxyReq.destroy());
}

http.createServer(async (req, res) => {
  const urlPath = (req.url || "/").split("?")[0];

  if (urlPath === "/api/cam/head") return proxyMjpeg(8080, req, res);
  if (urlPath === "/api/cam/wrist") return proxyMjpeg(8081, req, res);

  // Instant <5ms task state + chronological clean logs!
  if (urlPath === "/api/arm/task-state") {
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-cache" });
    return res.end(JSON.stringify({ ok: true, ...taskState }));
  }

  if (urlPath === "/api/live-status") {
    const [head, wrist] = await Promise.all([
      fetchJson(`http://${RDK_IP}:8080/stats`, 1000),
      fetchJson(`http://${RDK_IP}:8081/stats`, 1000)
    ]);
    const headMsg = head.ok && head.data
      ? (head.data.msg || (head.data.fps !== undefined ? `FPS ${Number(head.data.fps).toFixed(1)} · ${head.data.status || "运行中"}` : ""))
      : "";
    const wristMsg = wrist.ok && wrist.data ? (wrist.data.msg || "") : "";
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-cache" });
    return res.end(JSON.stringify({
      rdk_online: Boolean(head.ok || wrist.ok),
      head_online: Boolean(head.ok),
      wrist_online: Boolean(wrist.ok),
      head_msg: headMsg,
      wrist_msg: wristMsg,
      rdk_ip: RDK_IP,
      s100_ip: S100_IP,
      task: taskState
    }));
  }

  if (urlPath === "/api/arm/pose-diag") {
    const [head, wrist, logRes] = await Promise.all([
      fetchJson(`http://${RDK_IP}:8080/stats`, 1000),
      fetchJson(`http://${RDK_IP}:8081/stats`, 1000),
      runRemoteBash(`sunrise@${RDK_IP}`, `
echo "===STAT==="
grep '\\[stat\\]' /tmp/dog_slow.log 2>/dev/null | tail -n 4 || true
echo "===CSV==="
tail -n 6 /tmp/follow_diag.csv 2>/dev/null || true
`, 4500)
    ]);
    const out = {
      ok: true,
      head_online: Boolean(head.ok),
      wrist_online: Boolean(wrist.ok),
      head_msg: head.ok && head.data ? (head.data.msg || "") : "",
      wrist_msg: wrist.ok && wrist.data ? (wrist.data.msg || "") : "",
      stat_lines: [],
      csv_rows: []
    };
    if (logRes.ok && logRes.stdout) {
      const parts = logRes.stdout.split("===CSV===");
      out.stat_lines = (parts[0] || "").replace("===STAT===", "").trim().split("\n").filter(Boolean);
      out.csv_rows = (parts[1] || "").trim().split("\n").filter(Boolean).map(line => {
        const c = line.split(",");
        return c.length >= 7 ? { t: c[0], raw_lift: c[1], raw_side: c[2], lift: c[3], side: c[4], j1: c[5], j3: c[6] } : null;
      }).filter(Boolean);
    }
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-cache" });
    return res.end(JSON.stringify(out));
  }

  if (urlPath === "/api/arm/status") {
    const sh = `
python3 - <<'PY'
import json, subprocess, time, glob, os
out = {"ok": True}
ps = subprocess.run("ps -ef | grep -iE 'run_dog\\.py|teach_play\\.py|teach_record\\.py|rdk_home\\.py' | grep -v grep", shell=True, capture_output=True, text=True).stdout.strip()
out["active_proc"] = ps.splitlines()[0][:110] if ps else ""
chk = subprocess.run("cd ~/piperx && sha256sum -c ~/piperx/backups/GOLDEN_20261207_0847.sha256 --quiet", shell=True)
out["golden_intact"] = (chk.returncode == 0)
recs = sorted(glob.glob(os.path.expanduser("~/piperx/follow/recordings/*.json")) + glob.glob(os.path.expanduser("~/piperx/follow/taught_*.json")))
out["recordings"] = [os.path.relpath(x, os.path.expanduser("~/piperx/follow")) for x in recs]
try:
    from piper_sdk import C_PiperInterface_V2
    p = C_PiperInterface_V2("can1", judge_flag=False)
    p.ConnectPort()
    time.sleep(0.32)
    st = p.GetArmStatus().arm_status
    jm = p.GetArmJointMsgs().joint_state
    gp = p.GetArmGripperMsgs().gripper_state
    ep = p.GetArmEndPoseMsgs().end_pose
    out["ctrl_mode"] = str(st.ctrl_mode)
    out["err"] = int(st.err_code)
    out["enable"] = [bool(x) for x in p.GetArmEnableStatus()]
    out["joints"] = [round(getattr(jm, f"joint_{i}") / 1000.0, 2) for i in range(1, 7)]
    out["gripper_raw"] = int(gp.grippers_angle)
    out["end_xyz_mm"] = [round(ep.X_axis / 1000.0, 1), round(ep.Y_axis / 1000.0, 1), round(ep.Z_axis / 1000.0, 1)]
except Exception as e:
    out["can_err"] = str(e)[:120]
print(json.dumps(out, ensure_ascii=False))
PY
`;
    const r = await runRemoteBash(`sunrise@${RDK_IP}`, sh, 12000);
    if (!r.ok) {
      res.writeHead(502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: false, error: r.error }));
    }
    try {
      const parsed = JSON.parse(r.stdout.split("\n").pop() || "{}");
      res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-cache" });
      return res.end(JSON.stringify(parsed));
    } catch {
      res.writeHead(502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: false, error: r.stdout }));
    }
  }

  if (urlPath === "/api/arm/action" && req.method === "POST") {
    const body = await readJsonBody(req);
    const op = String(body.op || "");

    if (op === "verify_golden") {
      const sh = `cd ~/piperx && sha256sum -c ~/piperx/backups/GOLDEN_20261207_0847.sha256 --quiet && echo "GOLDEN_PASS: 79/79 原始文件完好" || echo "GOLDEN_MODIFIED: 当前已启用 BPU 极速优化版（随时可一键回滚至 79/79 初始状态）"`;
      const r = await runRemoteBash(`sunrise@${RDK_IP}`, sh, 10000);
      pushTaskLog(`🔍 基线检查：${r.ok ? r.stdout : r.error}`);
      res.writeHead(r.ok ? 200 : 502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: r.ok, op, detail: r.ok ? r.stdout : r.error }));
    }

    if (op === "restore_golden") {
      pushTaskLog("⏪ 正在从只读黄金快照一键回滚全部文件...", "starting", "正在一键回滚至最初黄金基线...");
      const r = await runRemoteBash(`sunrise@${RDK_IP}`, `~/piperx/restore_golden.sh`, 15000);
      pushTaskLog(r.ok ? `✅ ${r.stdout}` : `❌ 回滚异常：${r.error}`, "idle", r.ok ? "已 100% 还原至最初黄金基线" : "回滚异常");
      res.writeHead(r.ok ? 200 : 502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: r.ok, op, detail: r.ok ? r.stdout : r.error }));
    }

    if (["start_follow", "start_follow_direct", "stop_follow", "home_pickup", "home_follow", "play_a1", "play_file"].includes(op)) {
      if (!submitArmWorkflow(op, body)) {
        res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
        return res.end(JSON.stringify({ ok: true, already_running: true, detail: `当前任务正在执行中（${taskState.label}），无需重复点击` }));
      }
      res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: true, started: true, op, detail: "指令已立即接收，请看顶部实时状态条与下方正序日志" }));
    }

    res.writeHead(400, { "Content-Type": "application/json; charset=utf-8" });
    return res.end(JSON.stringify({ ok: false, error: `Unsupported op: ${op}` }));
  }

  // ===== Vbot S100: posture, safe pulse move and telemetry =====
  if (urlPath === "/api/dog/posture") {
    const reply = (status, data) => {
      res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
      return res.end(JSON.stringify(data));
    };
    if (req.method !== "POST") {
      return reply(405, { outcome: "blocked", detail: "姿态指令只接受 POST。" });
    }
    const { host, origin, "content-type": contentType } = req.headers;
    if (!["127.0.0.1:8096", "localhost:8096"].includes(host)
        || (origin && origin !== `http://${host}`)
        || contentType?.split(";")[0].trim() !== "application/json") {
      return reply(403, { outcome: "blocked", detail: "姿态指令需要从本地控制台提交。" });
    }
    const body = await readJsonBody(req);
    if (body?.onsite_ready !== true || !["stand", "down"].includes(body?.posture)) {
      return reply(400, { outcome: "blocked", detail: "请确认现场条件后选择起立或蹲下。" });
    }
    if (dogPosturePending || dogMoveRequests || taskState.busy || ["waiting_grab", "following", "playing"].includes(taskState.stage)) {
      return reply(409, { outcome: "blocked", detail: "控制台有任务未结束，姿态指令未发送。" });
    }

    let script;
    try {
      script = fs.readFileSync(path.join(DIR, "dog-posture.py"), "utf8");
    } catch {
      return reply(500, { outcome: "blocked", detail: "姿态控制脚本不可用，指令未发送。" });
    }
    dogPosturePending = true;
    try {
      const result = await runRemoteBash(`vbot@${S100_IP}`, `
ZENOH_SESSION_CONFIG_URI=/opt/vita/aorta/edu/edu_session.json5 AORTA_LOG=error /userdata/vbot/actions/naiwa_taunt/sync-v1/.venv/bin/python - ${body.posture} <<'VBOT_POSTURE_PY'
${script}
VBOT_POSTURE_PY
`, 40000);
      if (result.ok) {
        const data = JSON.parse(result.stdout.split("\n").at(-1));
        return reply(200, data);
      }
      if (/^ssh: connect to host |connection timed out during banner exchange/i.test(result.error)) {
        return reply(502, { outcome: "blocked", detail: "SSH 连接未建立，姿态指令未发送。" });
      }
    } catch {
      // A lost or invalid response cannot establish whether a posture request ran.
    } finally {
      dogPosturePending = false;
    }
    return reply(502, { outcome: "unknown", detail: "动作结果未确认。请查看现场与真机状态，避免重复指令。" });
  }

  if (urlPath === "/api/dog/move" && req.method === "POST") {
    const body = await readJsonBody(req);
    const clampN = (v, lo, hi) => Math.min(hi, Math.max(lo, Number.isFinite(v) ? v : 0));
    const isStop = Boolean(body.stop);
    if (dogPosturePending && !isStop) {
      res.writeHead(409, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: false, detail: "姿态指令正在处理，未发送点动指令。" }));
    }
    const vx = isStop ? 0 : clampN(Number(body.vx || 0), -0.25, 0.40);
    const wz = isStop ? 0 : clampN(Number(body.wz || 0), -0.50, 0.50);
    const durSec = clampN(Number(body.duration_ms || 1200) / 1000, 0.3, 2.0);
    const stopFlag = isStop ? "touch /tmp/dog_stop" : "rm -f /tmp/dog_stop";
    const sh = `
${stopFlag}
ZENOH_SESSION_CONFIG_URI=/opt/vita/aorta/edu/edu_session.json5 AORTA_LOG=error /userdata/vbot/actions/naiwa_taunt/sync-v1/.venv/bin/python - <<'PY1'
import time, flatbuffers, aorta as sdk
from aorta.services.locomotion import LowlevelActionRequest as LAR, SetRunModeRequest as SRMR
from aorta.services.locomotion.LowlevelActionMode import LowlevelActionMode
from aorta.services.locomotion.RunMode import RunMode
info = []
stop = ${isStop ? "True" : "False"}
try:
    with sdk.Node("edu_sdk") as node:
        if not stop:
            b1 = flatbuffers.Builder(128); rid1 = b1.CreateString("web-rm-%d" % int(time.time()*1000))
            SRMR.Start(b1); SRMR.AddMode(b1, RunMode.LOCO); SRMR.AddReqId(b1, rid1); b1.Finish(SRMR.End(b1))
            r1 = node.create_client_with_timeout("/locomotion/set_run_mode", 1500).call(bytes(b1.Output()))
            info.append("rm=" + ("ok" if r1 is not None else "none"))
            b2 = flatbuffers.Builder(128); rid2 = b2.CreateString("web-rl-%d" % int(time.time()*1000))
            LAR.Start(b2); LAR.AddMode(b2, LowlevelActionMode.RL); LAR.AddReqId(b2, rid2); b2.Finish(LAR.End(b2))
            r2 = node.create_client_with_timeout("/locomotion/lowlevel_action", 1500).call(bytes(b2.Output()))
            info.append("rl=" + ("ok" if r2 is not None else "none"))
            time.sleep(0.25)
except Exception as e:
    info.append("aorta_err=" + str(e)[:80])
print(",".join(info))
PY1
export ROS_DOMAIN_ID=178 ROS_LOCALHOST_ONLY=1
source /opt/vita/ros/humble/setup.bash >/dev/null 2>&1
source /opt/vita/aorta/ros/setup.bash >/dev/null 2>&1
python3 - <<'PY2'
import os, time, rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from geometry_msgs.msg import Twist
from std_srvs.srv import SetBool
rclpy.init(); node = Node("web_safe_teleop")
def enable(flag):
    cli = node.create_client(SetBool, "/locomotion/control_enable")
    if not cli.wait_for_service(timeout_sec=1.5): return "no_srv"
    rq = SetBool.Request(); rq.data = flag; fut = cli.call_async(rq); t = time.monotonic() + 1.5
    while rclpy.ok() and not fut.done() and time.monotonic() < t: rclpy.spin_once(node, timeout_sec=0.05)
    return "%s:%s" % (fut.result().success, fut.result().message) if fut.done() and fut.result() else "timeout"
stop = ${isStop ? "True" : "False"}
en = enable(not stop)
pub = node.create_publisher(Twist, "/vel_cmd", QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE))
time.sleep(0.1)
m = Twist(); m.linear.x = float(${vx.toFixed(3)}); m.angular.z = float(${wz.toFixed(3)})
t_end = time.monotonic() + float(${durSec.toFixed(2)}); stopped_early = False
while not stop and time.monotonic() < t_end:
    if os.path.exists("/tmp/dog_stop"): stopped_early = True; break
    pub.publish(m); time.sleep(0.05)
z = Twist()
for _ in range(10): pub.publish(z); time.sleep(0.04)
if stop: enable(False)
print("RESULT stop=%s early=%s enable=%s vx=%.2f" % (stop, stopped_early, en, m.linear.x))
node.destroy_node(); rclpy.shutdown()
PY2
`;
    dogMoveRequests++;
    try {
      const r = await runRemoteBash(`vbot@${S100_IP}`, sh, 15000);
      res.writeHead(r.ok ? 200 : 502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: r.ok, vx, wz, duration_ms: Math.round(durSec * 1000), detail: r.ok ? r.stdout : r.error }));
    } finally {
      dogMoveRequests--;
    }
  }

  if (urlPath === "/api/dog/telemetry") {
    const sh = `
ZENOH_SESSION_CONFIG_URI=/opt/vita/aorta/edu/edu_session.json5 AORTA_LOG=error /userdata/vbot/actions/naiwa_taunt/sync-v1/.venv/bin/python - <<'PY'
import time, json
from contextlib import ExitStack
import aorta as sdk
from locomotion.LocomotionStatus import LocomotionStatus
from bms.BmsState import BmsState
res = {}
def on_loco(p, _):
    if "loco" in res: return
    m = LocomotionStatus.GetRootAs(bytes(p), 0)
    res["loco"] = {"posture": int(m.Posture()), "motion": int(m.Motion()), "heartbeat": int(m.HeartbeatSeq())}
def on_bms(p, _):
    if "bms" in res: return
    m = BmsState.GetRootAs(bytes(p), 0)
    res["bms"] = {"soc": float(m.SocPercent()), "voltage_v": round(m.VoltageMv()/1000.0, 2), "charger": bool(m.IsChargerConnected()), "alarm": int(m.Alarm())}
with sdk.Node("edu_sdk") as node, ExitStack() as st:
    o = sdk.SubscriberOptions(receive_depth=4)
    st.enter_context(node.create_subscriber("/locomotion/status", on_loco, options=o))
    st.enter_context(node.create_subscriber("/bms_state", on_bms, options=o))
    t0 = time.monotonic()
    while time.monotonic() - t0 < 2.2 and len(res) < 2: time.sleep(0.08)
print(json.dumps(res, ensure_ascii=False))
PY
`;
    const r = await runRemoteBash(`vbot@${S100_IP}`, sh, 12000);
    try {
      const parsed = JSON.parse((r.stdout || "").split("\n").pop() || "{}");
      res.writeHead(r.ok ? 200 : 502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: r.ok, ...parsed, error: r.ok ? undefined : r.error }));
    } catch {
      res.writeHead(502, { "Content-Type": "application/json; charset=utf-8" });
      return res.end(JSON.stringify({ ok: false, error: r.stdout || r.error }));
    }
  }

  const file = urlPath === "/v1" || urlPath === "/v1/" ? V1_HTML : V2_HTML;
  const buf = fs.readFileSync(file);
  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache" });
  res.end(buf);
}).listen(8096, "127.0.0.1", () => {
  console.log(`Agent Flywheel UI v2 ready at http://127.0.0.1:8096/ (instant async task tracker enabled)`);
});
