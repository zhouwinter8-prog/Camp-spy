# 小棘 · 陪伴 Agent Demo

阿里云运维入口：[连接服务器指南](ALIYUN-CONNECTION-README.md)。

**17页面原界面云端版：[miniprogram-park/README.md](miniprogram-park/README.md)，运行 `npm run mini:park` 准备开发者工具工程。仓库旧zip仅是历史快照。**

当前简版微信小程序入口为 `miniprogram/`，原 Bramble 前端为 `bramble-app/`。部署与配置见 [MINIPROGRAM.md](MINIPROGRAM.md)，公开发布阻断项见 [PRELAUNCH-REVIEW.md](PRELAUNCH-REVIEW.md)，版本维护见 [GIT-WORKFLOW.md](GIT-WORKFLOW.md)。本仓库不包含密钥、用户数据或运行环境，不会自动发布小程序。

独立的本机原型，不依赖 KouriChat 代码。交付快照：2026-11-21。使用 Node.js 24.22.1，先执行 `npm ci`；本地语音功能另需 Python 与识别模型。

**交付入口：[技术栈与功能地图](TECH-STACK.md)、[迁移与继续开发](MIGRATION.md)。** 发布包附 `SOURCE-MANIFEST.json` 文件清单和校验值。源码包不包含个人数据、密钥、已安装依赖、模型与语料。

可直接复制的角色系统提示词模板见 [SYSTEM-PROMPT-TEMPLATE.md](SYSTEM-PROMPT-TEMPLATE.md)，包含人设、标签协议、互动方式、语言风格和危机优先规则。`{{...}}` 占位符由服务端在每轮注入。

现有公开知识资产可用 `npm run knowledge:package` 打包到上级 `交付/`：包含 EmpatheticDialogues 共情语料、PsyDial D4 心理支持对话、CRADLE-Dialogue 危机预警数据，以及对应的本地检索、回应策略和安全规则实现。该包不包含个人聊天、向量索引、密钥或模型权重，也不代表已训练 API 模型。

## 启动

双击 `start.cmd`，或在本目录运行 `npm start`。打开 http://127.0.0.1:8790 。

自动读取已有 `DEEPSEEK_API_KEY` 环境变量。也可以复制 `.env.example` 为 `.env`，填写 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` 后重启。API 地址填写 `/chat/completions` 之前的基地址，支持 Chat Completions SSE 兼容服务。密钥只由服务端读取。

## 范围

最新加入本地回应策略层：基于当前输入、近期对话与记忆来源，选择倾听、安慰、一起梳理、实际行动或轻松互动，并控制表达长度、追问、记忆引用及建议表情。文字与通话共用，不增加模型调用，详见 [RESPONSE-STRATEGY.md](RESPONSE-STRATEGY.md)。

- 真实大模型流式对话，支持取消、超时、错误提示。
- 电子眼神、轻微头部升降、触摸事件的浏览器模拟。
- 倾听、安静陪伴、一起想办法三种相处方式；角色规则独立于界面。
- 模型通过白名单表情标签选择眼神，服务端从对话正文中剥离标签，前端分段呈现回复。
- 支持手动记忆、原话归档与后台原子事实提取；高重要性事实等待确认，具有去重、加权、来源和遗忘控制。
- 最近消息窗口可配置；长期记忆采用词法/向量混合召回，包含轻量人物关系与事件连续性，不将全部历史塞入上下文。
- SQLite 在 `data/` 保存应用数据和独立记忆档案；已提交用户原话可能在回复失败或停止时仍保留。
- 单人、仅本机访问。没有多用户认证、真实硬件连接、录音留存或后台提醒；支持用户主动发送图片和视频关键帧。
- 本地语音输入：麦克风或音频文件 → 本机转写 → 草稿编辑 → 手动发送，详见 `VOICE.md`。
- 删除手动记忆不等于删除原始聊天；记忆代理的来源反馈与遗忘需按对应入口操作。表情结合回应策略和播放时机；SenseVoiceSmall 可提供本轮声音情绪候选标签，见 SENSEVOICE.md。

## 设计参考

借鉴 KouriChat 的角色资源分离、逐段会话和可选表情设计，未复制其实现或引入其依赖。
参考：https://github.com/KouriChat/KouriChat/blob/main/kourichat/persona.py 、https://github.com/KouriChat/KouriChat/blob/main/kourichat/logic/session.py 。

## 陪伴空间

顶部“我的陪伴空间”可使用心情日记、七日分布、日常小目标和相处偏好；聊天区“今天一起”可选择文字游戏、创作、学习、思维练习和自我探索。日记日期按 Asia/Shanghai 计算。

模块设计参考 EmoSoul-Companion，详情及上游版本见 `EMOSOUL-INTEGRATION.md`。用户主动勾选的记录才会加入模型上下文。功能数据保存到本机 SQLite，刷新仍保留。

## 配置对齐

顶部“配置”对齐 EmoSoul 的伙伴名称、五类性格（温暖、活泼、沉稳、幽默、睿智）和四类聊天风格。消息窗口、Token 上限、超时及模块开关都由服务端保存并校验，下次请求生效。历史消息数使用偶数以保留完整对话。

11 类功能在配置页逐项列出当前实现与缺项；待开发模块不可启用。关闭已接入模块后保留记录，停止模块写入和向模型提供其记录；已存在的聊天内容需单独清空。

模型继续使用 `LLM_BASE_URL / LLM_MODEL / LLM_API_KEY`，兼容 `DEEPSEEK_API_KEY`。原项目使用 Coze 工作流而非相同的请求协议，不能直接将 Coze URL 填作模型 Base URL。当前 Demo 使用 SQLite，无需 MySQL、JWT 或 Coze 凭据。

## 共情数据集

EmpatheticDialogues 已下载并分割保存。配置页可查看数据统计、检索英文训练示例、控制每轮示例数量与启用状态。当前通过训练集示例检索改善中文表达，不修改 API 模型权重。许可与复现细节见 `EMPATHETICDIALOGUES.md`。

## 自然沟通调优

配置页可开关自然沟通提示词、调整生成温度。参考狗头军师暖男版的沟通思路，采用独立实现；已做两轮共 24 次虚构场景对照，未训练模型权重。来源、限制和完整结果位置见 `WARM-TUNING.md`。运行 `npm run tune:warm` 可复现一轮真实模型对照（会调用已配置的模型 API）。

## 长对话与自然声音

PsyDial D4 已在本地准备，用于长对话结构分析和验证集对照；“配置 → 把前面的话接住”可控制同会话的原话衔接。当前为上下文与提示词调优，没有更新模型权重。数据许可、分割、两轮对照与复现见 `PSYDIAL.md`。

聊天中可说“推荐一点冥想音乐”“我想听雨声”，小伴会提供已下载的真实雨声、海浪录音卡片。点击播放，可定时停止；“停止播放”可暂停。“换一个”会调整顺序。作者与许可见卡片和 `MUSIC.md`。

## 危险预警原型

参考 CRADLE-Dialogue，提交聊天后先区分模糊信号、明确风险与过去经历，再决定保护性回应。明确当前危险的狭窄本地响应在无模型 Key 时也可用；模型识别失败会显示未完成。提醒只在页面展示，不会自动报警或通知他人。配置页可查看虚构演示。

官方数据、Apache-2.0 许可、保护流程及评估结果见 `SAFETY.md`。当前不是论文专用模型或经过临床验证的服务，英文小样本逐轮定位仍有误报/漏检。运行 `npm run eval:safety` 做开发对照，`node verify-safety.mjs` 检查无模型 Key 的后备路径。

## 语音通话与声音风格

机器人下方“和小伴通话”使用 Pipecat 持续收音、停顿提交、开口或按钮打断，支持静音和挂断。语音引擎可选择 ChatTTS 本地合成或系统音色；ChatTTS 的软萌/元气/温柔使用三个固定说话人，系统音色则为同一声音的参数调节。安装、许可与检查见 [CHATTTS.md](./CHATTTS.md)。外放稳妥模式提高播报时的打断门槛，耳机灵敏和仅手动模式可在设置中选择。网页通话需要保持前台，不是真实电话拨号。

## 验证

`npm test`：验证中文分包、SSE 协议、日期边界、日记统计、目标状态和模型上下文的分享过滤；测试不调用付费模型。

`node verify-soul.mjs`：对运行中的本机服务做模块集成验证，包含一次真实模型调用，会清理自己创建的测试记录。

设备可后续接入同一服务，将按键、触摸转换成事件，并订阅表情/音频输出。当前 `/api/chat` 是文本聊天 SSE 接口，不是正式设备协议。

官方协议参考：https://api-docs.deepseek.com/api/create-chat-completion/


## 实时语音与多模态

通话已接入 Pipecat / Silero，支持持续收音、开口打断和逐句播报；使用和安装步骤见 [PIPECAT.md](./PIPECAT.md)。小伴按明确请求调用会议、故事、行动规划或模拟接待能力，默认仍自然陪伴，不显示职业机器人切换。图片和60秒以内短视频可先预览再发送，视频只分析3张关键帧。

情绪与记忆连续性：见 [实现与使用边界](EMOTIONAL-CONTINUITY.md)。
