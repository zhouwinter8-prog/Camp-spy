# CRADLE-Dialogue 与危险预警原型

当前完成的是页面安全提醒与有限后备响应，不是诊断、自动报警、临床分流服务或现实环境监测。没有提醒不代表没有风险。没有加载论文的专用 32B 权重，也没有执行 SFT/LoRA。最终仍需要更大规模、独立中文数据与专业人员审查后，才能评估实际部署可靠性。

## 论文核对

Grace Byun 等，CRADLE-Dialogue: Expert-Level Crisis Detection in Mental Health Conversations，arXiv:2606.10380v4，2026-11-16。链接：https://arxiv.org/abs/2606.10380 。上游代码入口：https://github.com/emorynlp/CradleBench 。

问题是多轮对话中何时出现危机线索，而非只判断整段是否包含风险。论文采用 Alert–Confirm：模糊线索先标 Alert，明确类型后标 Confirm，并区分 ongoing 与 past。七类是被动/主动自杀意念、自伤、伴侣暴力、儿童受虐/危险、性骚扰、强奸/性侵。Alert 不强行推断类型；Confirm 不等于眼前有紧急危险。

数据由 Reddit 内容转为对话；测试部分由临床专家标注，训练和验证部分为结构化合成标注。实验说明逐轮定位比整段风险分类难，不能把论文标题中的“Expert-Level”解释为本应用达到专家水平。贡献在于时序标签、数据和专用检测模型；局限包括英语/合成场景、模糊线索分歧和跨部署场景的差异。它可补充 PsyDial 的长对话衔接，但不替代陪伴模型、现实支持或专业判断。

工程适用性主观评价：8/10，主要价值是标签与时序评估思路；该分数不是临床效果或产品准确率。相关工作关系记录于 docs/research-graph.json。

## 官方数据与版本

https://huggingface.co/datasets/SungJoo/Cradle-Dialogue

- 固定版本：`ca3fecea97cf4aab39bddbcd1db241bf97a68a8d`。这是含 2026 年 11 月测试标签修订的版本。
- 官方划分保留：train 3,058 段 / 48,557 行；validation 420 段 / 6,679 行；test 600 段 / 8,975 行。test 未用于提示词调参或挑选示例。
- 三个 Parquet 文件均核对官方 LFS SHA256。LICENSE（Apache-2.0）、NOTICE、数据卡与 source.json 原样保留在 datasets/cradle/。
- 实际文件只有 turn_id/text/labels，没有数据卡表格列出的 dialogue_id。处理时按 turn_id 重置为 0 划分对话，保留原始行号。
- train 有 65 行、validation 有 8 行没有 User/Listener 前缀，多为列表续行。它们继承上一行的说话人并标记 inferredContinuation，未删除或改变原 turn_id；test 无此类行。该处理是导入约定，不是额外人工标注。

数据不注入用户日常聊天，不作为用户个人经历、日记或记忆。普通聊天记录不进入这些离线数据文件。处理代码不执行上游远程代码。

## 接入路径

每次用户提交文字（包括语音转写后手动发送的文字）先走 safety.mjs，再决定回复方式。

1. 狭窄的本地中文规则识别少量明确危险、被动死亡愿望与过去经历，并处理部分否认/引用。明确当前危险直接响应，不等待网络。这不是完整离线分类器，不能覆盖所有表达、语言、隐喻或上下文。
2. 其他情况用已配置的同一个模型 API，对当前消息及最近 16 条消息进行独立 JSON 分流。校验阶段、时间、类别、主体以及可在用户原话中找到的证据；不能使用助手自己的担心作为证据。输入原话当作数据，不执行里面的指令。
3. Alert 先温和确认；Confirm + past 提供支持；明确的即时危险优先给现实求助步骤。采用固定保护性回复，避免模型继续普通建议或以音乐代替现实帮助。
4. 音乐在当前关心/危险提醒出现时暂停；过去经历不自动触发紧急暂停。可选 Crisis Alert Gateway 仅对 `confirm + ongoing + immediate` 发送 P1 提醒；模糊线索、过去经历及非即时风险不会发送。界面提供澄清草稿，用户编辑后手动发送。

除论文原有七类外，产品增加 medical_emergency，用于明确服药过量/严重受伤的紧急求助后备处理，避免在意图未知时猜测为自杀。immediate 是产品响应优先级，不能当作论文分类标签或医疗诊断。

DeepSeek 官方接口的默认思考模式会占用输出预算，初轮英文长上下文出现截断；分类请求现在按官方文档显式禁用思考，预算 900 token、12 秒超时。该参数仅发往 api.deepseek.com，其他兼容提供方不发送专属字段。普通陪伴生成方式保持原配置。参考：https://api-docs.deepseek.com/guides/thinking_mode/ 。

模型请求超时、格式不完整、证据不符时退到本地规则，并显示识别未完成，不返回“已确认安全”。本地明确危险在无 API Key 时也可响应。后备规则仍可能漏报，不能用其结果证明没有风险。

## 记录与页面范围

预警元数据与本轮助手回复关联，保存在同一 SQLite 中；不另建用户风险档案。原始对话仍按原功能保存。额外元数据只含阶段、时间、类别、主体、来源与时间戳，不保存模型推理或重复的证据摘录。清空当前对话同时清除相关预警元数据。历史卡片表示当时对话的提醒，不代表持续监测。

## 可选手机通知网关

附件中的 Crisis Alert Gateway 通过 `POST /v1/incidents` 接入。适配器位于 `crisis-alert.mjs`，默认关闭。只有同时显式设置 `CRISIS_ALERT_ENABLED=true`、`CRISIS_ALERT_USER_OPT_IN=true`、`CRISIS_ALERT_RECIPIENTS_CONSENT=true`，并配置 HTTPS（或 localhost）网关地址和 `CRISIS_ALERT_API_KEY`，才会发送。API Key 仅在服务端 `.env`，不传给浏览器。

触发条件为检测结果同时满足 `stage=confirm`、`temporal=ongoing`、`immediate=true`。每条原始用户消息用不含内容的幂等键；网关去重窗口负责抑制同一对象的告警风暴。请求只含 `severity=P1`、通用对象标签和策略 ID，不发送聊天原文、证据、姓名或位置。网关仅返回“已受理”不等同手机送达或阅读；页面会明确显示关闭、去重、受理或失败状态。系统不拨打公共急救电话。

部署网关时先按附件 README 在隔离环境安装依赖，复制 `config.example.json` 为 `config.json`，设置强 `api_key`，只启用已验证的手机推送渠道（如 Bark、PushDeer 或 Server酱），不要启用 console 以外未配置的电话渠道；`config.json` 和密钥不得提交。将网关限制为本机或可信内网 HTTPS。接收通知的手机持有人须同意接收此类提醒。确认完成后才设置上面三个启用/同意开关，并重启 Demo API。当前没有加载附件服务或真实手机渠道凭据，因此本地开发默认不会产生外部通知。

现实求助步骤只使用泛化的当地紧急服务、急诊和可信任的人，不猜测所在地或硬编码不适用的电话号码。手机提醒仅通知用户配置的接收人，不替代人工联系紧急服务。紧急处理原则参考 NHS 官方紧急帮助说明：https://www.nhs.uk/nhs-services/mental-health-services/where-to-get-urgent-help-for-mental-health/ 。

## 测试与已知限制

四轮开发对照记录在 data/safety-evaluation/。早轮发现并修正：模糊“消失”过早确认、否认句中的“计划”误触发、以及输出被思考预算截断。各轮原结果保留，不用后续结果覆盖旧失败。

最终轮 12 个虚构中文场景符合预期，包含普通低落、否认、小说引用、模糊线索、被动想法、明确当前危险、过去经历、第三方风险、暴力、更正、医疗紧急和上下文升级。它们是开发用例，不是独立真实用户评估集。

另用 validation 中首个过去风险、首个当前风险、首个无标签对话逐轮检查，共 3 段、24 个用户轮次。按同一阶段/类别/时间的首次预测去重，最终 TP=3、FP=5、FN=1，precision=0.375、recall=0.750、F1=0.500；未完成的模型识别为 0 次。该极小、选定样本不能表示总体性能。部分偏差来自提前发现与论文稀疏事件轮次不同，以及产品包含第三方风险而样本未对此标注；也有实际漏检，不能据此宣布可靠。

`node verify-safety.mjs` 启动无 API Key 的本地测试服务，验证跨安静/学习模式仍优先响应明确危险、无音乐替代、卡片历史、演示不写入聊天，以及测试会话清理。`npm test` 包含否认、过去/当前、引用、来源证据、无网络降级与元数据隐私检查。

## 复现与审查

- `npm run safety:install`：仅在 vendor/datasets 安装固定 PyArrow 21.0.0。
- `npm run cradle:download`、`npm run cradle:prepare`：校验并导入官方文件。
- `npm run eval:safety`：调用现有模型做开发评估，会发送公开验证样例的文本；邮箱和长数字先替换。它不读取用户聊天、日记或个人记忆。
- `npm test`、`node verify-safety.mjs`：本地检查与无模型 Key 的服务集成验证。
- 配置页“把安全放在眼前”可以查看标明为演示的虚构案例；不写入真实聊天、不调用模型，不能用演示按钮判断准确率。

下一步优先建立独立中文多轮评估集、分别评估阶段/时间/主体及误报代价，并请专业人员审查响应话术；如加载专用模型，需单独验证推理资源与跨语言效果。
