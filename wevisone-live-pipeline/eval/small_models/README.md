# 小模型 CPU 测量

评测代码与报告归档于此，不修改产品代码。`REPORT.md` 为中文报告；分类标签是待协调 Claude 复核的初标。

复现完整测量（需先按当前费率重新核预算，不自动花费）：

```bash
modal run eval/small_models/run.py --stage cache
modal run eval/small_models/run.py --stage 2
modal run eval/small_models/run.py --stage 4
modal run eval/small_models/run.py --stage server2
modal run eval/small_models/run.py --stage server4
modal run eval/small_models/run.py --stage clip2
modal run eval/small_models/run.py --stage clip4
modal run eval/small_models/run.py --stage board2
modal run eval/small_models/run.py --stage board4
modal run eval/small_models/run.py --stage native2
modal run eval/small_models/run.py --stage native4
modal run eval/small_models/run.py --stage simple2
modal run eval/small_models/run.py --stage simple4
python3 eval/small_models/analyze.py
python3 eval/small_models/annotate.py
python3 eval/small_models/finish_report.py
```

`continue.py` 是本次运行的恢复控制器，先修复最初2核分类，再串行完成余下阶段。固定revision已经写入主脚本，正常复现不需要分类恢复。其每阶段启动前查账并保留下一阶段最大资源成本余量。

- `config.json`：目标名称、窗口、匹配与阈值；`taxonomy.json`：原始taxonomy副本；`probes.json`：五条指定品牌探针。
- `a2.json`：33条事件、精读文字、原始分类证据、精读实际视图来源、初标。
- `result-2.json` / `result-4.json`：合并后的原始测量；`server-result-*.json`：服务器识别器与反例候选路线补测；`class-result-2.json`：2核分类恢复。
- `metrics.json`：逐配置命中、原始读字、严格单框计数；`classification_metrics.json`：33条分类预测。
- `manual_review.json`：仅用于事后评估的厕所人工位置/检测框目视核对，不参与检测或候选生成。
- `BUDGET.md`、账单JSON、`cleanup.json`、`delivery_receipt.json`：预算、费用与清理交付证据。

模型与原始帧只在Modal；本机仅JSON、日志与少量已标注图。所有推理显式CPU；正式测量的2/4核和8GiB均设硬上限，最小容器0，单函数最大1，串行调用，缩容2秒。模型权重缓存卷为独立 `irisview-small-models-cache`，交付后删除以停止长期存储计费。

CLIP最终数据使用understandings精读实际视图+crop_job边距重建；`clip-exact-result-*.json`为更正测量，旧best-view数据保留。`board-result-*.json`为按通用OCR空间关系聚合整牌后的路线；旧单词外扩路线保留。

版本归档范围见 REPORT.md 末尾；原始结果、日志及重复交付目录不入库。
