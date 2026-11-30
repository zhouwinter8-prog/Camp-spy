# 迁移与继续开发

## 交付范围

包含全部第一方前后端代码、Python worker、测试、安装/下载/处理脚本、锁文件、配置模板和文档。不包含密钥、用户数据库、向量索引、日志、音频/截图、node_modules、vendor、模型权重和语料。原机器内容保持不变。

移动端 API SDK 也包含在源码中：Android 为 Kotlin/OkHttp，iOS 为 Swift Package。SDK 提供服务端传输封装，不包含完整移动 UI；真机访问需要另行部署安全可达的 HTTPS 服务。

没有擅自给项目增加开源许可。第三方依赖按各自条款使用，尤其 ChatTTS 权重 CC-BY-NC-4.0、代码 AGPL-3.0，不能据此假定可商业发布。来源与限制见各模块文档。

## 1. 最小文字核心

推荐 Node.js 24.22.1（已测）、本地能力使用 Python 3.12。早期 Node 24 可能不支持 --use-env-proxy，建议升级。解压进入 companion-demo：

```sh
npm ci
```

PowerShell 用 `Copy-Item .env.example .env`；Linux/macOS 用 `cp .env.example .env`。编辑 .env，填写 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL，也可用 DEEPSEEK_API_KEY 环境变量。Base URL 是 /chat/completions 之前的地址，模型名以目标账号可用性为准。

```sh
npm test
npm start
```

打开 http://127.0.0.1:8790 。首次启动创建 data。缺少模型时先开发文字、策略与记忆；语音和语义向量召回需后续安装。文字对话需要自己的 API Key。

## 2. 按层恢复能力：当前 Windows 路线

命令在项目根目录执行，先确认 python 为 3.12。依赖需要联网下载，不要复制旧机器的虚拟环境。

### Whisper 语音输入

```sh
npm run voice:install
npm run voice:model
```

重启后检查 /api/voice/status 的 ready。录音需要 localhost 或 HTTPS 和浏览器麦克风授权。

### 向量召回

```sh
npm run vector:install
npm run vector:model
npm run verify:vector
```

Qdrant 使用 Local 模式，无需容器。模型在 models，索引在数据目录 vectors。不要让多个服务同时写同一个本地索引。

### 通话与合成

```sh
npm run pipecat:install
npm run chattts:install
npm run chattts:model
```

ChatTTS 安装器针对 Windows/Python 3.12/CUDA 12.4，不能保证其他系统/硬件适用。可先在 UI 选择系统音色，但浏览器必须实际提供本机中文声音。仅安装 Pipecat 而没有识别模型不能完整通话。详见 PIPECAT.md、CHATTTS.md。

### 声音情绪

```sh
npm run sensevoice:install
npm run sensevoice:model
node verify-sensevoice.mjs
```

SenseVoice 安装器复用 ChatTTS 环境的 Torch，必须先建立该运行环境；还需要 Whisper 环境提供音频解码依赖。共享 .pth 在安装时写入当前路径，移动目录后重新运行安装器。默认 CPU 推理，失败回退 Whisper。VOICE_EMOTION=off 并重启可停用。

### 可选音乐与语料

```sh
npm run music:download
npm run dataset:download
npm run dataset:prepare
npm run psydial:download
npm run psydial:prepare
npm run safety:install
npm run cradle:download
npm run cradle:prepare
```

先阅读对应来源和许可：MUSIC.md、EMPATHETICDIALOGUES.md、PSYDIAL.md、SAFETY.md。上游地址和访问条件可能变化。部分 verify-*、tune:*、eval:* 会调用 API 或操作测试记录，不是纯离线测试；先用 npm test。

## 3. Linux/macOS 适配

文字核心先按第 1 步运行；完整音频链路尚未跨平台验收，需要实际调整：

| 项目 | 调整位置 |
|---|---|
| Python 通常为 python3 | npm 安装脚本及 VOICE_PYTHON、VECTOR_PYTHON、PIPECAT_PYTHON |
| Torch/CUDA/CPU/MPS | 按目标硬件创建环境；scripts/install-chattts.py 是 Windows 专用 |
| ChatTTS Python | 设置 CHATTTS_PYTHON 为目标 venv 的绝对路径；模型和 manifest 仍在 models/chattts |
| SenseVoice Windows 路径 | voice-emotion.mjs、verify-sensevoice.mjs 的 Scripts/python.exe、Lib/site-packages，以及 scripts/install-sensevoice.py 需改为目标环境路径 |
| 平台锁文件 | scripts/*-lock.txt 是当前环境快照；Windows 专用依赖需依据 requirements 在目标系统重新解析并锁定 |
| 无头服务端 | 收音与播放由浏览器提供；服务器不会自动提供浏览器本机中文音色 |

不要跨平台复制 vendor、node_modules 或 Python venv。此包提供可开发源码，不声称完整语音链路已跨平台一键部署。

## 4. 配置与个人数据

| 环境变量 | 用途 |
|---|---|
| LLM_API_KEY / DEEPSEEK_API_KEY | 服务端模型凭据 |
| LLM_BASE_URL / LLM_MODEL | 基地址与模型名 |
| PORT | 默认 8790 |
| COMPANION_DATA_DIR | 自定义应用数据根，建议绝对路径 |
| VOICE_PYTHON / VECTOR_PYTHON / PIPECAT_PYTHON | 对应 Python 可执行文件 |
| CHATTTS_PYTHON | 自建 ChatTTS 环境 |
| VOICE_EMOTION=off | 停用 SenseVoice |
| MEMORY_VECTOR_ENABLED=false | 停用向量检索 |

源码包以空白数据启动。若要迁移个人记忆，先停止原 Node 服务及 Python worker，再对实际数据目录做独立私有备份，包含 SQLite 主文件及仍存在的 WAL/SHM，复制期间保证无写入。不要只复制运行中的 .sqlite 主文件。目标服务停止后还原，保留原备份，在副本中验证。

向量索引可在相同版本间迁移，或保留原话/事实库后按现有同步逻辑重建。检查召回、来源和隐私过滤，不能只检查文件存在。不要把私有数据提交进代码仓库。

## 5. 开发与验收

1. server.mjs、llm.mjs、public/app.js：接口与流式 UI。
2. response-strategy.mjs：陪伴策略；声音标签不能直接变成用户事实。
3. memory-agent.mjs、relationship-memory.mjs、event-memory.mjs：记忆、来源、关系与事件。
4. pipecat-live.mjs、public/pipecat-call.js 与 Python worker：通话；chattts.mjs：合成；voice-emotion.mjs：情绪线索。
5. 先 npm test，再用公开/合成音频验证模型，最后测试本人浏览器的收音、播放、误打断、挂断和标签关闭。

远程部署需认证、用户隔离、HTTPS/WSS、来源白名单和代理超时配置。当前仅 loopback 监听，并校验 localhost Host/Origin，不能只改监听地址就公开。硬件需新增设备协议；/api/chat SSE 不是正式设备总线。
