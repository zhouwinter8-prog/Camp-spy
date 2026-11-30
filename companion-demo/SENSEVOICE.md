# 本轮声音情绪标签

SenseVoiceSmall 通过本地 FunASR 1.4.14 识别语音，同时保留原始输出中的情绪与声音事件标签。文字识别与声音标签来自同一次推理；没有用文字关键词冒充声音识别，也没有生成未经校准的置信度数字。

链路：录音 / Pipecat 分句 → 本地 SenseVoiceSmall → 文字与标签 → 本轮陪伴策略 → DeepSeek 回复与已有表情、语音合成。模型加载失败、推理失败或超过 15 秒时使用原有 Whisper；回退结果不含情绪标签。15 秒是失败上限，不是交互延迟目标。模型使用 CPU 4 线程，避免与 ChatTTS 争用显存；真实通话仍需实测。

## 使用

- 刷新 Demo，录音识别后可看到“语音线索（可能）：…”；发出的语音消息下方也会显示。
- 通话通过相同接口传递声音标签。纯文字输入不标记为声音识别。
- “参考本轮声音情绪”复选框控制后续请求是否采用标签，选择保存在本机浏览器。关闭不会追溯修改已经生成的回复。
- 编辑转写文字、混合原有草稿或截断长文字时，不继续附带原音频标签，避免标签错配。标签不单独写入数据库，刷新后不恢复旧消息的标签。
- 标签仅是本轮候选线索，用户明确表达和纠正优先；不触发危险预警，不生成长期人物标签。它不解决回声、自动打断或 TTS 音色情绪问题。

## 安装与回退

`npm run sensevoice:install` 创建独立虚拟环境，复用已有 ChatTTS 环境的 Torch 等依赖（只读路径引用，不修改 ChatTTS 环境），安装新的 FunASR 依赖。该安装器针对当前 Windows/Python 3.12 工作区；移动目录后需重新运行安装器。

`npm run sensevoice:model` 从官方 ModelScope `iic/SenseVoiceSmall` 下载文件。文件版本与 SHA256 写入 `models/sensevoice-small/manifest.json`；下载完成且校验成功后才允许加载。模型代码采用已安装 FunASR，不启用远程代码执行。

设置 `VOICE_EMOTION=off` 并重启服务可使用 Whisper。默认在已安装时启用 SenseVoiceSmall；Whisper 始终保留。服务状态包含 `emotion.ready/loading/error`，加载失败不会伪造识别结果。

`node verify-sensevoice.mjs` 使用官方中文示例做本地推理检查，结果写入 `data/evaluations/sensevoice.json`。该检查不读取用户录音，不代表中文情绪分类准确率或真实通话流畅度验证。

参考：[SenseVoice 官方项目](https://github.com/QwenAudio/SenseVoice)、[官方模型](https://modelscope.cn/models/iic/SenseVoiceSmall)。
