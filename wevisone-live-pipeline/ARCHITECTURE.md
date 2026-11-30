# 随行助手：当前架构

本文件是当前设计入口。历史实现保存在 docs/archive，合并验证的运行证据及限制见 [eval/merge/REPORT.md](eval/merge/REPORT.md)。所有可调参数集中于 config.yaml。

```mermaid
flowchart LR
  Video[1920 原图] --> CPU[PP-OCR mobile / 4核]
  CPU --> Tracks[960坐标 / 唯一轨迹表]
  Tracks --> Names[高置信名称直接匹配]
  Tracks --> Queue[唯一 GPU 队列]
  Audio[语音] --> ASR[SenseVoice-Small]
  ASR --> Brain[指令请求]
  Brain --> Queue
  Queue --> VL[单个 Qwen3-VL-4B-Instruct]
  VL --> Category[新文字分类 / 全局缓存]
  VL --> Read[任务相关低置信裁图精读一次]
  VL --> Icon[当前导向牌裁图问图标和方向]
  VL --> Intent[模型决定动作]
  VL --> Recall[证据支持的记忆短卡片]
  Category --> Evidence[通用词证据门槛]
  Read --> Evidence
  Icon --> Votes[不同帧两票]
  Names --> HUD[当前画面框 / 提示与确认]
  Evidence --> HUD
  Votes --> HUD
  Intent --> Guard[字段、范围、确认、安全检查]
  Guard --> Memory[统一 SQLite]
  HUD --> Memory
```

GPU 仅一个 Qwen/Qwen3-VL-4B-Instruct，固定 revision `ebb281ec70b05090aa6165b016eac8ec08e71b17`，BF16、A10G、max_containers=1。`understanding/qwen.py` 封装一次模型加载，TextClassifier 引用同一对象。权重放 Modal Volume；缺失时在云端 CPU 准备，不在本机下载。独立 Qwen3-4B 和 WeVisOne 的旧实现位于 docs/archive/pre-merge，产品路径不导入。

PP-OCR 读取 ingress 保存的 original_path 原图，检测最长边1920、4核，两个独立识别器各2线程。文字框转换为960×540给轨迹、HUD；模板跟踪在960图执行。每0.5源秒输入，播放比例由驱动指定。高置信名称证据直接匹配名称任务；类别任务由共享 VL 按 taxonomy 定义判断一次，文字规范化后缓存。类别确认仍要求读数含通用类别词，分类器的0.9是未校准的服务分数，不是正确概率。只有带当前任务名称或类别线索的低置信轨迹排入一次精读；其他OCR保留记忆，避免无差别GPU精读挤占实时目标。

导向牌由当前帧OCR通用方向、分区、停车和地点类型锚点触发；区域由同帧相邻文字、连接暗色牌面估计，按物理 board_id 去重。`grounding.py` 对原图区域裁图中性询问图标及箭头，只接受明确的“有”；不同帧、相同物理区域两票后确认。结果标为 board_region，框不能当作图标精定位。无文字牌候选时，有待办图标任务可触发受控视觉侦查：源时间间隔至少3秒、40秒窗口8 GPU秒预算；不依赖旧的`icons.blind_enabled`盲扫开关。未知方向与箭头方向保留在原始证据，不能将牌在画面的方位当成可通行路线。

调度只有一个 verifier 执行线程，粗分类、精读、图标共同竞争离开视野的截止时间。指令通过 DialogueQueue 在下一次派发优先；已经运行的视觉生成不可抢占。过期视觉结果只留记忆，不发实时提醒。HUD优先用当前轨迹，旧框超过最大年龄不继续画。画面与提醒回执分别保留，不能把离线截图当作原生高亮。

Personal agent 的 core/brain/policy/executor/mutations/recall/targets/storage 分别处理模型协议、结构安全、数据库变更和证据检索。最新输入放在上下文末尾，历史及taxonomy是数据。完成、需求、个人偏好、删除任务与删除观测都由模型判断；代码不重新按输入关键词路由。未知专有名称可由模型声明 target_type=name；字段省略时也允许模型给出的目标作为待查名称，但必须是用户输入中的名称片段，名称待查不代表已经见到。大脑的发现措辞受输出证据约束，不能凭新增任务声称已经发现。全部清空和删除经历先确认。待确认且主模型none时，经同一GPU队列专判confirm/cancel/other；没有新增否定词表。合法模型计划直接执行；只有模型失败、超时或协议无效才走fallback。

记忆模型调用在执行器数据库锁之外进行，并经同一优先队列；模型只能从证据可支持的短卡片中选择、提供证据序号，执行时重新检查证据。详情在 `/state.agent.evidence`，不显示未经验证的自由事实生成。迟到请求不会覆盖新请求；画像建议和实体组成持久去重键。统一 SQLite 存轨迹、理解、实体、不可变版本、任务、画像、确认、对话和提醒。

SenseVoice-Small 仍用现有 irisview-asr 服务。录音→ASR→与文字相同的 agent 路径，不增加视觉模型；静音和识别失败不改变任务。跨输入确认共享持久状态。

验收入口：`eval/agent/real.py --cases ... --out ... --ledger ...`；`eval/merge/run_voice.py` 使用允许的18765；`eval.run` 为有预算、截止时间、录屏、停止及计费的完整实跑驱动。`eval.preflight --merged-workload ... --merged-offline ... --merged-classification ... --slowdown ... --out ...` 用新组合实测服务成本重算，GPU门槛取配置上限与54 GPU秒/分钟实际播放时长的较小值，另检查4核OCR吞吐；20%不确定余量。未过门槛禁止实跑。合并任务累计预算$1.5；各轮保留预算、停止状态、账单，不假定免费抵扣等于零计量。

当前统一开发入口为main。bridge模式和传感器隔离见 [接口说明](docs/bridge-api.md)；128项本地替身测试、HUD检查和原生SDK构建通过，真实模型与硬件效果仍以实跑记录及README中的限制为准。历史预算、端口隔离和“不commit”等任务约束属于各次实验上下文，不作为当前分支的永久开发规则。
