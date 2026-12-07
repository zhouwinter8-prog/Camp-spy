# 营地特工 CampSpy

![CampSpy 营地特工封面 · 山野为营，触达无界。](assets/campspy-cover.jpg)

<p align="center"><strong>露营时的第三只手，休息时的互动伙伴</strong><br>
Team 地瓜有一手 · DDC2026 决赛项目</p>

<p align="center">
<a href="#产品定义">产品定义</a> ·
<a href="#决赛实机演示">实机演示</a> ·
<a href="#技术方案">技术方案</a> ·
<a href="#仓库代码与本地复现">开发与复现</a>
</p>

## 产品定义

**CampSpy 是一款面向结伴露营者的四足营地机器人。** 它由 Vbot 机器狗搭载 PiPER-X 六轴机械臂组成，能在营位内随行，也能伸手取放。搭帐、整理装备时，它可以把水递到手边、举灯照明。休息时，它用随行和动作互动加入营地活动。

### 用户场景与核心价值

| 场景 | 用户遇到的问题 | CampSpy 提供的价值 |
| --- | --- | --- |
| **扎营协助** | 双手忙着固定帐篷或整理装备，拿水、找灯容易打断手上的活。 | 从地面夹取物品并递到手边，或举灯照亮作业位置，让露营者继续手上的工作。 |
| **营位随行** | 同伴在营位内穿梭，协助设备需要随人移动到合适的位置。 | 四足底盘跟随参与者移动，把机械臂带到需要协助的位置。 |
| **休息互动** | 大家想找点轻松的活动，希望随时加入。 | 机器人可以参与泡沫光剑互动，根据人的姿态改变格挡动作，让参与者直接影响游戏过程。 |

## 决赛实机演示

| 实机项目 | 现场展示 |
| --- | --- |
| **夹取与递送** | 机械臂从地面夹取物品并递给参与者，另展示举灯照明。 |
| **机器狗随行** | Vbot 在现场跟随参与者移动。 |
| **光剑互动** | 相机识别参与者姿态，机械臂选择相应的泡沫光剑格挡动作。 |

决赛演示在限定场地和人员站位下完成。下一步将验证不同光照、更多尺寸和形状的物品，以及重复运行时的完成率与异常恢复表现。

## 技术方案

### 从人体动作到机器人执行

1. **无穿戴采集**：相机采集画面，视觉程序提取人体姿态与手势。
2. **识别与重定向**：将人的动作映射到机器人可执行的任务或关节动作。光剑模式根据参与者的姿态选择格挡动作。
3. **实机执行与反馈**：Vbot 负责移动与驻停，PiPER-X 负责夹取、递送和互动动作。操作者通过指挥台查看双相机画面、任务状态及执行日志。

### RDK X5 与技能迭代

| 模块 | 分工 |
| --- | --- |
| **RDK X5 板端** | 运行相机、人体姿态与手势识别、机械臂跟随和示教回放。通过 `can1` 控制机械臂，速率为 1 Mbps。 |
| **Windows 指挥台** | 通过 HTTP 获取视频和状态，通过 SSH 调度板端任务。部署配置见 [PiperX 部署说明](PiperX/README.md)。 |
| **技能训练路线** | 以无穿戴示教采集数据，通过质评与动作重定向整理样本，后续结合仿真强化学习和实机反馈，探索技能在不同物品和场地条件下的复用。 |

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
