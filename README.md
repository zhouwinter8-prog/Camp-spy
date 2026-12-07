# 营地搭子

地瓜机器人黑客松 2026 · Team 地瓜有一手 · 具身智能

营地搭子是一台由 Vbot 机器狗和六轴机械臂组成的双模式露营机器人。搭帐篷时，它能递水和举灯，充当露营者的「第三只手」。休息时，它能通过相机识别参与者的动作，用泡沫光剑回应。
![Uploading image.png…]()

## 项目问题

搭帐篷或固定装备时，露营者经常双手都忙着，腾手拿水或调整灯光会打断工作。休息时，营地也需要容易加入的互动。同一套机器狗和机械臂承担协助和陪伴两种任务。

## 方案与实机表现

| 模式 | 实机演示 | 技术路径 |
| --- | --- | --- |
| 露营协助 | 将水递到用户手边、举灯照明 | Vbot 搭载六轴机械臂，由机械臂执行取放动作 |
| 光剑互动 | 随参与者姿态变化做出泡沫光剑格挡 | 相机采集动作 → 人体姿态识别 → 选择格挡动作 → 机械臂执行 |

团队在黑客松现场跑通了两种模式，以及演示的安全边界和容错流程。

## RDK 与 AI-native

光剑模式使用无穿戴动作采集。参与者改变动作时，视觉程序从相机画面中提取人体姿态，机械臂控制程序依据识别结果选择对应动作。现场可以让参与者改变姿态，观察机器人的回应。这条从视觉输入到动作选择的链路体现了 AI 在交互中的实际作用。

RDK 的具体板卡型号、板端运行节点和板间分工待与实机部署记录核对。

## 仓库代码与本地复现

本仓库保留了早期「山友」本地软件原型的视觉、姿态识别与陪伴模块。以下步骤用于复现这些软件模块。现场使用的 Vbot 与机械臂部署步骤及版本仍待补录。

## 目录

- `wevisone-live-pipeline/`：Python视觉/任务服务、RTMPose、HUD、本机操作页与测试。
- `companion-demo/`：小棘Node.js陪伴、语音、长期记忆及移动端源码。
- `SOURCE-PROVENANCE.json`：上游仓库及快照基线。

两个子项目保持相邻目录，通过本机HTTP通信。也保留原项目的应用示例和历史技术文档；山友当前功能以本说明及下面的接入文档为准。

## 最短启动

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

## 当前能力

- 陪伴对话、带来源的长期记忆、确认/拒绝、召回与遗忘。
- 视觉查找任务、候选/确认提示和HUD状态。
- RTMPose本地ONNX推理、17个人体关键点、骨架预览和目标选择。
- 多帧侧倾候选、去重与恢复判断、用户询问及未执行的停步请求。
- 摄像头、视频文件和外部COCO-17关键点输入。

以上是仓库中本地原型的能力范围。

## 验证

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

本仓库不包含API密钥、个人聊天/记忆数据库、模型权重、node_modules、vendor或本机运行日志。换电脑需重新安装依赖、下载模型并配置凭据；个人数据如需迁移应单独私下备份。

上游：[WeVisOne Live Pipeline](https://github.com/joejoy-oss/wevisone-live-pipeline)、[小棘](https://github.com/zhouwinter8-prog/xiaoj-wechat-companion)、[MMPose / RTMPose](https://github.com/open-mmlab/mmpose)、[rtmlib](https://github.com/Tau-J/rtmlib)。保留各项目现有来源与许可说明；本快照没有为第三方代码、资源或模型增加新的统一授权。

## 按需视觉讲解

新增用户点击触发的 VLM 场景讲解：单个调用、最新等待请求、取消和过期校验，使用独立的视觉模型配置。详见 [配置与接口](wevisone-live-pipeline/docs/vision-requests.md)。该入口不执行设备动作，原持续视觉查找模式保持原有调用方式。
