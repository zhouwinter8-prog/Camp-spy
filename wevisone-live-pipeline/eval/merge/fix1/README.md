# 修复轮证据索引

- 根因：ROOT-CAUSES.md；旧数据快照 root-evidence.json、逐帧 diagnose.log 和两张 contact.jpg。
- 离线：replay.json（串店、非法JSON、纯图标触发），classification-parser-replay.json（实际完整菜单类别），upgrade-replay.json（实际OCR与分类补足确认）、direction-replay.json（实际方向回答解析）。均无GPU调用。
- 120项单测：unit.log。
- 真测量与预算：measure.json、measure.log、budget.json、preflight-1.json、preflight-1.5.json；bill.py顺序查全部本轮App，billing-total.json为最后查询快照。
- 完整冻结代码广州：../../../runtime/fix1-guangzhou-verified/；完整商场：../../../runtime/fix1-mall/。原生录屏 simulator-inference.mp4、前后截图、OCR/模型原文、SQLite、代码哈希均在对应目录。
- 保留的调试失败完整轮：fix1-guangzhou-15（ID冲突无HUD回执），fix1-guangzhou-final（高置信升级被相似度抑制），fix1-guangzhou-complete（方向格式覆盖不足）。不拿这些早期成功子项拼接冒充最终一轮。
- 汇总脚本 finalize.py、记忆污染/重复检查 check_memory.py；最终 live-summary.json、memory-checks.json、freeze-equality.json 和 comparison/。

不 commit、不集成、不传 Mac；Google Drive由Claude处理。
