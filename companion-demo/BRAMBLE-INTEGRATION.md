# Bramble 前端与小伴 Demo 融合方案

## 结论

Bramble 是 Expo SDK 56 / React Native 的移动 App 前端，当前对话角色“小棘”由 `agentEngine.ts` 本地规则模拟；日记、待办、闯关、徽章、换装等页面由 `AppState` 和本机存储驱动。小伴 Demo 是本机 Node 服务，负责真实模型回复、记忆、安全策略、语音识别、ChatTTS 和 Pipecat 实时通话。

建议采用“保留 Bramble 的产品界面与成长玩法，接入小伴的陪伴能力服务”的方式。不要把两个项目的页面和数据库硬拼在一起，也不要把模型密钥放进 App。首期使用 Bramble 作为 Expo 客户端，小伴作为 API 服务；先做文字聊天和按住说话，再做流式语音与实时打断。

## 能力对应

| Bramble 现有部分 | 融合做法 | 说明 |
| --- | --- | --- |
| 小棘聊天页与气泡 | 保留页面，新增 `CompanionApi` 服务替换 `generateReply` | 服务器 SSE `delta` 逐段更新当前助手气泡；保留取消请求、错误和重试状态 |
| 成人/青少年版本、人格、回复长度 | 映射到 `/chat` 的 `mode`、`activity`、`agent`，并与服务端设置协商 | 前端人格不能覆盖服务端 Persona、安全与风险处理；映射值需要显式白名单 |
| 待办意图 | 先把模型结果显示为普通回复；检测到确认后的结构化 action 才调用 Bramble `addTodo` | 不应从模型自由文本直接猜测并落地待办 |
| 心情日记与趋势 | Bramble 保留日记 UI；用户明确授权后，独立写入小伴情绪日记接口或调用 `soul` API | 两端数据当前各自存储，不会自动同步 |
| 记忆伙伴 | 记忆列表改为小伴 `/memories`、`/memory-agent` 服务端数据 | 沿用小伴的来源、确认、拒绝、纠错和遗忘流程；Bramble 种子记忆只保留为演示数据并在正式模式隐藏 |
| 悄悄话 | 移除“录音只留本机”的模拟承诺；替换为真实录音上传 `/voice/transcribe`，或单独标注离线私密录音 | 当前实现只是计时和动画，不生成录音文件 |
| 语音回复 | 使用 `/tts` SSE 的 ChatTTS PCM 分片，由原生音频层解码播放；可先用 `expo-speech` 做系统音色降级 | TTS 服务端当前本地运行，需要服务端可达 |
| 实时通话 | 后续使用 `/call/live` WebSocket + 原生 PCM 音频采集/播放 | 必须重采样到16kHz、单声道、PCM16 little-endian，每帧1024字节；Expo 普通录音 API 不直接提供该 PCM 流 |
| 闯关、徽章、换装、账户、成长玩法 | 完整保留 Bramble | 这些是前端产品体验，和小伴服务端没有冲突 |

## 推荐接入结构

```text
Bramble Expo 页面
  ├─ AppState：日记、待办、成长玩法、本地 UI 偏好
  └─ CompanionApi（新建服务层）
       ├─ 能力发现与服务地址配置
       ├─ 聊天 SSE、取消、错误处理
       ├─ 历史同步与记忆来源控件
       ├─ 录音上传 / TTS 分片播放
       └─ 后续 Pipecat WebSocket
                 ↓ HTTPS + 用户认证
小伴 Node API（模型密钥、用户记忆、安全与专家逻辑留在服务端）
```

建议把会话 ID 作为 Bramble 新增的持久化字段；聊天消息以服务端历史为准，本机可以缓存展示，但要区分“缓存”与“已同步”。聊天气泡增加表情、来源记忆标签和结构化动作字段，不要把服务端返回的来源、动作和解释压扁成一段文本。

## 分阶段实施

1. **安全联调**：在 Bramble 新建 `src/services/companionApi.ts`，支持可配置 API base URL、`GET /api/v1/capabilities`、请求超时、SSE 行解析和 AbortController；先用模拟服务测试，不连接局域网开放端口。
2. **文字聊天**：替换 `generateReply()` 与固定延迟，创建/恢复会话 ID，处理 `state`、`strategy`、`expression`、`delta`、`music`、`done`、`error`；完成取消生成、重试及断网提示。
3. **记忆 UI**：接小伴记忆管理 API，将来源原话与时间显示在回复下；支持“记错了”“现在变了”“忘掉”“以后别主动提”等服务端动作。只在小伴服务端存在且明确授权时创建/更新记忆。
4. **按住说话**：用 Expo 原生录音生成音频文件，上传 `/api/v1/voice/transcribe`；识别文本回填聊天输入框，由用户点击发送。先不宣称“实时打断”。
5. **语音播报**：播放 `/api/v1/tts` 返回的 PCM 分片；处理播放队列、音频焦点、页面离开停止播放和系统音色回退。
6. **实时打断**：再实现 Android `AudioRecord`/`AudioTrack`、iOS `AVAudioEngine` 音频桥接与 echo cancellation，接 `/api/v1/call/live`；在真实设备上测回声、延迟和漏打断。

## 运行与网络边界

小伴当前服务只监听电脑 `127.0.0.1:8790`，并限制 Host/Origin。手机上的 `127.0.0.1` 指手机自身；Expo Go、真机或另一台电脑都不能直接访问电脑的 loopback。不要为了联调改成 `0.0.0.0`，因为当前数据库是单用户共享数据且没有账户鉴权。

安全的开发顺序是：先在同一台电脑的 Bramble Web 预览中通过能力发现接口联调；再为真机准备带 TLS 和认证的开发网关，或本机专用的认证隧道。服务端保留 DeepSeek 等模型凭据，App 仅持有短期用户会话令牌。正式多用户版本还需要按账号隔离聊天、记忆、设置和语音任务。

## 移植前应处理

- Bramble `AGENTS.md` 说明当前无 AI 后端，`agentEngine.ts` 是规则模拟。上线后应删除或显式标记离线演示回退，避免失败时悄悄回复假内容。
- 青少年安全提示目前由前端词表触发，不适合充当安全系统；保留 UI 展示，由服务端安全结果决定是否出现。
- 日记页称“录音只留在你的手机里”，当前录音组件并不保存真实音频。接云端转写后必须更新隐私文案和用户同意流程。
- `ChatMessage` 当前只定义 role/kind/text 等轻量字段；需增加 server message id、conversation id、时间、来源记忆、expression、action 和流式状态，并做旧缓存迁移。
- Supabase 依赖存在于清单，但当前说明称未接入 Meoo Cloud。融合时不要把 Supabase 与小伴 SQLite 当作同一个记忆库。
- ZIP 同时含完整 iOS 工程、`ios/.xcode.env.local` 和平台清单。移植时审查本地绝对路径、密钥和个人配置；不把隐藏的本机设置文件提交或打进发布包。

## 已有接口参考

接口契约见 [MOBILE-API.md](./MOBILE-API.md)：

- `GET /api/v1/capabilities`
- `POST /api/v1/chat`（SSE）与 `POST /api/v1/history`
- `POST /api/v1/voice/transcribe`
- `POST /api/v1/tts`（SSE PCM）
- `GET /api/v1/memories` 与 `/api/v1/memory-agent/...`
- `GET /api/v1/call/status`、`WS /api/v1/call/live`

原生 Android/iOS 网络 SDK 已在 `android-sdk/` 和 `ios-sdk/`，可参考请求和 SSE 处理；Bramble 是 React Native/TypeScript，不应直接导入 Kotlin 或 Swift SDK，应该将 API 契约移植成 TypeScript 服务层。
