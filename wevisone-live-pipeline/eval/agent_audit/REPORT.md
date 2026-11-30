| 能力小项 | 主流程 | 独立原型 |
|---|---|---|
| 懂你：饮品记录与历史 | ✅ `run.py → main.profile_history` | ✅ `run.py → prototype.nextday` |
| 懂你：健康状态提取 | ❌ `run.py → main.dialogue.13` | ✅ `run.py → prototype.dialogue.13` |
| 懂你：偏好单独影响提醒 | ❌ `run.py → main.decision_profile_only` | ❌ `run.py → prototype.proactive_profile_only` |
| 需求：新增与跨会话挂起 | ✅ `run.py → main.nextday` | ✅ `run.py → prototype.nextday` |
| 需求：取消 API | ✅ `run.py → main.cancel_api` | ✅ `run.py → prototype.cancel_api` |
| 需求：自然语言全部取消 | ❌ `run.py → main.dialogue.17` | ✅ `run.py → prototype.dialogue.17` |
| 需求：修改、替换、纠正、顺序 | ❌ `run.py → main.dialogue.2` | ❌ `run.py → prototype.dialogue.2` |
| 经历：已验证时间与截图检索 | ✅ `run.py → main.query.刚才看到什么` | ✅ `run.py → prototype.query.刚才看到什么` |
| 经历：具体店名与不存在目标 | ⚠️ `run.py → main.query.火星咖啡在哪` | ❌ `run.py → prototype.query.火星咖啡在哪` |
| 经历：位置与置信度完整输出 | ⚠️ `run.py → main.query.刚才那家在哪` | ⚠️ `run.py → prototype.query.刚才那家在哪` |
| 主动：任务命中 | ✅ `run.py → main.decision_task` | ✅ `run.py → prototype.proactive_task` |
| 主动：同件事持续去重 | ✅ `run.py → main.decision_task` | ⚠️ `run.py → prototype.proactive_task` |
| 对话：指代与多轮消歧 | ❌ `run.py → main.dialogue.8` | ❌ `run.py → prototype.dialogue.8` |
| 对话：追问、纠错 | ❌ `run.py → main.dialogue.3` | ❌ `run.py → prototype.dialogue.3` |
| 对话：清空前确认 | ❌ `run.py → main.dialogue.6` | ❌ `run.py → prototype.dialogue.6` |
| 对话：闲聊与错字 | ❌ `run.py → main.dialogue.12` | ❌ `run.py → prototype.dialogue.12` |
| 跨天：无视频记忆问答 | ✅ `run.py → main.nextday` | ✅ `run.py → prototype.nextday` |
| 跨天：今天小结 | ⚠️ `run.py → main.summary_api` | ✅ `run.py → prototype.query.今天怎么样` |
| 遗忘：删除偏好 | ❌ `run.py → main.dialogue.14` | ❌ `run.py → prototype.dialogue.14` |
| 遗忘：删除记忆 | ❌ `run.py → main.dialogue.15` | ❌ `run.py → prototype.dialogue.15` |


# 运行范围与证据

运行时间见 `results.json` 内 as_of / created（Unix 秒）；命令 `python3 eval/agent_audit/run.py`，输出 `wrote 63 evidence entries`。表中条目均为 `results.json` 顶层键；✅运行通过，⚠️部分，❌本次实测未具备所述行为，不代表穷尽所有接口。

两库均从只读 SQLite 连接 online backup 到临时目录，退出删除；原库 SHA256 前后相等（`source_integrity`）。主库来自 live-pipeline/runtime/unify-a2/live，原型选用已含验证身份的 agent-v1-restroom-20261107-024351/users/demo-user。没有修改产品、原型，没有启动服务、云、模拟器或 GPU。

原型 ingest/ask 和提醒循环通过 AST 从原文件提取执行，predict 明确替换为固定桩。视觉验证输入也是桩；因此验证的是入库后的检索、路由和提醒逻辑，不是视觉正确率或真模型能力。bridge HTTP 路由未运行；主流程直接调用相同 command 函数。GPU 补理解、真实模型生成均未运行。删除能力的否定结论限定于所列自然语言输入；API 清单见两套 api_inventory，不把源码搜索当运行通过。

# 实测失败例子

- `main.dialogue.2` 输入：不要奶茶了，找咖啡 → 实际：记住了，我会留意。；任务总数 6 → 8。
- `main.dialogue.3` 输入：不对，是奶茶 → 实际：记住了，我会留意。；任务总数 8 → 9。
- `main.dialogue.5` 输入：只停咖啡 → 实际：记住了，我会留意。；任务总数 10 → 11。
- `main.dialogue.6` 输入：全部清空 → 实际：粉面饭，视频 0.5–1.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00002-1.jpg；拾椒 SHIJIAO 川小馆，视频 0.5–10.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00003-1.jpg；漾沙龙 YOUNG，视频 1.5–6.5 秒；任务总数 11 → 11。
- `main.dialogue.8` 输入：刚才那家在哪 → 实际：粉面饭，视频 0.5–1.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00002-1.jpg；拾椒 SHIJIAO 川小馆，视频 0.5–10.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00003-1.jpg；漾沙龙 YOUNG，视频 1.5–6.5 秒；任务总数 11 → 11。
- `main.dialogue.11` 输入：今天天气真好 → 实际：粉面饭，视频 0.5–1.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00002-1.jpg；拾椒 SHIJIAO 川小馆，视频 0.5–10.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00003-1.jpg；漾沙龙 YOUNG，视频 1.5–6.5 秒；任务总数 11 → 11。
- `main.dialogue.12` 输入：找奶差 → 实际：记住了，我会留意。；任务总数 11 → 12。
- `main.dialogue.13` 输入：我腰不舒服 → 实际：粉面饭，视频 0.5–1.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00002-1.jpg；拾椒 SHIJIAO 川小馆，视频 0.5–10.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00003-1.jpg；漾沙龙 YOUNG，视频 1.5–6.5 秒；任务总数 12 → 12。
- `main.dialogue.14` 输入：忘掉我想喝奶茶 → 实际：记住了，我会留意。；任务总数 12 → 13。
- `main.dialogue.15` 输入：删除刚才那条记忆 → 实际：粉面饭，视频 0.5–1.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00002-1.jpg；拾椒 SHIJIAO 川小馆，视频 0.5–10.5 秒，截图 /home/ubuntu/wevisone-modal/live-pipeline/runtime/unify-a2/live/crops/t00003-1.jpg；漾沙龙 YOUNG，视频 1.5–6.5 秒；任务总数 13 → 13。
- `prototype.dialogue.2` 输入：不要奶茶了，找咖啡 → 实际：[{'id': 24, 'session': 'audit', 'ts': 2.0, 'role': 'user', 'text': '不要奶茶了，找咖啡', 'model_raw': 'STUB: no model invoked', 'evidence': '[]'}, {'id': 25, 'session': 'audit', 'ts': 2.0, 'role': 'assistant', 'text': '记住了，我会留意你要找的目标。', 'model_raw':；任务总数 5 → 6。
- `prototype.dialogue.6` 输入：全部清空 → 实际：[{'id': 32, 'session': 'audit', 'ts': 6.0, 'role': 'user', 'text': '全部清空', 'model_raw': 'STUB: no model invoked', 'evidence': '[]'}, {'id': 33, 'session': 'audit', 'ts': 6.0, 'role': 'assistant', 'text': '记住了，我会留意你要找的目标。', 'model_raw': '', ；任务总数 8 → 8。
- `prototype.dialogue.7` 输入：刚才看到什么 → 实际：[{'id': 34, 'session': 'audit', 'ts': 7.0, 'role': 'user', 'text': '刚才看到什么', 'model_raw': 'STUB: no model invoked', 'evidence': '[]'}]；任务总数 8 → 8。
- `prototype.dialogue.14` 输入：忘掉我想喝奶茶 → 实际：[{'id': 45, 'session': 'audit', 'ts': 14.0, 'role': 'user', 'text': '忘掉我想喝奶茶', 'model_raw': 'STUB: no model invoked', 'evidence': '[]'}, {'id': 46, 'session': 'audit', 'ts': 14.0, 'role': 'assistant', 'text': '记住了，我会留意你要找的目标。', 'model_raw':；任务总数 8 → 9。

对应期望：替换应取消旧任务且只新增新任务；纠正只改上一轮目标；只停咖啡应取消咖啡；清空应询问确认且保留待确认状态；指代不明应追问；闲聊不应列出整库；奶差应澄清或纠正；腰不舒服应存健康状态；忘掉和删除应实际删除指定记录。原型 question 路由仅写 user 对话，ingest 本身没有调用 ask，因此表中“无回复”不等于 retrieve API 不可用。

- `prototype.query.火星咖啡在哪` → 返回奈雪的茶及其位置；期望无对应店名证据时明确没看到。主流程该例返回空证据，但规则只筛咖啡类别，不能据此认定精确名称检索通过。
- `main.query.刚才那家在哪` → 返回当日多家实体，未消解“那家”；原型默认返回茶店，也没有用上一轮指代。
- 两套 query 的证据有时间和截图/框；主流程输出不带方向和置信度，原型有画面方向但不输出识别置信度；都不能视为真实地理坐标或路线。
- `prototype.proactive_task` 同一任务/身份在 10 秒提醒，11 秒不提醒，41 秒再次提醒；主流程 `main.decision_task` 重复 hint/resolve 仍只各发一次 hint 和 confirm。
- `main.alert_once` 茶店提醒后仍 pending，符合看到店不等于购买；其现有库实体名“吉野家”却分类为奶茶店，本次不评估视觉分类来源或真值。
- `main.summary_api` 能保存 episode，但“今天怎么样”仍仅列实体；原型 retrieve 返回已完成/挂起数和店名，其“广州商场”是固定描述，不能推广到其他地点。
- 昨天想找的是否找到：两套都按昨天过滤实体，泛问没有关联昨日任务状态；见两套 query.昨天想找的东西找到了吗。nextday 明确切到 11 月 8 日并重开连接，证明昨日偏好/观测可独立于视频读回。

# 原型里有、主流程入口没有的能力

- 健康状态提取：原型 infer.py 的 ingest 写 health（prototype.dialogue.13）；主流程 commands.py 不写（main.dialogue.13）。
- 自然语言“取消全部任务”：原型 ingest 调用 cancel（prototype.dialogue.17）；主流程入口不取消（main.dialogue.17），但 store.cancel API 运行通过。
- 今天小结的完成/挂起统计：原型 memory.py retrieve（prototype.query.今天怎么样），主流程 store.query 仅列实体；create_episode 存摘要但不是完整日总结。
- 明确的画面方向及厕所指示牌不等于入口说明：原型 retrieve（prototype.nextday.memory），主流程 query 只输出视频秒与截图（main.nextday.memory）。

主流程本身已包含画像历史、会话日期、意图历史和 episode，不能把这些列为“仅原型有”。画像提醒两者都只遍历任务；profile-only 实测均没有提醒。对话模型和 GPU 视觉本次未运行，无相关质量结论。
