# 随行助手 · WeVisOne Live Pipeline

面向眼镜界面的个人助手原型：接收文字、录音和视频，维护查找任务与记忆，并通过原生 HUD 显示回复、候选目标和提醒。

已接入小棘陪伴与长期记忆，包含本机操作页、来源与记忆确认。运行 `./start-xiaoci.ps1`，打开 http://127.0.0.1:18765/companion 。默认仅陪伴；已有视觉环境时用 `-Vision`。完整说明与验证范围见[小棘接入](docs/xiaoci-integration.md)。

新增本地RTMPose人体关键点与连续画面侧倾观察。运行 `./start-xiaoci.ps1 -Pose`，在同一页面选择视频或开启摄像头；首次迁移先运行 `python -X utf8 -m tools.setup_pose`。支持骨架预览、目标选择、持续侧倾询问和未执行的停步请求，尚未连接真实机器狗。详见[姿态能力与验证范围](docs/posture-rtmpose.md)。


## 应用（APPs）

我们实现的其他效果应用统一放在 [`APPs/`](APPs/) 目录下，例如游戏、炒菜辅助等应用。每个应用使用独立子目录，存放相关代码、资源和使用说明；后续新增的效果应用也放在这里。

## 当前架构

|部分|实现|
|---|---|
|共享大脑与视觉模型|Qwen3-VL-4B-Instruct，处理意图、文字类别、图标、精读和记忆问答|
|文字检测识别|PP-OCR mobile，读取1920原图，云端4核；两个独立识别器各2线程|
|语音识别|SenseVoice-Small，识别后进入与文字相同的大脑路径|
|状态与记忆|SQLite，保存任务、画像、实体、证据、对话和提醒|
|显示与交互|IrisView 原生 HUD，经 HTTP bridge 连接 Python 后端|

GPU角色共享一份Qwen3-VL权重和派发队列；模型固定revision，配置见`config.yaml`。不再并行使用WeVisOne视觉模型和独立Qwen3-4B。模型优先决定动作，代码检查协议、证据、确认和作用范围，失败时才使用规则兜底。

- [架构说明](ARCHITECTURE.md)
- [Bridge接口及模式行为](docs/bridge-api.md)
- [整合记录](INTEGRATION.md)
- [视频框选行为与当前限制](docs/video-target-boxes.md)



