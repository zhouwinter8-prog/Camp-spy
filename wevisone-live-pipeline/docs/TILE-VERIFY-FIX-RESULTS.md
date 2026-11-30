# TILE-VERIFY-FIX：离线未过门槛，停止后续阶段

2026-11-07，分支 `refactor/track-pipeline`。真值仍为草稿。

## 结果

打包修复成功，配置导入和两个既有模型加载通过，第一次获准重新启动即产出了完整模型回答。没有使用剩余一次启动额度，因为它只允许用于尚未产生回答的启动失败，不能用于重试未过门槛的评测。

| 验收项 | 要求 | 实测 |
|---|---|---|
| 厕所正例牌级答“有” | ≥3/4 | **1/4，不通过** |
| 含厕所图标块真正答“有” | 定位到正确块 | **0/4**；唯一正例牌的 yes 在错误块 |
| 4 张反例牌误报 | 0 | **4 张均误报** |
| 反例块误报 | 0 | **7 块**（含正例牌上 1 个非图标块） |
| 出口跨任务检查 | 与草稿一致、零误报 | 误报 0；26 个块仅 1 个负例回答“没有”与标注一致，其余 25 个均 invalid（包括 2 个出口正例），**不一致** |

52 个回答中：yes 7、no 1、invalid 44。模型多次复述 `有+箭头方向`，也返回 `<ref>类别词</ref><point>坐标</point>` 定位格式。后者不符合约定的开头判定，保留为 invalid。另有明确以“有”开头的错误回答，例如非图标块“有，位于图像的左上部分。”。因此问题既有回答协议不稳定，也有反例误报，不能靠继续放宽解析宣称通过。

## 本轮修正

- 离线准备与云端驱动均直接调用生产 `board_tiles(view)`，不使用旧 crops 截图、不另写切块算法。驱动会检查原帧存在、块数及坐标与推理前标注一致。
- 8 张输入均来自 A2 的 1920×1080 原帧，关联数据库 `track_views` 行。p1/p2 的 raw track_views 框只是 OCR 片段，因此使用同一数据库 `board_precise_job.view.box` 中已记录的生产扩展牌框，并保留关联行号；p3/p4 和反例使用 track_views 原框。所有框来源、原帧路径和帧号均写在真值文件。
- slow15 的两张正例替换为 A2 同一物理牌的 frame 55/57；反例是同一场景出口/文字牌的重复视图。不是独立留出集，不据此声称泛化。
- 实际共 **26 块、52 问**（早期进度口头写作 28/56，系加总错误，已更正）。人工在推理前检查拼图并标注块级真值；`runtime/tile-verify-fix/offline/contact.jpg` 保留供核对。
- 解析按开头判定 yes/no/unclear，复述问句或答案模板为 invalid；方向从全句查找，yes 无方向时为“未知”。保留每块原文。
- 新启动最多两次且每次先预算；任意一次产生回答后禁止再启动离线评测。运行时曾检查 2 GB 可用空间门槛；用户随后取消该约束，代码已移除停止条件，仍记录空间用量。
- 52 项本地测试全部通过，包括原有测试、解析样例、两帧投票/重问上限，以及原帧优先与坐标缩放测试。最后的空白字符归一化在 52 条缓存上重放，判定和方向逐条不变，无额外 GPU 调用。

## 预算、计量和空间

- 本轮启动前空闲约 3.80 GB；预算墙钟 65–230 秒、GPU 35 秒、费用 $0.02–0.10，硬停止 250 秒。
- 单 A10G，原有模型配置，未调用 Screen，没有新增模型或容器拓扑。
- 应用 `ap-DuyLvc7ZS6r6AoyGow3Nrm`，19:10:18 创建、19:11:12 停止（北京时间），约 54 秒，低于 300 秒。启动/config/model 就绪回执保存在 startup.json。
- 模型问题批次 GPU 时间 **8.9651 秒**，应用计量 **$0.007371**（包含应用启动等资源用量，不能与纯推理秒数混同）。结束后复核 **stopped、0 tasks**。
- 上轮启动失败应用 `ap-ZjAhVzE86e1n4Qg7Q67rc9` 已停，计量 $0.00001153。两轮应用累计 $0.00738253。
- 本轮新产物约 **0.62 MB**（包含切块、拼图、原始回答与回执）；复用已有原帧，没有新增原帧或录屏，未删除其他文件。结束时剩余约 **3.76 GB**。运行数据目录 `runtime/tile-verify-fix/`。

## 后续阶段状态

离线门槛失败，依要求停止：未接入唯一 GPU 队列/当前框高亮、未归档生产 CPU 切图及中性问句、未做容量验收、未做 1.5 倍实跑、没有新视频或 Mac 传输。A2 行为没有切换到未验证的新机制。

| 实跑对照 | A2 | 本轮 |
|---|---|---|
| GPU 秒 | 26.8093 | 未实跑，离线 8.9651 秒不能替代 |
| 厕所提示/确认/高亮 | 无/无/0 | 未实跑 |
| 吉野家、奈雪、错确认两口径 | 见 A2 归档报告 | 无新实跑数据，不能比较退化 |

## 逐块原始回答及耗时

| 图 | 块 | 任务 | 草稿 | 解析 | 方向 | 回答原文 | 分摊 GPU 秒 |
|---|---:|---|---|---|---|---|---:|
| p1 | 0 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.3335 |
| p1 | 0 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.3335 |
| p1 | 1 | 厕所标识 | False | invalid | None | &lt;ref&gt;厕所/洗手间/卫生间/restroom/toilet&lt;/ref&gt;&lt;point&gt;&lt;930&gt;&lt;562&gt;&lt;/point&gt;，Total number: 1. | 0.3335 |
| p1 | 1 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;810&gt;&lt;552&gt;&lt;/point&gt;，Total number: 1. | 0.3335 |
| p1 | 2 | 厕所标识 | True | invalid | None | 有+箭头方向 | 0.3335 |
| p1 | 2 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.3335 |
| p1 | 3 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.3335 |
| p1 | 3 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;471&gt;&lt;104&gt;&lt;790&gt;&lt;/box&gt; | 0.3335 |
| p2 | 0 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1077 |
| p2 | 0 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.1077 |
| p2 | 1 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1077 |
| p2 | 1 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.1077 |
| p2 | 2 | 厕所标识 | False | yes | 右转 | 有 + 向右箭头方向 | 0.1077 |
| p2 | 2 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;472&gt;&lt;572&gt;&lt;550&gt;&lt;687&gt;&lt;/box&gt; | 0.1077 |
| p2 | 3 | 厕所标识 | True | invalid | None | 有+箭头方向 | 0.1077 |
| p2 | 3 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;552&gt;&lt;717&gt;&lt;/point&gt; | 0.1077 |
| p3 | 0 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1624 |
| p3 | 0 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;599&gt;&lt;290&gt;&lt;735&gt;&lt;633&gt;&lt;/box&gt; | 0.1624 |
| p3 | 1 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1624 |
| p3 | 1 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;729&gt;&lt;500&gt;&lt;/point&gt; | 0.1624 |
| p3 | 2 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1624 |
| p3 | 2 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;356&gt;&lt;90&gt;&lt;700&gt;&lt;/box&gt; | 0.1624 |
| p3 | 3 | 厕所标识 | True | invalid | None | &lt;ref&gt;厕所/洗手间/卫生间/restroom/toilet&lt;/ref&gt;&lt;point&gt;&lt;556&gt;&lt;600&gt;,&lt;620&gt;&lt;599&gt;&lt;/point&gt;<br>Total number: 2. | 0.1624 |
| p3 | 3 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;677&gt;&lt;600&gt;&lt;/point&gt; | 0.1624 |
| p4 | 0 | 厕所标识 | False | invalid | None | &lt;ref&gt;厕所/洗手间/卫生间/restroom/toilet&lt;/ref&gt;&lt;box&gt;&lt;224&gt;&lt;0&gt;&lt;600&gt;&lt;688&gt;&lt;/box&gt;，所以答案是：有+箭头方向，箭头方向为：向左。 | 0.2117 |
| p4 | 0 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;594&gt;&lt;417&gt;&lt;/point&gt; | 0.2117 |
| p4 | 1 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.2117 |
| p4 | 1 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.2117 |
| p4 | 2 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.2117 |
| p4 | 2 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;31&gt;&lt;521&gt;&lt;/point&gt; | 0.2117 |
| p4 | 3 | 厕所标识 | True | invalid | None | &lt;ref&gt;厕所/洗手间/卫生间/restroom/toilet&lt;/ref&gt;&lt;point&gt;&lt;542&gt;&lt;608&gt;,&lt;602&gt;&lt;609&gt;&lt;/point&gt; | 0.2117 |
| p4 | 3 | 出口标识 | False | invalid | None | &lt;ref&gt;出口/exit&lt;/ref&gt;&lt;point&gt;&lt;660&gt;&lt;625&gt;&lt;/point&gt; | 0.2117 |
| n1 | 0 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1087 |
| n1 | 0 | 出口标识 | True | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;67&gt;&lt;125&gt;&lt;572&gt;&lt;/box&gt; | 0.1087 |
| n1 | 1 | 厕所标识 | False | yes | 未知 | 有&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;135&gt;&lt;825&gt;&lt;518&gt;&lt;/box&gt; | 0.1087 |
| n1 | 1 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;208&gt;&lt;98&gt;&lt;512&gt;&lt;/box&gt; | 0.1087 |
| n2 | 0 | 厕所标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;62&gt;&lt;135&gt;&lt;562&gt;&lt;/box&gt; | 0.1087 |
| n2 | 0 | 出口标识 | True | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;288&gt;&lt;729&gt;&lt;608&gt;&lt;910&gt;&lt;/box&gt; | 0.1087 |
| n2 | 1 | 厕所标识 | False | yes | 左前 | 有，位于图像的左上部分。 | 0.1087 |
| n2 | 1 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;208&gt;&lt;108&gt;&lt;506&gt;&lt;/box&gt; | 0.1087 |
| n3 | 0 | 厕所标识 | False | yes | 右转 | 有+向右箭头方向 | 0.1126 |
| n3 | 0 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.1126 |
| n3 | 1 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1126 |
| n3 | 1 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;208&gt;&lt;910&gt;&lt;960&gt;&lt;/box&gt; | 0.1126 |
| n4 | 0 | 厕所标识 | False | yes | 向后 | 有 + 向下箭头方向 | 0.1126 |
| n4 | 0 | 出口标识 | False | no | None | 没有 | 0.1126 |
| n4 | 1 | 厕所标识 | False | invalid | None | 有+箭头方向 | 0.1126 |
| n4 | 1 | 出口标识 | False | invalid | None | 有+箭头方向 | 0.1126 |
| n4 | 2 | 厕所标识 | False | yes | 未知 | 有&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;413&gt;&lt;1000&gt;&lt;763&gt;&lt;/box&gt; | 0.1682 |
| n4 | 2 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;413&gt;&lt;1000&gt;&lt;763&gt;&lt;/box&gt; | 0.1682 |
| n4 | 3 | 厕所标识 | False | yes | 向后 | 有 + 向下箭头方向 | 0.1682 |
| n4 | 3 | 出口标识 | False | invalid | None | 有+箭头方向&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;453&gt;&lt;570&gt;&lt;783&gt;&lt;/box&gt; | 0.1682 |

```json
{
  "status": "draft",
  "positive_board_recalled": 1,
  "positive_board_total": 4,
  "negative_board_false_positives": [
    "n1",
    "n2",
    "n3",
    "n4"
  ],
  "negative_tile_false_positives": [
    [
      "p2",
      2,
      "厕所标识"
    ],
    [
      "n1",
      1,
      "厕所标识"
    ],
    [
      "n2",
      1,
      "厕所标识"
    ],
    [
      "n3",
      0,
      "厕所标识"
    ],
    [
      "n4",
      0,
      "厕所标识"
    ],
    [
      "n4",
      2,
      "厕所标识"
    ],
    [
      "n4",
      3,
      "厕所标识"
    ]
  ],
  "exit_tile_mismatches": [
    [
      "p1",
      0,
      "出口标识"
    ],
    [
      "p1",
      1,
      "出口标识"
    ],
    [
      "p1",
      2,
      "出口标识"
    ],
    [
      "p1",
      3,
      "出口标识"
    ],
    [
      "p2",
      0,
      "出口标识"
    ],
    [
      "p2",
      1,
      "出口标识"
    ],
    [
      "p2",
      2,
      "出口标识"
    ],
    [
      "p2",
      3,
      "出口标识"
    ],
    [
      "p3",
      0,
      "出口标识"
    ],
    [
      "p3",
      1,
      "出口标识"
    ],
    [
      "p3",
      2,
      "出口标识"
    ],
    [
      "p3",
      3,
      "出口标识"
    ],
    [
      "p4",
      0,
      "出口标识"
    ],
    [
      "p4",
      1,
      "出口标识"
    ],
    [
      "p4",
      2,
      "出口标识"
    ],
    [
      "p4",
      3,
      "出口标识"
    ],
    [
      "n1",
      0,
      "出口标识"
    ],
    [
      "n1",
      1,
      "出口标识"
    ],
    [
      "n2",
      0,
      "出口标识"
    ],
    [
      "n2",
      1,
      "出口标识"
    ],
    [
      "n3",
      0,
      "出口标识"
    ],
    [
      "n3",
      1,
      "出口标识"
    ],
    [
      "n4",
      1,
      "出口标识"
    ],
    [
      "n4",
      2,
      "出口标识"
    ],
    [
      "n4",
      3,
      "出口标识"
    ]
  ],
  "missing": [],
  "gpu_seconds": 8.965133428573608,
  "passed": false
}
```

单块耗时为共享批次时长按槽位均摊，非独立实测。真值为同一场景重复视图草稿，不作为留出集泛化证据。
