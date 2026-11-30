# iOS 原生接入

在 Xcode 中通过 File → Add Package Dependencies → Add Local… 选择 `ios-sdk`，最低部署版本 iOS 15。客户端使用 Apple Foundation/URLSession，不包含模型服务商 Key。

```swift
let client = try CompanionClient(apiBaseURL: URL(string: "https://your-host.example/api/v1/")!)
let capabilities = try await client.capabilities()
for try await event in client.chat(.init(conversation: conversationID, message: "今天有点睡不着")) {
    switch event.name {
    case "delta": render((event.json["text"] as? String) ?? "")
    case "expression": setFace((event.json["expression"] as? String) ?? "calm")
    case "done": showMemorySources(event.json["memorySources"])
    case "error": showError((event.json["error"] as? String) ?? "请求失败")
    default: break
    }
}
```

使用 `transcribe(audio:mimeType:)` 上传 AVAudioRecorder/AVAudioEngine 产生的录音文件。`synthesize(...)` 会异步返回 ChatTTS SSE 事件，解码 `audio` 事件中的 Base64 PCM16 分片并送入 AVAudioEngine 播放。实时通话使用 `makeRealtimeWebSocket()`，录制并重采样为 16 kHz 单声道 PCM16，再按每帧 1024 字节调用 `sendRealtimeAudio`；控制消息调用 `sendControl`。宿主 App 负责麦克风权限、AVAudioSession、回声消除、播放和打断 UI。

该目录是可嵌入 Swift Package，不含完整 Xcode 应用界面。服务端仍绑定 localhost；连接真机前需通过 HTTPS 域名和认证网关安全部署。
