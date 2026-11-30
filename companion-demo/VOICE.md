# 本地语音输入

## 使用

打开聊天页，点击“语音输入”，允许本机页面使用麦克风。说完点击“结束录音”，识别后的文字会追加到原有草稿。可修改后再发送。录音最长 60 秒、最多 8 MB。

“取消”保留原草稿；离开聊天页、切换到后台或关闭页面会取消正在进行的录音/识别，关闭麦克风轨道。没有麦克风或浏览器不支持录音时，可以使用“音频文件”。文件也受相同长度限制。

## 处理位置

浏览器 MediaRecorder → 本机 Node 音频接口 → 持久 Python faster-whisper 进程 → Whisper base（CPU int8）→ 中文文字。

音频通过 localhost 传入本机内存，不写入录音文件、不写入日志，也不上传第三方 ASR。识别后的草稿只有点击“发送”才按普通聊天流程发给配置的大模型。普通草稿输入不自动播报；新增的“和小伴通话”模式会自动提交并用本机音色回答，详见 `VOICE-CALL.md`。

## 安装与复现

- Node.js 24+、Python 3.12。
- `npm run voice:install`：将依赖装到项目 `vendor/voice`，不修改全局 Python 包。
- `npm run voice:model`：下载 `Systran/faster-whisper-base` 的四个模型文件到 `models/whisper-base`。
- 重启 `npm start`，模型会在后台加载；界面显示就绪后可录音。

若默认网络无法访问，可使用清华 PyPI 镜像安装同名包，并设置 `HF_ENDPOINT=https://hf-mirror.com` 下载模型。当前模型版本与文件校验保存在 `models/whisper-base/manifest.json`，模型权重 SHA256 与官方文件页面一致：
`d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9`。

faster-whisper 固定为 1.2.1，PyAV 固定为 16.1.0，避免 PyAV 19 移除 `metadata_errors` 参数造成兼容问题。依赖包许可证随安装包保留。

## 验证与限制

`npm test` 验证草稿拼接、静音保留、类型限制和权限错误提示。

`node verify-voice.mjs` 使用 `data/voice-smoke.wav`（Windows Huihui 本机合成中文，不是用户录音）验证真实中文转写、静音、过长、损坏和错误媒体类型。测试音频约 5.25 秒。

麦克风本体和实际环境噪声仍需使用者实测。当前模型适合短句普通话，识别可能出现同音字、标点和简繁体差异，发送前可以修改。浏览器录音需要麦克风权限；部署到其他设备时需要 HTTPS。

参考：https://github.com/SYSTRAN/faster-whisper 、https://huggingface.co/Systran/faster-whisper-base 。
