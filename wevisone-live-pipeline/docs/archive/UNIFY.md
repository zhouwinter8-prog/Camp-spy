# 最后一轮优化 + 技术栈统一（用户已确认）

分两阶段，先 A 后 B。A 改行为并实跑一次；B 只整理结构，不改行为。

## 阶段 A：两处优化（基于 eval/ICON-SPLIT-RESULTS.md）

1. **关掉盲扫图标**。所有实跑中盲扫共 0 次有效（SLOW15-FIX 5 次、BOARD-ICON 若干次，均未通过核验），却占 10.66 GPU 秒。图标改为只走“导向牌 → CPU 切图标 → 图标裁图问句”。若以后需要无文字场景的图标搜索，保留代码开关，默认关闭。
2. **两票分类改为“逐标签归一化打分”**。两票让开发集降到 15/24、不确定 37.5%、耗时 ×1.92，方向不对。改为：固定提示词，对每个候选类别计算该类别名作为续写的对数概率（同一前缀，各标签短续写，可一个批次完成），在所有标签之间 softmax 归一化；取最高者，最高概率 ≥ 阈值且领先第二名足够多才算确定，否则“不确定”。与顺序无关、确定性、单次前向。阈值只在开发 24 条上定，留出 7 条只测一次。（注意与 SLOW15 的“逐标签独立是/否”不同：那次没有跨标签归一化，导致多标签同时≈1。）
   - 报告：开发/留出正确率、不确定率、耗时，对照 18/24·5/7（单票）与 15/24·7/7（两票）。
3. 容量估算（去掉盲扫、换分类）须 < 48 GPU 秒；通过后做**一次** 1.5 倍放慢实跑，三目标、同条件。不过就停下报告。
4. 与 SLOW15-FIX 修复版、BOARD-ICON 版对比：三目标提示/确认（源秒/墙钟秒）、离开前、当前框高亮、错确认、GPU 拆分、等待 p50/p90。录屏和报告传 Mac。

## 阶段 B：技术栈统一（不改行为）

现状：根目录 29 个 .py（含 probe/benchmark/一次性分析脚本）、23 个 .md 方案/报告；eval/ 下 7 个 run_*、5 个 report_*、4 个 preflight_*、多个 prepare/diagnose，各轮复制改写。目标是一个分层清楚的包。

### 目标结构
```
live-pipeline/
  ARCHITECTURE.md        唯一设计文档（取代 OPTIMIZE*/REFACTOR*/SLOW15*/BOARD-ICON/ICON-SPLIT 等）
  config.yaml            所有可调参数一处：速度倍率、帧间隔、预算、阈值、图标开关、超时
  assistant/
    input/       送帧、桥接服务（feed_video, server）
    perception/  PP-OCR 调用、跟踪与实体合并（tracking）、导向牌与图标切分（board_icon, icon_split）
    intents/     意图解析、名称/类别匹配（intents, realtime_policy 中的匹配部分）
    scheduling/  唯一 GPU 队列：截止时间排序、过期转记忆、预算（scheduling, select_work）
    understanding/ WeVisOne 读字/图标问句、文本分类（understanding, text_classifier）
    decision/    提示/确认/撤回规则（two_stage）
    display/     HUD 状态与高亮（hud_state）+ glasses/ 原生应用
    memory/      统一记忆（unified_memory）
    cloud/       Modal 应用与镜像（modal_worker, role_image）
    pipeline.py  只做各层编排，不含业务规则
  eval/
    run.py       唯一实跑驱动（参数：视频、任务、速度、输出目录），含预算/看门狗/停止/计费
    preflight.py 唯一容量估算
    report.py    唯一对比报告（可传多个运行目录生成多列）
    truth/       草稿真值与标注工具
    diagnostics/ 一次性诊断脚本（保留，不进主流程）
  tools/         sdk.py、capture_native.py、benchmark/probe 脚本
  docs/archive/  旧方案与旧报告原样归档（不删除）
  tests/
```
- 每层只通过明确的数据结构交接（帧 → 实体表 → 待理解列表 → 证据 → 提醒事件 → HUD），层间不互相读内部状态。
- 一个实体表、一个 GPU 队列、一套决策规则；模型只给证据。
- 无用代码（如未启用的 object_detector、盲扫路径若默认关闭可保留在 perception 下并注明）列清单，确认无引用后移入 archive 或删除，在报告中列出。
- `track_pipeline.py` 当前混合了调度、图标触发、结果处理，拆到对应层；行数和单函数长度明显下降，不再一行多语句堆叠。

### 不改行为的验证
- 全部测试通过（按新路径改 import，不删测试）。
- 用阶段 A 实跑保存的缓存（OCR、grounding、精读、分类结果）做离线回放：重构前后产生的轨迹、GPU 派发顺序、提示/确认事件逐条一致。写一个回放对比脚本，结果入报告。
- 阶段 B 不需要新的 GPU 实跑；若回放不一致，修到一致，不能改回放基准。
- 字面量自检：生产代码无场景专属常量。

## 约束（同前）
单 A10G、不加容器、不开新付费选项；每次云端运行先写预算，容器 ≤300 s，跑完确认停止并报计量费用；真值仍为草稿；不动 `agent-v1/` 和 `glasses-hud/`。每阶段完成中文简短汇报；A 的结果不好也如实报告后再进入 B；全部完成后停下。
