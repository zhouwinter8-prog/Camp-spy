# 换电脑 / 换账号继续开发

2026-11-30：已与相邻 wevisone-live-pipeline 完成本地陪伴/记忆接入。视觉证据与个人原话分表，任务执行状态独立，支持记忆确认、召回、遗忘及视觉删除同步。启动入口为相邻项目 start-xiaoci.ps1；小棘179项测试通过，真实模型隔离问候通过。详见 WEVISONE.md。未自动部署云端、未验收真实眼镜或麦克风。

2026-11-23 本机环境配置：新增mini:doctor/prepare/dev/package及start-mini-dev.cmd，生成隔离的.mini-dev副本用于127.0.0.1:3030联调，正式客户端仍HTTPS-only。已安装并打开腾讯签名有效的微信开发者工具2.02.2609231，CLI服务端口仍关闭；本人首次扫码与模拟器/真机验收待完成。工具二进制和开发副本不提交。详见LOCAL-ENVIRONMENT.md。

2026-11-23 云端部署准备：deploy/ubuntu提供2核2GB文字版systemd/Caddy/环境模板，默认暂停公众新登录和聊天；目标IP/SSH/域名未提供，尚未执行云端变更。scripts/package-mini-release.py生成不带密钥/运行数据的前后端部署源码包。TRIAL_MAX_WORKERS可配置并限制在1至5，Ubuntu模板先取2。正式上线仍以PRELAUNCH-REVIEW.md阻断项为准。

2026-11-23 上线前安全预检：AppID已配置。后端恢复默认loopback与精确Host/Origin；网关增加授权、模型独立同意/撤回、用户/全局并发及限流、异常边界；小程序增加AI标识和使用提醒。面向成年人和未成年人的最终目标不变，当前监护/未成年保护未完成而阻断真实未成年登录，不以自报成年替代年龄识别。133项测试通过，根生产依赖audit已知漏洞0；未进行真实微信/云端渗透。`npm run release:check`明确不通过，详见PRELAUNCH-REVIEW.md。

2026-11-23 小程序适配：新增 miniprogram 原生文字MVP（聊天/SSE/来源与确认/云端日记和目标/称呼/登录），mini-auth.mjs 为试用网关增加微信首绑+Bearer认证，实际openid/session_key仅服务端。未提供真实AppID/AppSecret，真实微信登录/编译器/真机/上线尚未验收；详见MINIPROGRAM.md，`npm run mini:test`不调用付费模型。

2026-11-23 小升级：新增 memory-value.mjs，现有记忆提取同时标记长期价值/持续类型，SQLite 旁表保留策略；临时琐事仅归档，明确阶段截止日期到期后不再跨会话召回。保留确认与来源过滤、不新增提取调用次数，122项离线测试通过。详情 MEMORY.md。修改时原本机/试用监听服务均未运行，未对在线服务宣称已部署；下次启动加载新逻辑。

2026-11-22 用户隔离：试用站改为独立邀请码与 Cookie 绑定账号，网关 lazy spawn 每人独立后端/数据目录，旧共享口令停用。本地 storage/IndexedDB 按账号命名空间；试用只开放文字，停用每用户向量模型和语音进程，保留 FTS 原子记忆。发放文件与验证详见 USER-ISOLATION.md。

2026-11-22 试用站加固：gateway 改为直接服务 `bramble-app/trial-dist` 正式构建，专用后端 8791 使用 `.trial/data/` 隔离开发数据，试用关闭真实通知并拒绝抢占已有通话。公网静态页面/忙碌错误、PCM 转写与打断、ChatTTS 音频已验证；手机实机端到端录音播放仍待验收。

2026-11-22 新增本机 HTTPS 受控试用入口：`scripts/trial-gateway.mjs`、`scripts/start-trial.ps1`，配置与限制见 TRIAL.md。仍是共享单用户数据，未实现多用户隔离；HTTPS 客户端改为同源 API/WSS，移除前端 Bark 密钥。

## 2026-11 危机手机提醒接口

- 已加入 `crisis-alert.mjs`，对接附件网关 `POST /v1/incidents`；默认关闭，不会在当前 Demo 向手机发送真实消息。
- 仅 `confirm + ongoing + immediate` 触发 P1，payload 不带对话文本、证据、姓名或位置；使用幂等键并依赖网关去重窗口。
- 启用前需运行网关、设置强 API Key、配置真实推送渠道，并确认用户选择启用和接收者同意。五项服务端环境设置见 `.env.example` / `SAFETY.md`；修改后重启 API。
- `/api/safety/status` 仅返回配置状态，不暴露密钥。聊天卡片报告“受理/失败/去重”，受理不等于手机送达或阅读。
- 已新增3项通知策略测试；完整 `npm test` 117项通过。未用真实手机或外部通知渠道发送测试消息。

App API 接口入口见 MOBILE-API.md：`/api/v1` 复用现有服务端路由，并新增 `GET /capabilities`。Android Kotlin/OkHttp SDK 在 `android-sdk/`，iOS Swift Package 在 `ios-sdk/`。服务仍仅限 localhost；SDK 已覆盖接口传输层，完整移动 UI、真机联网部署、账号鉴权和用户数据隔离尚未完成。

快照日期：2026-11-21。项目原路径无需保留，源码从项目位置计算路径。当前原型运行于 Windows、Node 24.22.1、Python 3.12；RTX 4060 Laptop 8GB。新机器不需要同名 Windows 用户或相同盘符。

## 新电脑最短路线

1. 安装 Node.js 24.22.1 与 Python 3.12（含 py launcher），解压源码到任意自己可写目录。
2. 双击 setup-windows.cmd，建立文字核心。自己的 API Key 填入 .env，密钥不在交付包里。
3. 运行 `setup-windows.cmd --full` 恢复语音、向量、ChatTTS 和声音情绪；默认 CPU。兼容 NVIDIA/CUDA 12.4 驱动可用 `--full --flavor cu124`。完整安装需要联网下载大文件。
4. 运行 `npm run doctor` 查看缺项，双击 start.cmd 启动。
5. 可选研究语料和音乐按 MIGRATION.md 下载。个人对话/记忆需单独私有备份迁移，源码包默认空白。

## 换开发账号

在新账号中打开解压后的项目目录，发送：“请先阅读 AGENTS.md、HANDOFF.md、TECH-STACK.md 和 MIGRATION.md，检查 npm run doctor，继续开发小棘。”

这些文件提供架构、约束与入口，不能自动迁移旧平台聊天、账号权限或 API 余额。模型 API Key、代理设置和账户权限在目标账号重新配置。若只是换 Codex 账号而继续使用同一台机器、同一项目目录，源文件和本地 data 不会因为账号变化自动消失，仍应做好独立备份。

## 当前基线

- 原开发环境 106 项测试通过；纯源码环境 104 通过，2 项因未附音乐/数据集跳过。
- SenseVoice 已接入，公开示例推理约 0.5 秒；不是情绪准确率或实际通话验收。
- 本地记忆含原话、原子事实、确认与去重、向量召回、来源控制、轻量人物关系和事件连续性。
- 专家协作是本机模块与总线；Mem0/ESConv 等主要是参考，不是完整框架移植。
- 通话当前固定使用 ChatTTS 男声音色；CosyVoice 女声入口暂缓，后续再单独接入。
- 原网页 Demo 与 Bramble 网页版均已连接本机 Pipecat 实时语音链路。Bramble 小棘聊天页右上角“☎ 通话”接通后，Web AudioWorklet 以 16kHz PCM 经 WebSocket 发送，Pipecat/Silero 做语音段检测，Whisper 转写后调用原小棘聊天/记忆/安全 API，ChatTTS 按回复句子播报；开口时取消旧回复并支持手动打断、静音、说完和挂断。Android/iOS 原生低延迟 PCM 采集尚未接入，实时语音仅已在网页端闭环。
- 真实电话、硬件协议、多用户公网部署、锁屏持续通话尚未完成。

## 常见恢复问题

- Python venv 不可可靠跨机器搬运；在目标机重新安装。SenseVoice 的共享 Torch 路径由安装器按新目录生成。
- 不复制旧 .env 里的 VOICE_PYTHON 等绝对路径、HTTP_PROXY 和 HTTPS_PROXY；按新环境设置。
- 没有 GPU 时可选 CPU 安装，但 ChatTTS 合成可能慢；系统中文音色是另一选择。
- 不将 CPU 运行、空数据启动或测试通过表述为“所有硬件上无缝”。恢复后仍需本人授权麦克风并检查声音与打断。
# 2026-11 通话延迟与回复体验

- Smart Turn 未判定结束时额外等待从2秒缩到800ms；VAD正常的650ms静音端点不变。
- 语音通话上下文限制最近8条消息、9000字，仍保留记忆检索；通话系统指令要求先回应具体话、少套话和少追问。
- 通话的“检查麦克风与打断”中新增 ASR 用时、模型首字和首次播报耗时，便于用真实设备定位瓶颈。ASR耗时从服务开始识别计，不含用户停顿和VAD端点等待。
- 目前在运行的 8790 后端与 3015 前端需重新加载这些源码更改后，计时与等待调整才生效；测试不应被描述为讯飞/DeepSeek云端实测。

# 2026-11 系统提示词模板

- 新增 `SYSTEM-PROMPT-TEMPLATE.md`，可直接作为模型 system 消息的中文模板。
- 模板覆盖人设与关系边界、六类合法表情标签、listen/quiet/solve 三种互动模式、语言风格、知识与记忆引用、危机优先回应和发送前检查。
- 使用时由服务端替换 `{{...}}` 占位符；知识库仍是本地检索与提示注入，不代表 API 模型权重已训练。

2026-11-24：补齐六个页面 index.json 修复页面注册空白；小程序首页迁入 Bramble 森林色板、原生 WXSS 小木屋与快捷入口，全局卡片/聊天/空状态统一风格。Expo 页面不能直接在 WXML 运行，本次为原生视觉迁移，闯关/换装/徽章完整交互未在本次恢复。AppSecret 仍待安全填写，真实微信登录未验收。

模拟器发现并修复原有 wx:if 裸字符串恒真、记忆页逻辑运算符错误转义；编译首页无红色错误。npm test 135项通过。本地3030网关/mini/legal返回200。

2026-11-24：微信登录默认无需邀请码，服务端仅在code2Session验证成功后事务创建UUID独立账号，SQLite持久绑定身份；旧账号绑定保留，开发邀请码入口仍需显式开启。AppSecret未配置时不会绕过微信验证。

底部导航补齐本地PNG图标与选中态（房屋/对话/书本/账号），复用Bramble语义与色板；原Expo使用系统符号，微信无法直接使用，现提供可重建原生PNG资产。开发准备与部署打包脚本均包含PNG，避免换机图标丢失。当前第四项仍是账号，并未伪装成尚未迁移的闯关。

2026-11-24 聊天成本控制：服务端Unicode输入上限1000字符，文字回复默认400/硬上限500输出Token，最近8轮完整对话（最多8000字符）及最多3条较早用户原话摘录；显式记忆最多3条各300字符。每用户独立SQLite按上海自然日预扣30次普通聊天尝试，重启持久化、同用户仅一个生成；失败/停止也计次，避免重复重试消耗。CHAT_DAILY_ROUNDS/CHAT_MAX_OUTPUT_TOKENS可配置。额度只拦聊天，不拦日记/目标。该额度是轮数配额，并非供应商实际Token用量或人民币账单硬预算；每轮后台记忆/安全调用仍可能产生额外Token。没有新增摘要模型调用。

2026-11-24 模拟器性能：聊天页初始渲染与会话显示限制最近60条（不删除历史），流式120ms合并仅更新末条text路径，避免全列表setData及双次滚动；重复终帧不刷新。本机.mini-dev关闭编辑热重载，修改后手动编译。观察到微信工具33进程工作集合计约5.3GB，不等于33个窗口或5.3GB独占物理内存，未直接终止用户工具。

记录页模拟器实查可渲染，未登录时没有账号数据。新增显式登录入口、独立加载/错误重试/空记录状态，未登录不再请求账号日记；编辑草稿仍可使用，保存需登录。未声称已恢复账号旧数据或完成真实微信登录。

2026-11-24 边界检查：session()自动清理过期/损坏会话；请求及流式结束核对token而非仅userId，旧401不清除新凭证；聊天页面生命周期版本隔离迟到历史/流式/取消收尾；聊天、日记、目标草稿按账号切换清理。新增登录续期竞争、离页取消、草稿隔离回归。真实AppSecret/云端/真机仍未验收。

2026-11-24 视觉对齐：复用Bramble theme IMAGES.cabin原插画，打包为本地assets/illustrations/cabin.jpg（来源为原工程CDN，发布前仍需确认素材使用权）；替换临时几何小屋，恢复图上信息下卡片结构、原首页问候、聊天快捷话题及记录/记忆入口。原生系统玻璃导航不能直接移植，未声称像素级一致；未加入无后端的语音/闯关占位按钮。

2026-11-24 配色统一：新增theme.wxss集中原Bramble森林浅色语义色；页面、卡片、输入、聊天气泡、标签复用CSS变量，原生switch/slider改accent，导航背景/tab文字同步，添加原配色静态低强度光晕。当前适配森林浅色，并非已迁入原版四主题切换。

2026-11-24 云端首次部署：通过用户在Workbench添加的专用ED25519公钥连接，核对截图服务器指纹。Ubuntu现有宝塔/Nginx/Redis/Java业务保留；独立/opt/xiaoj源码、/opt/xiaoj-runtime/node-v24.22.3-linux-x64（官方SHA256通过）、/etc/xiaoj/runtime.env（root:xiaoj 0640），xiaoj低权限systemd开机自启、仅127.0.0.1:3020，单worker、650MB资源上限。DeepSeek凭据已服务端配置，未做真实付费调用；AppSecret仍空。22项远端回归通过，/mini/legal=200、发布暂停登录=503、原Java服务active。尚未改公网反代、DNS、小程序正式apiBase或安全组；需域名及备案确认、微信AppSecret、上线阻断项处理后联调。密钥私钥与环境文件均未入仓库。

2026-11-24 域名接入：用户授权soothing.xin子域名后新增xiaoj-api A记录。已配置https://xiaoj-api.soothing.xin与独立宝塔Nginx站点，保留其他站点，proxy_buffering off支持SSE；Let's Encrypt证书及Certbot续期hook就绪。正式miniprogram/config.js改云端HTTPS；.mini-dev保持本地。公网健康200/HTTP跳HTTPS/暂停登录503已验证。微信AppSecret、平台request合法域名和发布阻断项待完成。

2026-11-24 用户要求切云端：新增npm run mini:cloud，将当前.mini-dev复制为正式HTTPS配置，关闭开发邀请码及本地HTTP；此次已执行，urlCheck开启（微信平台需登记request域名）。不复制或迁移本地账号/日记，云端按微信身份新建或恢复。mini:dev仍明确切回本地并启动3030；仅换客户端不会解除云端发布暂停。

2026-11-24 未成年人保护技术工作流：新增youth-protection.mjs（可信签名核验契约、一次性监护码、授权/撤回、服务端时长/夜间限制、监护概况与最少风险提示）、小程序pages/youth。新增保护回归；默认YOUTH_ENABLED=false，无真实核验供应商/前端核验回调或手机通知送达，不能宣称真实未成年人准入已完成；发布暂停保留。详见YOUTH-PROTECTION.md。已备份旧源码并同步云端保护代码，功能开关保持关闭；158项本机完整测试和21项云端保护/授权测试通过，公网页面200、未授权监护访问401、发布暂停503。

2026-11-25：新增 ALIYUN-CONNECTION-README.md，覆盖独立SSH密钥、主机指纹、当前服务器路径、只读检查、微信凭据隐藏输入及登录阻塞；不包含密钥，不改变云端配置。

2026-11-26：复核外部AI接入报告。微信凭据通过、发布开关实际false、DeepSeek最小生成200（45tokens）；仅修正本地/生成工程AppID为wx07c9f76ff74896f7和模板，未变更服务器开关。报告中Cookie token契约不符；另一份17页面前端源码待提供，真机登录未验收。见AI-CONNECTION-AUDIT.md。

2026-11-26：原17页面前端解压为miniprogram-park，接入已部署云端微信登录与流式聊天，不用规则回复兜底；成长数据本地按账号隔离，语音仍未接。npm run mini:park准备.mini-dev（实际目录为.mini-dev）；真机编译与预览仍需执行。见miniprogram-park/README.md。

2026-11-27：已修复并部署会话ID下划线校验及空images数组误拒绝；165项本机回归、7项云端回归通过，隔离数据真实DeepSeek聊天200/delta/done/历史2条。备份路径与细节见SESSION-FIX-20261127.md。未改密钥、用户数据或开放开关。

2026-11-27：按用户要求停用对话预警层，CONVERSATION_SAFETY_ENABLED仅显式true启用，默认关闭。关闭时跳过风险Agent、safety SSE、固定危机话术、预警写入和通知；历史不返回旧safety字段，原始记录不删除。模型自身安全行为不受此开关控制。165项回归通过，已备份源码部署云端并重启；不改鉴权/隔离/额度。

2026-11-30：新增emotional-continuity.mjs，接入近期情绪承接（独立6h期限）、已确认来源的抽取式长期摘录及修订失效、有限表达平滑。无额外模型调用或Python依赖；177项完整回归通过。仅更新源码仓库，未自动部署云端。详见EMOTIONAL-CONTINUITY.md。
