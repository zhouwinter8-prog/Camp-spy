# BRAMBLE 小棘·陪伴乐园

Expo SDK 56 + React Native 0.85 + expo-router 客户端，已接入工作区内的小棘 Companion API。保留 Bramble 的日记、待办、闯关和成长体验；聊天回复、记忆来源与按住说话转写走真实服务端能力。

## Dependencies
- `expo-sqlite`：提供本机 localStorage/install polyfill 持久化
- `expo-audio`：原生聊天/日记录音及原生音频播放
- `react-native-svg`：Tab 图标、环形进度、折线趋势图自绘
- `expo-clipboard`：小队邀请码复制
- 聊天 API 使用平台 `fetch`，不在 App 包内配置或保存模型密钥

## Architecture
- `src/state/AppState.tsx`：唯一状态中枢。所有业务数据经 storage 快照恢复并在进入 state 前归一化；徽章达成条件集中在 Provider effects 内求值，页面只上报原始行为，达成后经 unlockQueue → UnlockToastHost 庆祝
- `src/services/companionApi.ts`：小棘 Companion API 客户端。默认 `http://127.0.0.1:8790/api/v1`，支持 `EXPO_PUBLIC_COMPANION_API_URL` 或应用内 API 地址配置；负责历史加载/清空、SSE 聊天、记忆检索与反馈、事件提及策略、录音转写、本地录音保存/回放和 ChatTTS 播放。密钥只由后端管理
- `src/services/agentEngine.ts`：本地分类辅助，不再生成聊天回答；用于待办提取及青少年危险信号 UI 兜底。用户可见的模型回答来自 `companionApi.ts`
- `src/types/index.ts`：ChatMessage 保存表情、记忆来源与 pending 状态；记忆来源可展开查看原话和时间，并反馈“现在变了/记错了/以后别主动提/忘掉”
- `src/state/AppState.tsx`：`replaceChats` / `updateChat` 用于恢复服务端历史和流式回复更新；聊天与 Bramble 日记、待办、闯关成长数据分开持久化
- 路由组 `(tabs)/(home|agent|journal|quest)`，底部顺序为首页/小棘/记录/闯关；账户页面在根级 `(account)`，由首页右上角入口进入
- `src/theme/index.ts`：teen/adult × light/dark 四套 ThemeTokens、Dynamic Type、统一间距和圆角；`IMAGES` 为 CDN 素材 URL
- 闯关星数/小队码存于 `(quest)/index.tsx` 导出的 `loadLevelProgress/saveLevelProgress`；关卡详情页复用该函数
- `src/data/quizzes.ts`：五套心灵测评题库与计分；结果存 AppState 并联动徽章成长

## Run and integration
- 在本仓库根目录启动小棘 API：`npm start`（默认 `127.0.0.1:8790`）
- 在本目录启动前端：Windows PowerShell 使用 `pnpm exec expo start --web --port 3015`，然后打开 `http://localhost:3015`
- 本机 Web 开发跨域仅放行 localhost/127.0.0.1 Expo 端口。移动真机不能把 `127.0.0.1` 当成开发电脑；真机接入需要配置电脑可达的受控 API 地址，生产环境还需要 HTTPS、身份认证和用户数据隔离
- 文本聊天是 SSE 流式模型调用，回复完成后自动请求本地 ChatTTS 合成，并提供逐条重播；播放可被下一次播放或离开聊天页停止
- 按住聊天麦克风会录音并调用本地 ASR，转写内容需由用户检查后发送；聊天页另有独立的实时语音通话入口
- 日记页“悄悄话”保存本机录音（Web IndexedDB / 原生文件），调用本机 ASR 生成文字记录，并支持本机播放和删除；录音不会上传云端
- 网页端实时通话已接入 Pipecat WebSocket / Silero VAD / Whisper / ChatTTS，并复用原小棘聊天、记忆和安全 API；开口打断可取消正在生成/播放的旧回复。Android/iOS 原生 PCM 采集适配仍待接入

## Lessons
- Tabs 的 tabBarIcon `color` 类型是 `ColorValue`，传给 SVG stroke 需 `String()` 转换
- Metro 禁止动态 require：useTheme 等 hook 里的模块必须顶层 import
- Animated 柱状波形不能用 `useNativeDriver:true` 驱动 height，transform/opacity 才可以
- AppStateProvider 必须挂在 `src/app/_layout.tsx` 包住整个 Stack
- iOS 权限文案需同时写入 `app.json` 与对应原生配置
- `BottomTabBarProps` 没有 segments 字段，自定义 tab active 判定使用 `props.state.routes[props.state.index].name`
- 宽屏响应式统一走 `useLayoutMetrics()`；正文限宽并居中
- 新页面遵守当前 `src/components/ui.tsx`、`src/theme/index.ts` 组件和 token 契约
- Skia 的 Web 预览自动降级半透明 tint；原生端需要原生依赖安装脚本成功
- Expo dev server 使用端口 3015；启动脚本含 Unix 环境变量语法，在 Windows 请使用上面的跨平台直接命令
