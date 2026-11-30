# 任务：打通“语音 → personal agent”，用 Modal 验证协同

用户已批准，由 Claude（窗格 2.1）统一协调。在 `~/wevisone-modal/live-pipeline-agent`（分支 `feat/agent-core`）里做，**不要 commit**。前置条件：TASK-AGENT2（模型优先的大脑）已完成。

## 目标

语音和文字都能驱动同一个 agent，上下文跨输入方式保留。这次识别服务用 **Modal 上的 SenseVoice**（已部署的 App `irisview-asr`），大脑用现有 Vision 容器里的 Qwen3-4B。识别后端做成可配置（`modal` / `local`），以后可以切到 WSL 本地服务，但这次只测 `modal`。

## 要做的

1. **合并语音代码**：`~/wevisone-modal/live-pipeline-asr` 里未提交的 `assistant/cloud/asr_worker.py`、`assistant/input/asr_client.py`、`tests/test_asr.py`、`config.yaml` 的 `asr:` 段，复制进本 worktree（不要改 asr worktree 本身）。`eval/asr/` 的报告可以只保留 `ASR-REPORT.md`。
2. **bridge 新增语音接口**（`assistant/input/server.py`）：
   - `POST /voice/start`：眼镜端开始录音时调用；状态置为“录音中”，并异步预热识别服务（避免冷启动约 6 s）。
   - `POST /voice`：请求体是 16 kHz、单声道、s16le 的 PCM（和眼镜 SDK `requestVoiceInput` 交付的格式一致）。流程：校验长度 → **静音判断**（音量低于阈值就不识别、不触发指令，阈值写进 `config.yaml`）→ 识别 → 识别文字交给 `agent.command(text, source='voice')` → 返回 `{text, reply, request_id, asr:{audio_s, infer_ms, total_ms}, error}`。
   - 识别失败或超时：不调用 agent，状态置为“异常”，`error` 写清原因；支持 `asr.inject_failure` 开关，注入时在状态里标明是注入测试。
3. **`/state` 增加语音状态**：`voice: {state: idle|recording|recognizing|error, text, at, error, injected}`，供眼镜端的话筒图标使用（这次不改眼镜端界面）。
4. **单元测试**（假识别服务、假大脑）：静音不触发、识别失败不改任务、注入标记、语音和文字交替时上下文保留、`request_id` 作废对语音同样生效。

## 协同验证（真 Modal）

- 在本机起 bridge，**端口用 18767**（不要用 18765/18766），不启动模拟器、不送视频；记忆用 `~/wevisone-modal/live-pipeline/runtime/unify-a2/live/memory.sqlite` 的**副本**。
- 测试音频在 Modal 容器里用 TTS 生成（之前的 `fixtures-v1` 在 Volume `irisview-asr-models` 里可复用），转成 16 kHz s16le，不在本机存大文件。
- 按顺序跑一段**跨输入方式的对话**，每步记录：识别文字、模型原始动作、最终动作、agent 状态、任务列表、各段延迟：
  1. 语音“找奶茶和厕所” → 两个任务；
  2. 文字“不要奶茶了，找咖啡” → 替换；
  3. 语音“不对，是奶茶” → 只改上一轮那一项（跨输入方式的纠正）；
  4. 语音“全部清空” → 进入待确认，任务不变；
  5. 文字“算了” → 取消，任务保留；
  6. 语音：一段纯静音 → 不触发任何指令；
  7. 语音：打开识别失败注入 → 状态“异常”并标明注入，任务不变；
  8. 语音“刚才看到什么” → 依据记忆副本回答。
- **延迟测量**：同一条约 3 s 的语音指令端到端连续跑 **10 次**（从发出 `/voice` 到拿到 reply），分别记录识别耗时和大脑耗时，给中位数和最大值。这正好满足赛题“至少 10 次连续延迟测量”。
- Modal：识别用已部署的 `irisview-asr`（CPU）；大脑用现有 Vision 容器（A10G，`max_containers=1`）。本任务计量上限 **$0.5**，结束确认两个 App 都没有残留容器，查账单。

## 交付

- 代码、测试、`eval/voice/`（脚本、原始结果 JSON、`REPORT.md`）。
- `REPORT.md`（中文）：8 步的逐步结果表（输入方式、输入、识别文字、模型动作、最终效果、通过与否）、10 次延迟表、失败例子、费用、改了哪些文件。
- 全部完成后再汇报，不要中途停下；不要 commit。

## 并行约束（重要）

另一个 Codex（窗口 6）正在同一个 worktree 里按 TASK-AGENT2.md 改大脑。为避免冲突：
- **不要修改** `assistant/agent/`、`eval/agent/`、`tests/test_agent.py`、`TASK-AGENT2.md`。
- `assistant/input/server.py`、`config.yaml`、`assistant/pipeline.py` 只做**追加式**修改（新增路由、`asr:`/语音配置段、语音状态字段），不要重排或改写已有代码；改之前先重新读文件，避免覆盖对方刚写的内容。
- agent 通过已有的 `command(text, source)` 接口调用，不要依赖大脑内部实现。
- 单元测试只跑语音相关的（`tests/test_asr.py`、你新增的语音测试）；整体测试可能因为对方改到一半而失败，那不是你的问题，报告里说明即可。
- **真 Modal 协同验证先不跑**：代码和单元测试完成后停下，用中文汇报一次，等 Claude 通知“大脑已完成，可以跑验证”再执行“协同验证”一节。
