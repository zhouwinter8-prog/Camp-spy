# 小伴 App API 接入

聊天、语音、记忆、配置和陪伴模块可由独立客户端复用。移动端接口统一提供 `/api/v1` 前缀，沿用现有请求与响应结构：聊天通过 SSE 流式返回，实时通话通过 WebSocket 传输 PCM 音频。

## 接入边界

当前服务是单用户本机 Demo，只监听 `127.0.0.1:8790`，并限制 Host 与 Origin。适合本机联调，手机真机不能直接访问电脑的 `127.0.0.1`。不要把监听地址改成 `0.0.0.0` 作为临时解决办法：记忆、历史和设置目前共享同一个本地数据库，服务也没有账号鉴权。真机部署前需要 HTTPS、访问令牌、来源限制、数据隔离和部署方式；DeepSeek 等模型密钥继续只保留在服务端 `.env`。

`bramble-app/` 是接入该 API 的 Expo 客户端，保留 Bramble 的日记、待办、闯关和成长数据；小棘聊天使用 `/chat` SSE，完成后自动使用 `/tts` 的本地 ChatTTS 播报，消息可手动重播；历史与长期记忆分别使用 `/history` 和 `/memory-agent/*`，按住说话使用 `/voice/transcribe`。日记“悄悄话”录音保存在设备（Web IndexedDB / 原生文件），调用本机 `/voice/transcribe` 生成文字，可本机播放和删除。语音输入会先转成文字，仍由用户点“发送”才进入模型对话。客户端默认仅适用于同一台电脑上的 Expo Web 开发环境。

## 基础地址与能力发现

本机地址：`http://127.0.0.1:8790/api/v1`

启动后先调用 `GET /capabilities`。它会返回模型、语音输入、语音合成、实时通话、记忆和模块是否可用，不会返回 API 密钥。所有已有 `/api/...` 路由均可通过 `/api/v1/...` 调用；网页继续使用原路径。

## 聊天和对话历史

`POST /chat` 使用 `application/json`，返回 `text/event-stream`。客户端为每段对话生成 UUID，并在聊天、取历史和清空历史时复用。

```json
{
  "conversation": "7d1c8f7c-8af0-4d8d-a2e1-8f81c49699f4",
  "message": "今天有点睡不着",
  "mode": "listen",
  "activity": "companion",
  "agent": "companion"
}
```

SSE 使用标准 `event:` 与 `data:` 行。客户端至少处理 `state`、`strategy`、`expression`、`delta`、`music`、`done`、`error`。`delta` 的 JSON 形如 `{"text":"..."}`，按到达顺序追加文本；`done` 含表情、记忆来源和回复是否截断。取消请求时终止 fetch/流读取即可停止本轮生成。

- `POST /history`，JSON `{ "conversation": "..." }`，读取当前对话历史。
- `DELETE /history`，JSON `{ "conversation": "..." }`，清空该对话并执行记忆清理。

## 语音输入、播报和实时通话

- `GET /voice/status`：检查本地识别模型。
- `POST /voice/transcribe`：直接上传音频字节，`Content-Type` 使用 `audio/webm`、`audio/ogg`、`audio/wav`、`audio/mpeg` 或 `audio/mp4`，上限 8 MB。响应含 `text`、`duration`、`language`、可选 `emotion`。
- `POST /tts`：JSON `{ "text": "...", "style": "gentle", "expression": "soft" }`，以 SSE 返回音频分片和 `done`。客户端应按事件携带的编码格式解码，并按序播放。
- `GET /call/status`：检查 Pipecat、语音识别和通话参数。
- `WS /call/live`：实时通话。连接成功先收到 `ready`。客户端发送 16 kHz、单声道、PCM16 小端序音频，每帧 1024 字节；控制消息为 JSON，例如 `{"type":"mute","muted":true}`、`{"type":"playback","active":true}`、`{"type":"finish"}`。服务端推送 `speech-start`、`transcribing`、`transcript`、`input-status` 和 `error`。

音频输入、合成和实时通话使用本地模型；聊天回复由服务端配置的通用大模型生成。实时通话目前是单实例，一次只允许一个活动通话。

## 其他陪伴能力

| 能力 | 接口 |
| --- | --- |
| 个人记忆 | `GET/POST /memories`、`DELETE /memories/{id}` |
| 记忆管理与人物关系 | `/memory-agent`、`/memory-agent/search`、`/memory-agent/relationships`、`/memory-agent/events`、`/memory-agent/proposals`、`/memory-agent/confirm`、`/memory-agent/review`、`/memory-agent/feedback`、`/memory-agent/event-policy` |
| 情绪日记、目标、自我探索 | `/soul/...`（受模块开关控制） |
| 运行设置 | `GET/PUT /settings`、`GET/PUT /realtime` |
| 音乐 | `GET /music`、`GET /music/audio/{id}.ogg` |
| 共情语料 | `GET /empathy`、`POST /empathy/search` |
| 风险状态与演示 | `GET /safety/status`、`POST /safety/demo` |
| 专家角色 | `GET /agents` |

模块关闭时返回 `403`，忙碌冲突返回 `409`，未安装的本地模型返回 `503`。

## 联调顺序

先验证 `GET /api/v1/capabilities`、流式聊天、录音上传和 TTS 播放，再接 Pipecat WebSocket。原生客户端通常不受浏览器 CORS 规则限制，但仍受服务端 localhost Host 校验限制。

## 原生客户端 SDK

- Android Kotlin + OkHttp：`android-sdk/src/main/java/ai/xiaoban/CompanionClient.kt`，接入示例见 `android-sdk/README.md`。
- iOS Swift Package，最低 iOS 15：`ios-sdk/`，接入示例与音频职责说明见 `ios-sdk/README.md`。

两个客户端覆盖能力发现、聊天 SSE、历史读写、语音转写、TTS 分片和 Pipecat WebSocket。录音权限、音频采集与扬声器播放由宿主 App 的原生音频层负责。它们是可嵌入的客户端 SDK，不是完整 Android Studio/Xcode UI 工程。
