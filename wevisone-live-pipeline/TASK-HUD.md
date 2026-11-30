# 任务：按新设计稿重写眼镜端 HUD

用户已批准，由 Claude（窗格 2.1）统一协调。工作目录是 git worktree `~/wevisone-modal/live-pipeline-hud`（分支 `feat/glasses-hud2`），**只改 `assistant/display/glasses/`**（以及下面说的 mock）。**不要 git commit**。不要动其他 worktree。

## 设计稿（唯一依据）

- `assistant/display/glasses/SPEC/design.html`：用浏览器打开就是设计稿（图标表 + 14 个场景，图标会动）。`SPEC/design-source.html` 是同一页面的源码，里面的 `ICONS` 对象给出每个图标在每个状态、每个时刻由哪些方块 `[x, y, 宽, 高, 亮度]` 组成，单位格 3 px。**图标形状和动画以这里为准，原样移植**。
- 核心规则：
  - **状态栏贴在右上角，从右往左**：agent 形象 → 输入方式（话筒 / 键盘，只在用到时出现）→ **一个**任务图标（不管几个任务都只有一个，状态取最需要注意的：候选 ? > 刚找到 ✓ > 在找 > 断连 ×）→ 演示小三角（输入是演示视频时）。**状态栏里不出现任何文字。**
  - **agent 形象 = 开关，三种模式**：完全关闭（暗的闭眼，不动）、仅语音（闭眼 + 两道声波）、视觉开启（睁眼，左右看）。语音和视觉模式下用动画和角标表达五种状态：待命、处理中、待确认（?）、完成（✓）、异常（！）。断连用异常状态。
  - **底部卡片只有一行**：可以带一个小图标（话筒 / 键盘 / 任务）说明来源；确认时一行问题加选项（镜腿上下选，点按确认）。不出现小标题和补充说明。
  - 目标框：确认的是长角臂，候选是短角标，过期变暗；框下可以写店名。
- 单色绿五级亮度（peak / high / mid / low / ghost），黑色即透明。字号沿用现有 tokens（hud-hero 44、title 32、body 26、label 22、caption 20）。

## 实现要求

- **全部用 SDK 原生直角 View 拼**：SDK 没有圆角、边框、旋转，原生位移 / 缩放动画会被模拟器拒绝，动画靠代码逐帧改方块的位置、尺寸、颜色。每个图标一个 View 容器，里面是复用的方块 View；约 100 ms 刷新一次，只提交变化的方块，切到后台时停止。
- **目标框也用原生 View**（每个框 8 个方块），**不要**用逐帧生成 PNG 的做法。注意整屏 Widget 数：上次 Dock 版因为方块太多在模拟器里出现 IV-RT:1116（画面无法更新）。现在状态栏最多 4 个图标、只有 1 个任务图标，应该宽松很多；实测每屏 Widget 数写进报告，超过 64 要先优化。
- 可以参考旧 Dock 分支 `~/wevisone-modal/live-pipeline-dock/glasses/`（只读）里的 `src/hud/icons.js`、`dock.js`、`dev/check.js`、`dev/mock_bridge.py`、`dev/capture.py` 的做法，但那边的目录结构是旧的，不要整个照搬；旧的任务栏、状态条、Dock 都不要了。
- **输入**（`FusionUIApp.json` 声明能力，`versionCode` 改成 10）：
  - `input.navigation`：上下移动选项、点按确认；没有选项时，点按开始 / 结束语音输入；左右切换 agent 模式（关闭 ↔ 仅语音 ↔ 视觉开启）。
  - `input.audio`：`requestVoiceInput({mode:"audio"})` 录 16 kHz PCM，开始时调 `POST /voice/start`，结束后把 PCM 发到 `POST /voice`。等待授权、录音中、识别中、失败四种状态驱动话筒图标。模拟器这台机器没有麦克风，拿不到设备时要显示失败状态，不能卡住。
  - `input.text`：键盘文字发到 `POST /command`（带 `source: "text"`），键盘图标亮 2 s。
  - 模式切换发 `POST /mode {mode: off|voice|vision}`（bridge 端以后再接，这次 mock 实现即可）。
- **读取的状态字段**（和正在开发的 agent / 语音分支对齐，见 `~/wevisone-modal/live-pipeline-agent/assistant/input/server.py`，只读参考）：
  - `/state.agent`：`status`（待命 / 处理中 / 待确认 / 完成 / 异常）、`reply`、`options`、`request_id`、`source`、`error`、`fallback`、`injected`，以及新增的 `mode`（没有时默认 vision）；
  - `/state.voice`：`state`（idle / recording / recognizing / error）、`text`、`error`、`injected`；
  - 现有的 `tasks`、`highlights`、`alert`、`status`、`source_ts` 等保持兼容；
  - 演示标记：`/state` 里输入来源是演示视频时显示小三角（字段名自己定，写进报告，mock 里提供）。
- 旧请求作废：显示时以 `request_id` 最大的回复为准，旧回复不能盖住新回复。

## 验收

1. 新建 `assistant/display/glasses/dev/`：`mock_bridge.py`（端口 **18766**）实现上面全部字段和接口，并能按 14 个设计稿场景依次播放；`check.js` 做静态检查（图标在每个状态都返回合法方块、状态栏无文字节点、任务图标只有一个、卡片只有一行）。
2. `python3 ../../../sdk.py test` / `build` 能过（sdk 包装脚本在仓库根目录 `sdk.py`，路径以实际为准）。
3. **模拟器截图**：用 mock 依次拍 14 个场景，存 `assistant/display/glasses/shots/`，和设计稿逐张对照，每张写一行结论；另外对同一场景隔 0.5 s 再拍一张，确认图标在动。端口和显示器：mock 18766、模拟器 28047、显示器 `:98`、状态目录 `.sim-state`；**不碰 18765、18767、28045、28046、`:99`**。
4. 截图连同报告传到 MacBook：`scp` 到 `macbook-jump:~/Downloads/随行HUD截图-状态栏版/`，连不上就在报告里说明。
5. 正式包：`config.js` 指回 18765，打包 `live-assistant-hud.fuiapp`（debug-unsigned），确认包里地址是 18765、`versionCode` 是 10。
6. `assistant/display/glasses/REPORT.md`（中文）：改了什么、截图索引和结论、每屏 Widget 实测数、模拟器里拿不到麦克风时的表现、仍未完成的项。

本机磁盘紧张（约 3 GB），不要录视频；不启动 Modal / GPU。全部完成后再汇报，不要中途停下；不要 commit。
