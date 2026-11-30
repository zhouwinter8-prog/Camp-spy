# 小伴技术栈与功能地图

2026-11-30 随行助手接入：新增 wevisone.mjs 的独立传感器证据表、/api/wevisone/context 快照与 /api/chat 上下文；复用陪伴、长期记忆和确认机制，179项测试通过。详见 WEVISONE.md；本地源码已接入，未部署线上或连接真实眼镜。

2026-11-23 上线前检查：新增release-policy、授权与撤回状态、AI可见标识和使用提醒、受控网关限流/并发控制。监护流程/可靠年龄识别、内容审核、应急联系人、注销、正式合规文本及备案评估尚未完成；公开发布被标记为阻断。详见PRELAUNCH-REVIEW.md。

2026-11-23 原生微信小程序文字MVP：miniprogram/（WXML/WXSS/JS、wx.request分块SSE），复用Node/SQLite记忆策略和soul数据；微信code2Session服务端首绑+随机Bearer，与原Cookie网页并存。详见MINIPROGRAM.md，未宣称已微信真机或审核上线。

2026-11-23：记忆新增轻量价值准入与显式日期过期过滤，复用单次原子提取和SQLite，不增加模型/Agent/常驻服务。详见 MEMORY.md。

文字试用最新隔离：一人一码 + HttpOnly Cookie + 独立进程/SQLite/FTS记忆库，Bramble 本地数据按账号命名空间；五个用户 worker 上限，语音/向量模型/真实手机推送关闭。详见 USER-ISOLATION.md。

试用部署更新：3020 口令网关提供正式 Web 静态构建，API/WSS 指向专用 8791；数据保存 `.trial/data`，不读取开发数据。试用环境关闭真实手机推送并阻止通话抢占。

2026-11-22 增加口令登录的本机 HTTPS 试用网关（Node HTTP/ws + Cloudflare Tunnel），统一 API/SSE/WSS。见 TRIAL.md；当前共享单用户档案，不作为多人独立账号服务。

交付日期：2026-11-21。以下以现有源码为准，已实现不代表所有实际场景都经过验收。

## 架构地图

```mermaid
flowchart TD
 UI[Bramble Expo App：聊天 / 日记 / 待办 / 闯关 / 成长] --> API[API v1：HTTP + SSE]
 WEB[原有浏览器 Demo] --> HTTP[Node HTTP + SSE / WebSocket]
 API --> HTTP
 UI --> PCM[AudioWorklet 16kHz PCM]
 PCM --> TURN[Pipecat + Silero VAD + SmartTurn]
 TURN --> ASR[SenseVoiceSmall / Whisper 回退]
 ASR --> HTTP
 HTTP --> BUS[ExpertBus：安全与记忆]
 BUS --> POLICY[回应策略：倾听 / 安慰 / 梳理 / 行动 / 互动]
 POLICY --> LLM[DeepSeek / Chat Completions API]
 POLICY --> ALERT[可选危机提醒网关：确认的即时危险]
 ALERT --> PUSH[用户配置的手机推送渠道]
 LLM --> OUT[流式文字 / 来源 / 表情]
 OUT --> TTS[ChatTTS / 系统语音]
 OUT --> UI
 TTS --> UI
 HTTP --> DB[SQLite 原话与应用数据]
 DB --> MEMORY[后台 Memory Agent]
 MEMORY --> FACT[原子事实 / 确认 / 去重 / 关系 / 事件]
 FACT --> VECTOR[FastEmbed + Qdrant Local]
 VECTOR --> BUS
```

## 分层技术与入口

| 层 | 技术 | 实现入口 |
|---|---|---|
| 前端 | 原生 HTML/CSS、ES modules，无构建器 | public/index.html、app.js、style.css |
| 移动端前端 | Expo SDK 56、React Native 0.85、Expo Router | bramble-app/；保留 Bramble 的日记、待办、闯关与成长 UI，聊天/记忆/录音转写接 `/api/v1` |
| 后端 | Node.js 24、原生 HTTP、ws 8.23.0 | server.mjs，SSE 与 WebSocket |
| 模型 | 默认 DeepSeek deepseek-flash，兼容 Chat Completions SSE | llm.mjs、companion.mjs；目标账号需确认模型可用性 |
| 回应策略 | 本地规则、ESConv 思路 | response-strategy.mjs、emotional-support.mjs；控制长度、追问、建议、记忆和表情，不额外调用策略模型 |
| 专家协作 | 自建 AgentHub / ExpertBus | agent-hub.mjs；安全与记忆并行，按需任务角色，不是多个独立部署大模型 |
| 应用数据 | Node 内置 node:sqlite | data/companion.sqlite；聊天、配置、日记、目标、手动记忆 |
| 记忆数据 | 独立 SQLite 与后台任务队列 | memory-agent.mjs、data/memory.sqlite；原话与原子事实分层 |
| 向量召回 | FastEmbed 0.9.1、Qdrant Client 1.17.0 Local | vector-store.mjs、scripts/vector-worker.py；BGE-small-zh-v1.5，512 维，无独立 Qdrant 容器 |
| 声音理解 | SenseVoiceSmall、FunASR 1.4.14 | voice-emotion.mjs、Python worker；CPU 4 线程，同次推理输出文字及声音标签 |
| ASR 回退 | faster-whisper 1.2.1、Whisper base CPU int8 | voice.mjs、scripts/voice-worker.py |
| 实时通话 | Pipecat 1.16.0、Silero VAD、SmartTurn v3.2 | pipecat-live.mjs、public/pipecat-call.js、Python worker；自建本机 PCM 桥接，不是完整 WebRTC/RTVI 部署 |
| 合成 | ChatTTS 0.2.5、Torch 2.6.0 + CUDA 12.4 | chattts.mjs、worker、public/chattts-speaker.js；24kHz PCM、句级队列、缓冲与取消；通话固定使用 ChatTTS 原有男声音色。CosyVoice 女声尚未纳入 Demo 入口，后续单独接入 |
| 表情 | 白名单标签、CSS 电子眼神 | public/speech-expression.js；随实际播报联动，头部和触摸为网页模拟 |
| 进程通信 | stdin/stdout JSONL | Node 管理常驻 Python worker、超时与退出 |

## 产品能力与边界

| 功能 | 当前实现 |
|---|---|
| 陪伴 | 倾听、安静、一起想办法；伙伴个性与风格配置；模型仍可能不完全遵循策略 |
| 长期记忆 | 原话归档、原子事实、相似去重、近期/确认加权、高重要性确认、混合召回 |
| 记忆来源 | 回复下方展开原话和日期，更正/遗忘；不是所有生成句子的语义证明 |
| 人物关系 | 显式姓名、角色、项目及有限两跳检索；含糊指代确认，不保证全部身份和代词解析 |
| 事件连续性 | 汇报/面试/考试等事件的准备、进行、完成、取消；自然引用/提起才引用/停用；不追溯全部旧历史 |
| 通话 | 持续收音、停顿提交、开口/按钮打断、静音/挂断；外放/耳机/手动配置，回声仍可能误触 |
| 声音情绪 | 本轮候选标签和声音事件，可关闭；不形成长期人物结论，不单独触发风险警报 |
| 多模态 | 主动发送图片，短视频抽取 3 张关键帧；依赖服务商视觉能力，不是持续摄像头分析 |
| 陪伴空间 | 心情日记、七日分布、日常目标、相处偏好；主动共享记录才进入对应上下文 |
| 互动学习 | 文字游戏、创作、学习、思维练习、自我探索场景；不是完整课程或诊断测验 |
| 音乐 | 已配置雨声/海浪推荐、播放、定时停止；不是任意音乐平台或全曲库 |
| 风险支持 | 狭窄本地规则 + API 判断，页面保护性回应；可选提醒网关默认关闭，仅对明确当前即时危险发送脱敏 P1；不是临床评估 |

## 参考与待配置

KouriChat、EmoSoul、ESConv、Mem0、Graphiti/LangMem/GraphRAG 的部分思路在本项目中独立实现，没有安装这些完整框架作为运行依赖。来源见各模块文档。

EmpatheticDialogues、PsyDial、CRADLE-Dialogue 在原开发机用于数据准备、检索或评估；交付包只提供脚本和说明，不附语料。未训练或更新 API 模型权重。

真实电话/SIP、云端流式 ASR/TTS、数字人、硬件协议、多用户认证、远程部署、锁屏持续通话、完整虚拟社交网络仍待配置或开发。

## 数据与验证

原话归档与提取成可召回事实是两个环节。重要记忆等待确认；纠正、拒绝、遗忘和事件引用策略需要召回过滤。人物和事件需要用户来源，不能把助手猜测当作事实。

音频不写盘，但转写文字按正常对话存储，相关文字、记忆和声音线索交给配置的大模型 API；主动上传图像也交给模型服务。声音标签不单独持久化成个人档案。

本机测试基线 106 项。官方 5.62 秒示例的 SenseVoice CPU 推理约 557/494 毫秒，仅为示例耗时，不代表通话延迟或情绪准确率。尚未完成真实麦克风和跨操作系统的全面验收。迁移步骤见 MIGRATION.md。

## App 接入

融合的 Bramble 客户端源码位于 `bramble-app/`。Windows 本机开发：进入该目录执行 `pnpm install --frozen-lockfile`，再执行 `pnpm exec expo start --web --port 3015`；同时从项目根目录启动 Companion 后端。客户端默认请求 `http://127.0.0.1:8790/api/v1`，可用 `EXPO_PUBLIC_COMPANION_API_URL` 覆盖。语音输入是按住录音后上传本地 ASR 转写；持续全双工通话及 TTS 播报目前仍走原网页 Demo，尚未并入 Bramble 客户端。

原生真机不能通过手机的 `127.0.0.1` 访问开发电脑，当前后端也只监听回环地址且是单用户无鉴权 Demo。跨设备接入前须部署带身份验证和用户隔离的安全 API 服务，不要将本机端口直接暴露到局域网或公网。

移动端接口使用 /api/v1 前缀与 GET /capabilities 能力发现；聊天为 SSE，语音识别上传音频，TTS 为 SSE 音频分片，Pipecat 通话为 WebSocket/PCM16。android-sdk 提供 Kotlin/OkHttp 客户端，ios-sdk 提供 Swift Package。服务仍是单用户 localhost 原型，跨设备部署前需补 HTTPS、认证与用户数据隔离，详见 MOBILE-API.md。


2026-11-24 聊天成本控制：服务端Unicode输入上限1000字符，文字回复默认400/硬上限500输出Token，最近8轮完整对话（最多8000字符）及最多3条较早用户原话摘录；显式记忆最多3条各300字符。每用户独立SQLite按上海自然日预扣30次普通聊天尝试，重启持久化、同用户仅一个生成；失败/停止也计次，避免重复重试消耗。CHAT_DAILY_ROUNDS/CHAT_MAX_OUTPUT_TOKENS可配置。额度只拦聊天，不拦日记/目标。该额度是轮数配额，并非供应商实际Token用量或人民币账单硬预算；每轮后台记忆/安全调用仍可能产生额外Token。没有新增摘要模型调用。

2026-11-24 未成年人保护技术工作流：新增youth-protection.mjs（可信签名核验契约、一次性监护码、授权/撤回、服务端时长/夜间限制、监护概况与最少风险提示）、小程序pages/youth。新增保护回归；默认YOUTH_ENABLED=false，无真实核验供应商/前端核验回调或手机通知送达，不能宣称真实未成年人准入已完成；发布暂停保留。详见YOUTH-PROTECTION.md。已备份旧源码并同步云端保护代码，功能开关保持关闭；158项本机完整测试和21项云端保护/授权测试通过，公网页面200、未授权监护访问401、发布暂停503。

2026-11-30：新增emotional-continuity.mjs，接入近期情绪承接（独立6h期限）、已确认来源的抽取式长期摘录及修订失效、有限表达平滑。无额外模型调用或Python依赖；177项完整回归通过。仅更新源码仓库，未自动部署云端。详见EMOTIONAL-CONTINUITY.md。
