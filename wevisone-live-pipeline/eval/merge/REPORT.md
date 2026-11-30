# 单 VL 合并实测报告

|目标|旧原速|新原速|旧 1.5 倍放慢：提示 / 确认（源秒）|新 1.5 倍放慢：提示 / 确认（源秒）|新确认在离开前|新当前框高亮|
|---|---|---|---|---|---|---|
|吉野家|无该基线|容量门槛未过，未启动|11.817 / 12.482|9.827 / 10.828；18.886 又撤回|首次确认是，随后撤回|0|
|奶茶店（奈雪）|无该基线|容量门槛未过，未启动|31.804 / 32.192|无 / 无|否|0|
|厕所|无该基线|容量门槛未过，未启动|无 / 无|29.519 / 30.679|否，最后可见 29.5 秒|0|

**合并代码已完成，产品效果未全部达标。** 没有以容量通过、离线识别成功或任务数据库状态代替实际 HUD 验收。原速遵守“超门槛不硬跑”，未取得完整原速实跑结果；只完成一次广州 40 秒、1.5 倍放慢实跑，以及一次原配置 mall 泛化实跑。1.5 为 slowdown=1.5，即 40 源秒约 60 墙钟秒，不是加速播放。

新数据：[完整指标](guangzhou-metrics.json)、[OCR与服务耗时](live-service.json)、`../../runtime/merge-guangzhou-15/{evaluation-export.json,memory.sqlite,gpu-service.json}`。旧数据来自 `~/wevisone-modal/live-pipeline/docs/archive/UNIFY-A2-RESULTS.md` 和该 worktree 的 `runtime/unify-a2/live/`，未修改。时间按原生 HUD 回执墙钟除以 slowdown 换算；名称任务与严格类别口径分开报告，真值仍为已有草稿。

## 实现与本地验证

- Vision 只加载一个 `Qwen/Qwen3-VL-4B-Instruct`，revision `ebb281ec70b05090aa6165b016eac8ec08e71b17`，A10G、BF16、`max_containers=1`。分类器共享其模型对象；无独立文字模型、无 WeVisOne 产品导入。旧文件保留于 `docs/archive/pre-merge/`。权重只下载到云端 Volume；首轮缓存不存在，已重建。
- PP-OCR mobile：4 核、4 线程、最长边 1920，读取原图，文字框转换回 960×540。实跑所有 OCR input_size 均为 1920×1080。模板跟踪使用 960 图，避免坐标混用。高置信名称直接匹配；新文字由共享 VL 分类并缓存。类别确认仍需通用类别词证据。
- 低置信且有当前任务线索的轨迹精读一次，其余 OCR 保留记忆；导向牌使用通用方向/分区等锚点，同帧物理区域去重，原图裁图询问图标。不同帧两票、首帧提示。返回的是整牌区域，**不是图标精确框**。
- 大脑最新输入置于数据上下文末尾；完成、偏好与观测删除由模型决定。代码约束未经证据支持的发现措辞。删除观测强制确认；主模型 none 且等待确认时，通过同一优先 GPU 队列再判 confirm/cancel/other。没有新增用户否定词表或测试题关键词路由。
- 用户明确说出的未知名称允许成为待查任务，必须是输入中的名称片段，不能因此写成已经见到的实体。complete_task 缺目标时，只能在结构性唯一候选情况下执行，否则澄清。
- 记忆组织语言调用移到执行器数据库锁外，仍走同一队列；模型只能选择证据支持的短卡片，证据序号及执行时证据重查限制自由事实生成。
- **115 项假模型单元测试通过**：[unit.log](unit.log)。包含缓存、1920 坐标、裁图否定、专门确认、唯一完成目标及未知名称的回归。原生 SDK build 检查 12 文件、10 个 JS 通过：[构建](native-build.log)、[打包](native-package.log)。`git diff --check` 通过，无 commit。

## 1. 离线视觉：真 Modal

|项目|原 Qwen3-VL 对比报告|本次|
|---|---:|---:|
|A 整帧正例中心命中|3/4|3/4|
|A 整帧反例返回框|0/10|0/10|
|A 导向牌裁图正例答有|4/4|4/4|
|A 裁图反例答有|0/10|0/10|
|B 裁图文字 CER|2/39|1/39|
|C 全量分类|33/57|34/57|
|C 非歧义分类|25/45|26/45|

原始集 A=14，B_crop=12，B_full=5，C=57。使用原 manifest、原输入、固定 revision、temperature=0。A/B 调用产品的 QwenEngine/image_call；C 使用产品 TextClassifier，包含 taxonomy 定义，不能声称与旧简化分类提示完全相同。A/B 完整原文和 B_full 店名回答在 [offline.json](offline.json)；逐例评分在 [offline-scored.json](offline-scored.json)，统计及耗时在 [offline-summary.json](offline-summary.json)。

初次 C=32/57；两条输出带“类别（释义）”，被严格标签解析拒绝。增加通用括号释义剥离后，**真实重跑全部 57 条**达到 34/57，保留初始输出于 offline-initial.json。未加任何品牌特例。模型仍会把部分广告归为店铺、对部分品牌回答未知，不能把 34/57 视为可靠分类器。

A 的“答有”不等于方向正确：四个正例里两个回答向右，草稿方向为直行，方向匹配只有 2/4。产品 ground 裁图诊断四个正例都答有，但同样有方向问题：[refine/ground.json](refine/ground.json)。

补验发现无区域定位分支漏解析模型返回的 `[x1,y1,x2,y2]`，已补通用数字数组及嵌套 bbox 解析；此分支未用于上述两次 live（都由当前牌区域触发）。最终产品 locate/ground/read_batch 用冻结的真实模型原文做解析回放，仍为整帧 3/4、正例裁图 4/4、反例 0：[product-parser-replay.json](product-parser-replay.json)。**这是解析回放，不冒充新一轮模型测试。**

## 2. 大脑：原 40 条真 Modal

|轮次|原始动作冻结严格匹配|最终效果|兜底：最终 / 全部轮次|
|---|---:|---:|---:|
|初次合并|8/40|27/40|1 / 1|
|修订最新输入布局及协议后|8/40|32/40|0 / 0|

[最终逐例记录](agent.json)、[初次记录](agent-initial.json)、[最终运行日志](phase2-final.log)、agent-run-* 中的预算/停止/计费回执。40 条含前置对话共 53 轮；旧 summary 的 model_calls 字段按轮次计数，**不等于包含额外记忆组织调用的实际 RPC 总数**。原始动作严格匹配要求完整字段一致，未把同义词或额外字段改判为严格通过。

最终仍失败 8 条：D-3、D-6、D-19、E-preference、E-summary、E-empty-target、E-voice、E-forget-task。仍有指代、个人需求、语音歧义与删除任务范围错误；没有把这些失败隐藏成代码成功。比如查询回顾可能返回 none，含糊语音可能选错任务。

另用新建、隔离数据库跑需求专项：[voice/focus.json](voice/focus.json)：

- 寻找奶茶：真实输出 add_task，回复“会留意奶茶店”，未编造发现。
- 已经喝上奶茶：真实 complete_task，唯一任务被标完成。
- 删除某店观测：真实 forget(scope=memory)，代码要求确认，偏好保留。
- 待确认时“算了”：真实 cancel，无反问，任务保留。
- 从未见过的具体名称：模型正确给出 add_task/name，但初次本地 guard 因缺 target_type 拒绝。已改为以最新输入中的名称片段作结构性依据；用该真实输出重新执行最终 guard，专项 **5/5**，没有新模型推理：[focus-policy-replay.json](focus-policy-replay.json)。随后广州实跑也真实新增并匹配了这个名称任务。

此专项不是 Claude 的独立盲测，不宣称覆盖所有新说法。

## 3. 语音协同：真 ASR + 真 VL + HTTP

[最终完整结果](voice/results.json)、[初次结果](voice-initial/results.json)、[脑调用原文](voice/brain-calls.json)。两轮均保留既有观测数据库的只读来源哈希，测试仅重置备份中的任务/agent 状态；来源哈希不变。初次语音中位延迟 2.470 秒，因随后修改了大脑提示，未拿较快的初次结果冒充最终结果。

最终 8 步通过 7 步：语音添加奶茶/厕所、文字改咖啡、语音纠正、语音清空等待确认、文字“算了”取消、静音不改状态、ASR 注入失败不改状态均通过。第 8 步“刚才看到什么”返回 query_memory + reference=recent，多个候选触发澄清，没有列出观察记录，记为失败。

|最终十次延迟|旧版中位 / 最大|本次中位 / 最大|
|---|---:|---:|
|端到端|2.978 / 3.062 秒|3.120 / 3.266 秒|
|大脑 RPC|2.004 / 2.117 秒|2.222 / 2.303 秒|
|大脑生成|1.726 / 1.839 秒|1.926 / 2.001 秒|
|ASR 总耗时|0.904 / 0.949 秒|0.832 / 0.933 秒|

端到端中位慢约 **4.8%**，因此“换模型后语音没有变差”未达标。计时在提交完整 PCM 到 HTTP 返回之间；约三秒的录音本身不计入提交后延迟。静音和故障注入不是成功识别样本，不混入十次延迟。

## 4. 广州完整实跑与容量

先写预算并重算门槛。初始无差别精读负载估计 89.33 秒，未启动。改为当前任务相关低置信精读、共享文字缓存后，从已有真实 1920/4 核 OCR 用产品轨迹/候选逻辑得到 56 段去重文字、7 条精读轨迹、36 个候选帧/42 个去重牌区域：[workload.json](workload.json)。

最终 `eval.preflight` 估计 **45.508 秒**，含20%余量：精读9.831、分类16.321、图标8.621、派发余量3.150秒，再乘1.2。原速 GPU 门槛36秒且 CPU 中位0.5965秒超过0.5秒输入间隔，**两个门槛都失败**：[preflight-1.json](preflight-1.json)。1.5倍放慢门槛48秒，间隔0.75秒，通过：[preflight-15.json](preflight-15.json)。所以没有原速实跑，也不从放慢结果推断原速效果。

真实完整运行：`runtime/merge-guangzhou-15/`，40源秒、80帧输入，56帧OCR扫描、24帧在积压时降采样，无推理异常。产品 OCR 内部中位0.627秒，但含 RPC 的中位达到0.977秒；静态 CPU 预估没有覆盖网络/批次成本，实际仍跟不上0.75秒间隔。这是容量规划的局限，不能以通过门槛证明实时性。

|GPU/排队|旧 UNIFY-A2|本次|
|---|---:|---:|
|GPU生成累计|26.809秒|33.883秒|
|精读|21.417秒|18.106秒|
|分类|4.473秒|12.652秒|
|图标|0.920秒|0.702秒|
|大脑|旧轮无此项|2.423秒|
|实时队列等待 p50 / p90|0.076 / 1.006秒|0.522 / 2.469秒|

生成秒数不是 GPU 容器计费墙钟，也不包含全部预处理/RPC。在线 GPU 负载与静态候选估计不同，存在因 CPU 积压而合并/过期的请求。

任务口径错误确认 **0**；严格“类别+位置”口径 **1**（名称正确的吉野家类别为未知，不能冒充餐厅分类正确）。吉野家首次提示/确认在离开前，但18.886源秒发出撤回，稳定性仍失败。厕所两票来自24.0/24.5源秒的牌面，HUD提示/确认已拖到29.519/30.679源秒；模型分别回答向右、右上，与草稿直行方向不一致。两票当前保证类别/区域，不保证箭头一致性。奶茶店全程没有有效提示/确认。三目标当前画面框高亮回执均为0；共收到30次 camera_displayed，未把离线框当作高亮。

录屏前已恢复独占允许端口28046的模拟器、确认Mono窗口无遮挡：[native-ready.png](native-ready.png)。完整实跑前后和中段均有实际桌面截图；录屏关键帧 [名称确认](native-name-confirm.png)、[厕所迟到](native-restroom-late.png)。评测导出未设置 native_hud 标记，评测器默认false；本报告的原生显示证据来自真实SDK录屏、截图和displayed/camera_displayed事件，不篡改该字段。

## 5. mall 泛化：不调参

`~/wevisone-modal/videos-cn/01_mall_restroom_icons.mp4` 完整9.009秒，唯一任务找厕所，继续slowdown=1.5。与广州运行时的产品源码及配置哈希 **完全相同**：[freeze-equality.json](freeze-equality.json)。最终通用bbox解析补丁在两轮都结束后才加入，未用于调试这个片段。

18帧输入、16帧OCR扫描、无推理错误，GPU生成3.375秒。**0次图标触发、0次ground调用、0提示、0确认、0误报**：[mall-metrics.json](mall-metrics.json)。不是识别成功：OCR导向牌锚点没有召回，VL没有机会看图标，当前“先有OCR候选”的设计对该视频漏检。[原生截图](native-mall.png)。没有根据本片段再调阈值或改规则。

## 用量、停止与交付

总计量以最终刷新账单为准：[billing-final-summary.json](billing-final-summary.json)，各App明细在billing-final/。首次立即查账存在延迟（mall一度为0），没有用这个0作为最终费用。累计计量 **$0.28105702 / $1.5**；包括失败的Volume查找、启动超时、CPU权重准备、离线诊断、两次大脑、两次语音、广州和mall，并对既有ASR App仅计本轮相对基线的增量。旧TASK费用未计入。当前账单使用已有抵扣，不购买计算资源、不充值。

全部10个本任务临时App为stopped/0 tasks，既有ASR App保留deployed/0 tasks，容器列表为空：[apps-final-own.json](apps-final-own.json)、[containers-final.json](containers-final.json)。只使用18765/28046/:99；没有操作另外实验的端口/显示器。没有commit，也没有修改其他worktree或agent-v1。

模型未落本机。摄取流程运行时产生的1920临时JPEG在验证后清理，只保留输入来源、哈希、960帧、裁图证据、录屏和截图；原视频本来已存在。清理记录见original-buffer-cleanup.json，必要时可从原视频按相同帧号重新提取。

Mac交付目录：`~/Downloads/随行助手-合并实测/`。录屏、关键截图、本报告、指标和账单回执的传输及SHA256验证见delivery.json；不能以本机存在替代传输成功。

## 主要改动文件

- 云端/模型：assistant/cloud/{modal_worker.py,role_image.py}，assistant/understanding/{qwen.py,text_classifier.py,vision.py,grounding.py,taxonomy.json}。
- 感知/决策：assistant/perception/{ocr.py,stream.py,observation.py,board_icon.py,ground_trigger.py,fallback.py}，assistant/decision/evidence.py。
- 大脑/接口：assistant/agent/{brain.py,core.py,policy.py,recall.py}，assistant/input/server.py，assistant/pipeline.py。
- 参数/文档/验收：config.yaml，ARCHITECTURE.md，eval/preflight.py，eval/agent/{real.py,run_budget.py,acceptance.py}，eval/merge/*，tests/test_merge.py，tests/test_track_pipeline.py；旧实现移存docs/archive/pre-merge/。

此前TASK-AGENT/TASK-VOICE留下的其他未提交文件保持原有工作状态，不能把整个git status误作本轮全部新增。后续优先缺口是CPU/RPC端到端吞吐、奶茶漏召回、框高亮/名称撤回、无OCR文字牌的图标召回及大脑剩余8条失败；本报告不宣称这些已解决。


## 修复轮（TASK-MODEL-FIX）

**修复与验收已执行，但整体未达标，保持暂不集成。** 奈雪的轨迹漏失、模型原文污染、同轨迹重复实体/提醒已修复并有离线/真实运行证据；原速GPU容量估计通过，但CPU实时吞吐仍失败；mall已恢复纯图标查询触发，最终定位仍为零。不能宣称泛化召回或原速实时成功。

### 根因、通用改动与离线证据

完整根因与数据位置见 [ROOT-CAUSES.md](fix1/ROOT-CAUSES.md)，逐帧原始证据 [root-evidence.json](fix1/root-evidence.json)。正面奈雪24.5–30秒早已被OCR读出，却并入吉野家t00015；历史最大相似度、高IoU续接、旧长广告选优和共享verified共同抑制重识别。现在按近期文字匹配、隔离倒影、拒绝可信不兼容文字续接、用近窗口选读；离线独立奈雪t00036且不含吉野家文字：[replay.json](fix1/replay.json)。

精读改为短JSON文字数组；非法/截断结构不回退原文。图标答案只解析存在结论及方向枚举，原句留evidence，名称来自标准类别；类别只接受标准标签或菜单原文的精确映射。真实截断JSON、带定义类别、方向格式分别经 [replay.json](fix1/replay.json)、[classification-parser-replay.json](fix1/classification-parser-replay.json)、[direction-replay.json](fix1/direction-replay.json) 验证，未加品牌或视频专用词表。

同轨迹及逻辑别名优先更新同实体；相近相似文字按兼容类别去重；disputed禁止通知；未知类别不构成冲突；确认按任务+逻辑实体去重，提醒≤12字。模型已分类的稳定轨迹，后续高置信OCR可补足确认依据，避免被相似度缓存吞掉：[upgrade-replay.json](fix1/upgrade-replay.json) 用真实OCR与真实模型回答，无GPU调用，得到一次确认/一次通知。

纯图标侦查由待办类别触发，3秒最小间隔、40秒窗口8 GPU秒，定位后裁剪核验、跨帧两票；没有固定品牌、视频时间段或画面坐标。类别四条真实模型合批，合法文字结果缓存；精读缩短、牌面查询限频。CPU保留1920原图/4核，两个独立识别器各2线程并行处理帧对。真测量 [measure.json](fix1/measure.json)，120项单测通过 [unit.log](fix1/unit.log)。

保留三次完整调试失败记录，未拼接成功片段：`runtime/fix1-guangzhou-15`（跨轮ID冲突，无HUD回执）、`runtime/fix1-guangzhou-final`（高置信升级被抑制）、`runtime/fix1-guangzhou-complete`（有效方向变体被拒绝）。为长驻原生客户端给提醒ID加入运行实例标识，新增跨重启ID测试；后两处亦用真实输出离线重放后再实跑。最终冻结广州和mall代码哈希完全一致：[freeze-equality.json](fix1/freeze-equality.json)。

### 容量与最终广州完整一轮

[preflight-1.json](fix1/preflight-1.json)：GPU估计 **33.838秒 < 36秒**，含20%余量，完整80帧保存OCR得到69文本/7精读/19牌区域；合批56条实测GPU生成6.501秒。估计包含分类8.908、精读1.990、牌面3.900、侦查8.000、大脑2.500、派发2.900秒，再乘1.2。分类以真实四条批次外推，实时批次占用率可能不同；精读用4次实测中位，牌面沿用同提示词全部历史正/负例均值。**这是容量估计，不是原速实跑成绩。**

CPU含RPC中位 **0.693秒/帧 > 0.5秒**，原速整体门槛失败，因此按任务跑1.5倍：[preflight-1.5.json](fix1/preflight-1.5.json)。最终目录 [`runtime/fix1-guangzhou-verified`](../../runtime/fix1-guangzhou-verified/)，完整40源秒/80帧输入，**43帧OCR、37帧积压降采样、56次过期事件、推理异常0**。生成累计14.733秒包含大量丢帧效果，不能用来证明80帧完整原速降耗；CPU/RPC中位门槛低估冷启动及尾部波动。

下表是同一最终运行按任务ID核对的原生显示回执时刻，单位为源秒（括号内墙钟秒）。它不替代位置真值评测：

|目标|提示|确认|确认在离开前|目标框高亮回执|重复确认/通知|
|---|---:|---:|---|---:|---:|
|吉野家|15.228（22.842）|16.836（25.254）|是，离开25.0|0|0 / 0|
|奈雪|36.714（55.071）|37.734（56.601）|否，离开31.0|0|0 / 0|
|厕所标志|28.632（42.948）|33.708（50.561）|否，离开29.5|0|0 / 0|

具体离开时刻以 [草稿真值](../truth/ground_truth.draft.json) 和 [三列对比](fix1/comparison/comparison.md) 为准。原生回执为fallback-timeout/fallback-failed，不是成功fence证明；已从真实录屏提取 [吉野家](../../runtime/fix1-guangzhou-verified/hud-confirm-intent-1.png)、[奈雪](../../runtime/fix1-guangzhou-verified/hud-confirm-intent-2.png)、[厕所](../../runtime/fix1-guangzhou-verified/hud-confirm-intent-3.png)，确认界面实际出现。完整回执、任务状态与过期事件在 [live-summary.json](fix1/live-summary.json)。

保持原有草稿空间/类别判定，不把“任务状态已找到”当准确识别：最终**名称任务口径错误确认2，严格类别+位置口径3**；对应严格匹配下奈雪确认和厕所提示/确认均未命中。吉野家的名称正确，但其初始名称确认类别为未知，严格口径另记。图标方向仍有“右”而草稿为直行的问题，不能拿类别两票保证箭头正确。三目标实体入库、均无重复通知，但及时性与高亮仍失败。完整UNIFY-A2/合并前轮/修复最终轮三列数据及错误详情见 [comparison.json](fix1/comparison/comparison.json)。

### mall 最终泛化验证

[`runtime/fix1-mall`](../../runtime/fix1-mall/) 完整9.009秒，18/18帧处理、丢帧0、异常0，GPU生成5.619秒。0/3/6源秒三次无OCR视觉侦查均真实执行，但定位器最终都返回无目标：**0有效定位、0实体、0提示、0确认、0错误确认、0重复、0高亮**。触发缺口已修复，纯图标定位召回仍未解决，不将零误报说成通过。与最终广州代码完全相同，实跑后没有根据mall调参。

### 记忆、费用与收尾

[检查脚本](fix1/check_memory.py) 和 [检查结果](fix1/memory-checks.json)：最终广州9实体/3通知、mall0实体/0通知；非法JSON/整句问答名字0、同轨迹重复实体0、disputed通知0、超12字通知0。两轮均通过这些约束。运行证据与模型原文保留在对应runtime目录。

本修复轮计量以 [billing-total.json](fix1/billing-total.json) 为准，包含诊断、全部4次广州和mall，不混入前轮 $0.28105702。最终刷新累计 **$0.18494948 / $1**，六个App均已产生非零计量，未把延迟返回0当最终费用。所有本轮6个临时App stopped/0 tasks：[apps-final-own.json](fix1/apps-final-own.json)；容器列表为空：[containers-final.json](fix1/containers-final.json)。保留既有部署，不操作其他实验端口/显示器。

没有commit，没有集成，没有修改agent-v1或其他worktree产品代码；只用18765/28046/:99。没有传Mac或发起scp，Google Drive由Claude处理。剩余阻塞是CPU/RPC吞吐与尾延迟、泛化视频纯图标定位、及时高亮和方向可靠性；本轮结果不建议集成。
