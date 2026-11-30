# Android 原生接入

将 `src/main/java/ai/xiaoban/CompanionClient.kt` 加入 Android 工程，并添加 OkHttp 依赖 `com.squareup.okhttp3:okhttp:4.12.0`。客户端用 Kotlin + OkHttp，不把模型服务商 Key 放进 APK。

```kotlin
val api = CompanionClient("https://your-host.example/api/v1/")
api.capabilities { result -> /* 更新能力状态 */ }
api.chat(ConversationMessage(conversationId, "今天有点睡不着")) { event ->
    when (event.name) {
        "delta" -> renderDelta(event.json.optString("text"))
        "expression" -> updateFace(event.json.optString("expression"))
        "done" -> showMemorySources(event.json.optJSONArray("memorySources"))
        "error" -> showError(event.json.optString("error"))
    }
}
```

语音识别调用 `transcribe(audioBytes, "audio/wav", callback)`；录音由宿主 App 的 `AudioRecord` 或 MediaRecorder 实现，并在 AndroidManifest 与运行时申请 `RECORD_AUDIO`。`synthesize(...)` 按 TTS SSE 收取 24 kHz PCM16 分片，可送入 `AudioTrack`。`connectRealtime(...)` 返回 OkHttp WebSocket：发送 16 kHz PCM16 单声道的 1024 字节帧，并用 `sendControl(...)` 发送 Pipecat 控制 JSON。录音、回声消除与系统音频焦点仍由宿主 App 管理。

HTTP/SSE 回调运行在 OkHttp 后台线程；更新界面前应切回主线程。实时 WebSocket 通过 Pipecat 的 `ready` 消息确认连接成功。

Android 模拟器可先尝试主机映射地址，但当前服务仍绑定 localhost 且拒绝非 localhost Host，因此需在同机代理或完成 HTTPS 鉴权部署后才能连通；不要为测试直接开放无认证局域网监听。
