# 营地特工 CampSpy

![CampSpy 营地特工封面 · 山野为营，触达无界。](assets/campspy-cover.jpg)

**会自我迭代的 AI 露营助手**  
Team 地瓜有一手 · DDC2026

> 山野为营，触达无界。

CampSpy 是一款面向户外露营场景的 AI 机器狗，提供扎营协助、游戏组织和互动陪伴，并通过无穿戴示教、仿真强化学习和实机反馈持续迭代技能。

## 应用场景与产品价值

露营者在同一个营位里既要完成搭建和整理，也想和朋友一起活动、休息。扎营时，往返拿装备和临时腾手会打断手上的工作；集体活动需要有人发起和带动；休息时，用户需要的是能随时加入、自然退出的轻量互动。CampSpy 用同一台机器狗服务这三个场景。

| 产品能力 | 用户需求 | CampSpy 的产品价值 |
| --- | --- | --- |
| **扎营助手** | 双手忙于搭建或整理，希望少往返、少停手。 | 按用户交代的目标完成营地内的移动、取放与照明协助，让用户继续手上的工作。 |
| **游戏组织** | 想和同行者一起玩，希望活动容易发起、人人都能参与。 | 机器狗可以作为活动组织者、互动参与者或场上助手，降低集体活动的组织成本。 |
| **互动陪伴** | 想在休息和围坐时得到轻松、自然的互动。 | 通过对话、表情和动作回应露营者，让机器狗在完成任务后仍能参与营地生活。 |

**技术差异化在于技能迭代。** 营地的物品位置和作业条件经常变化。CampSpy 的训练方案用普通相机采集人的示范，通过仿真强化学习覆盖更多任务变化，再用实机反馈检验和修正技能。目标是让一项技能在多个经过验证的条件下复用，减少换个摆法就要重新调动作的工作。

## 方案架构

### 从用户意图到实机执行

```text
用户意图 → Agent 选择技能 → 检查执行条件 → Vbot / PiPER-X 执行 → 状态与结果反馈
               ↑                    ↑                              │
               └──────── RDK 视觉感知与目标状态 ────────────────────┘
```

| 层级 | 方案分工 |
| --- | --- |
| **感知** | RDK 在方案中承担视觉计算，解析目标、关键点和作业区状态，向任务层提供观测结果。 |
| **决策** | Agent 识别用户目标和活动模式，从已验证的技能中选择，并处理确认、取消与任务切换。 |
| **执行** | Vbot 承担移动与驻停，PiPER-X 承担取放。状态机协调移动、夹持和交付，记录完成或失败状态。 |
| **交互与保护** | 用语音和表情表达待命、执行、暂停和完成。通道受阻或执行条件不足时暂停，清障、确认并复查后恢复。 |

## 方案与实机表现

| 模式 | 实机演示 | 技术路径 |
| --- | --- | --- |
| 露营协助 | 将水递到用户手边、举灯照明 | Vbot 搭载六轴机械臂，由机械臂执行取放动作 |
| 光剑互动 | 随参与者姿态变化做出泡沫光剑格挡 | 相机采集动作 → 人体姿态识别 → 选择格挡动作 → 机械臂执行 |

团队在黑客松现场跑通了两种模式，以及演示的安全边界和容错流程。

## RDK 与 AI-native

光剑模式使用无穿戴动作采集。参与者改变动作时，视觉程序从相机画面中提取人体姿态，机械臂控制程序依据识别结果选择对应动作。现场可以让参与者改变姿态，观察机器人的回应。这条从视觉输入到动作选择的链路体现了 AI 在交互中的实际作用。

本次上传的 PiperX 源码快照使用 **RDK X5**：板端运行相机、人体姿态与手势识别、机械臂跟随和示教回放；Windows 指挥台通过 HTTP 获取视频与状态，通过 SSH 调度板端任务。机械臂使用 `can1`，配置为 1 Mbps。完整环境与端口说明见 [PiperX 部署说明](PiperX/README.md)。

## 仓库代码与本地复现

本仓库包含 **PiperX 机械臂实机源码**与早期「山友」本地软件原型。PiperX 为 2026-12-07 源码快照，包含 Windows 指挥台、RDK X5 板端程序、配置和示教录制数据。两套软件使用各自的启动方式。

## 目录

- [`PiperX/`](PiperX/)：机械臂源码快照，详见 [运行与部署说明](PiperX/README.md)。
  - `frontend/`：Node.js 指挥台服务、当前 `v2.html` 及旧版界面。
  - `rdk/piperx/follow/`：相机、姿态与手势识别、关节跟随、平稳结束、示教录制与回放。
  - `rdk/piperx/dualview/`、`rdk/systemd/`：双画面页面与 CAN 服务配置。
  - `SHA256SUMS.txt`：源码包内文件的 SHA-256 校验清单。
- `wevisone-live-pipeline/`：Python视觉/任务服务、RTMPose、HUD、本机操作页与测试。
- `companion-demo/`：小棘Node.js陪伴、语音、长期记忆及移动端源码。
- `SOURCE-PROVENANCE.json`：上游仓库及快照基线。

`wevisone-live-pipeline/` 与 `companion-demo/` 保持相邻目录，通过本机 HTTP 通信。仓库也保留原项目的应用示例和历史技术文档。

## PiperX 指挥台启动

Windows 端需要 Node.js 和 OpenSSH，`server.mjs` 仅使用 Node.js 内置模块，无需安装 npm 依赖。

1. 在运行副本的 `PiperX/frontend/server.mjs` 中，将 `DIR` 改为本机 `PiperX/frontend` 的绝对路径，并核对 `RDK_IP`、`S100_IP` 和 `SSH_KEY`。
2. 确认能通过 SSH 登录板子，且板端 SDK、模型、相机与 CAN 已按 [部署说明](PiperX/README.md)配置。
3. 从仓库根目录执行：

```powershell
Set-Location PiperX/frontend
node --check ./server.mjs
node ./server.mjs
```

打开 [本机指挥台](http://127.0.0.1:8096/)，查看双相机、任务状态、跟随及示教回放入口。指挥台按钮可调度实机动作，操作前确认机械臂作业区与设备状态。

源码包未包含模型权重、完整 SDK、系统镜像和黄金基线压缩包；板端需使用已有环境或另行安装所需资源。当前仓库中没有 `rdk/bpu-demo/` 和 `follow/models/`，模型与厂商样例路径见 [PiperX 部署说明](PiperX/README.md)。

## 山友本地原型启动

Windows PowerShell，Node.js 24、Python 3.12：

```powershell
npm --prefix companion-demo ci
python -m pip install -r requirements-core.txt
Copy-Item companion-demo/.env.example companion-demo/.env
```

在 `companion-demo/.env` 中填写自己的LLM_API_KEY、LLM_BASE_URL、LLM_MODEL。密钥只保存在本机，不提交Git。

```powershell
# 陪伴与长期记忆
.\start-shanyou.ps1

# 加入本机RTMPose姿态观察；首次运行先下载模型
Push-Location wevisone-live-pipeline
python -X utf8 -m tools.setup_pose
Pop-Location
.\start-shanyou.ps1 -Pose
```

打开 http://127.0.0.1:18765/companion ，选择视频或主动开启摄像头。纯本地模式持续运行到手动停止；视觉+云端完整模式需要原项目的Modal环境，并保留计算窗口限制。语音识别、合成和移动端使用各子项目单独的安装说明，不在上述基础安装中自动下载。

## 山友本地原型能力

- 陪伴对话、带来源的长期记忆、确认/拒绝、召回与遗忘。
- 视觉查找任务、候选/确认提示和HUD状态。
- RTMPose本地ONNX推理、17个人体关键点、骨架预览和目标选择。
- 多帧侧倾候选、去重与恢复判断、用户询问及未执行的停步请求。
- 摄像头、视频文件和外部COCO-17关键点输入。

以上是仓库中本地原型的能力范围。

## 山友本地原型验证

```powershell
npm --prefix companion-demo test
Push-Location wevisone-live-pipeline
python -X utf8 -m unittest tests.test_posture tests.test_pose_service tests.test_companion -v
Pop-Location
```

当前快照：原开发环境小棘179项检查通过；本源码副本复测为177项通过、2项因未包含语料和音频资源而跳过，无失败。姿态与接入28项定向检查全部通过，原开发环境真实RTMPose样例与浏览器视频上传链路已验证。原有Python全量测试仍有5个在未修改基线已复现的问题，包含Windows兼容性及旧断言，不能据定向通过声称全量回归全绿。

- [小棘接入说明](wevisone-live-pipeline/docs/xiaoci-integration.md)
- [RTMPose功能、阈值和限制](wevisone-live-pipeline/docs/posture-rtmpose.md)
- [小棘技术栈](companion-demo/TECH-STACK.md)

## 数据与来源

PiperX 源码快照包含配置、初始位与示教录制数据；`PiperX/SHA256SUMS.txt` 提供原始文件校验，子目录的 `.gitattributes` 保留文件字节，避免换行转换影响校验。

本仓库不包含 API 密钥、SSH 私钥、登录密码、个人聊天/记忆数据库、模型权重、node_modules 或本机运行日志。换电脑需重新安装依赖、下载模型并配置凭据；个人数据如需迁移应单独私下备份。

上游：[WeVisOne Live Pipeline](https://github.com/joejoy-oss/wevisone-live-pipeline)、[小棘](https://github.com/zhouwinter8-prog/xiaoj-wechat-companion)、[MMPose / RTMPose](https://github.com/open-mmlab/mmpose)、[rtmlib](https://github.com/Tau-J/rtmlib)。保留各项目现有来源与许可说明；本快照没有为第三方代码、资源或模型增加新的统一授权。

## 按需视觉讲解

新增用户点击触发的 VLM 场景讲解：单个调用、最新等待请求、取消和过期校验，使用独立的视觉模型配置。详见 [配置与接口](wevisone-live-pipeline/docs/vision-requests.md)。该入口不执行设备动作，原持续视觉查找模式保持原有调用方式。
