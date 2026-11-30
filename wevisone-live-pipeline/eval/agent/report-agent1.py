import json,statistics,hashlib
from pathlib import Path
H=Path(__file__).parent;ROOT=H.parents[1]
real=json.loads((H/'real.json').read_text());offline=json.loads((H/'offline.json').read_text());replay=json.loads((H/'replay.json').read_text());bill=json.loads((H/'billing.json').read_text())
scored=[]
for r in real:
 raw=r['event'].get('model_raw');parsed=json.loads(raw) if isinstance(raw,str) else raw
 strict=(parsed['actions']==r['context']['expected_actions']) if parsed else None
 # Initial acceptance D-1 tested presence of a task; freeze stricter semantic recheck here.
 ok=r['pass_effect']
 if r['id']=='D-1':ok=any(i['kind']=='餐厅' for i in r['tasks'])
 scored.append(dict(id=r['id'],real_effect_pass=ok,raw_actions_strict=strict,final_replay_pass=next(x['pass_effect'] for x in replay if x['id']==r['id'])))
(H/'scored.json').write_text(json.dumps(scored,ensure_ascii=False,indent=2))
rows=[
 ('懂你：饮品/健康提取、更新、历史','通过','offline E-preference/E-health；test_profile_correction_and_selective_forget'),
 ('懂你：画像影响回答和建议','通过','test_preference_dedup_reopen；test_profile_correction_and_selective_forget'),
 ('任务：新增、挂起、取消、完成','通过','replay D-0/D-15/D-16/E-complete/E-pending'),
 ('任务：替换、单项纠正','通过','replay D-2/D-5/D-21/E-correction；test_task_lifecycle_correction_focus'),
 ('任务：重点、顺序、仅保留时暂停其他','通过','replay D-3/D-4；test_task_lifecycle_correction_focus'),
 ('任务：跨会话保留','通过','test_confirmation_persistent；test_preference_dedup_reopen'),
 ('经历：时间、画面位置、截图路径、置信度','通过','replay E-recall；test_recall_and_forget'),
 ('经历：具体店名/无证据不编','通过','replay E-empty-target/D-12；test_named_targets_and_generic_restaurant'),
 ('经历：昨天任务与观测关联','通过','replay E-yesterday；test_preference_dedup_reopen'),
 ('主动：任务提醒与持久去重','通过','test_all_frames_deduplicated_semantic_alert_and_native_ack（原有）；test_notification_dedup_persisted'),
 ('主动：纯偏好建议与持久去重','通过','test_preference_dedup_reopen（已验证实体夹具）'),
 ('对话：多轮指代、纠正、澄清选项及选择','通过','replay D-5/D-6/D-7/D-8/E-clarify-answer；test_clarification_selection'),
 ('对话：敏感清空先确认、可取消、状态重建','通过','replay D-9/D-10/E-clear-confirm/E-clear-cancel；test_confirmation_persistent'),
 ('对话：闲聊、识别错字','通过','replay D-13/D-14/E-chat/E-voice'),
 ('对话：真模型原始动作理解','部分','scored.json D-0…D-21：严格动作11/22；由确定性执行器纠偏'),
 ('跨天：无视频重开查昨日偏好与经历','通过','test_preference_dedup_reopen；原核查报告 main.nextday'),
 ('小结：今日观测、完成数、待办数','通过','replay E-summary'),
 ('遗忘：指定偏好/历史版本，保留其他偏好','通过','test_profile_correction_and_selective_forget；replay E-forget-profile'),
 ('遗忘：任务及历史，含已完成任务','通过','test_forget_completed_task；replay E-forget-task'),
 ('遗忘：记忆及关联检索记录，歧义先选','通过','test_recall_and_forget；test_forget_ambiguous_memory_requires_selection'),
 ('连续请求：递增ID、迟到作废、来源','通过','test_request_stale；test_queue_skips_stale'),
 ('服务失败：超时/非法输出兜底与注入标识','通过','test_failure_and_malformed；test_failure_injection_marked'),
 ('真实视频端到端/桥接/视觉补理解','未运行','按任务约束未启动；不把夹具当视觉验收')]
s='| 能力与小项 | 状态 | 运行证据 |\n|---|---|---|\n'+''.join(f'| {a} | {b} | {c} |\n' for a,b,c in rows)
s+='''

# 验收结果与边界

先完成 `live-pipeline-audit/eval/agent_audit/REPORT.md`，再按该报告缺口移植进统一主流程。没有修改 agent-v1、其他 worktree、眼镜 UI；没有 commit。新增文件均在本 worktree。

- `python3 -m unittest discover -s tests`：77 项通过（tests.log），含原有 58 项及新增 19 项；没有下载本地模型、安装大依赖。`git diff --check` 通过。
- `python3 eval/agent/acceptance.py`：最终代码假大脑 40/40 效果通过，原始结果 offline.json。用例共原 model_compare 的 22 条 D + 18 条 E，cases.json 写出上下文、输入、期望动作和效果键；review_checklist.md 定义口径。
- 真模型在同一 Vision 的 Qwen3-4B、单 A10G 跑了一次完整 40 条；real.json 保存每条输入/输出/状态/任务/延迟。没有注入故障、没有规则故障兜底。前置对话采用确定性规则布置，最终输入各调用一次模型；不是所有前置轮也都做了模型推理。
- 初版宽松效果检查是 40/40；复核 D-1 的目标类别后，**原始真模型整条链路为 39/40**（scored.json）。原始模型 D 动作严格相等 **11/22**，不可称为模型本身全对。
- 修复 D-1 后，最终代码用已保存原文做无 GPU 回放：replay.json **40/40**。37 条保留原始模型原文；3 条遗忘事件为避免保存被遗忘内容已脱敏，回放用 none 占位，验证确定性遗忘路径，不能视为这 3 条原文复现。最终收尾新增的选择性遗忘、持久通知去重、GPU耗时计入调度，以及小结统计由本地回归验证，未再付费跑第二遍。
- D 的显式店铺上下文使用数据库副本上的命名夹具（D-fixture.jpg）；E 的记忆问答、小结、指定记忆遗忘使用现有 unify-a2/live/memory.sqlite 的副本。截图路径是证据引用，本次未重新核验图片像素或视觉分类真值。位置仅为画面方向/框，不是经纬度或导航路线。
- 记忆问答先检索证据并送给模型；最终事实由代码渲染时间、方向、截图、置信度，防止自由改写引入事实。没有采用模型任意生成的长答案。健康状态可读回，不提供医学诊断。健康/任意偏好建议仍取决于已有 taxonomy 或字面匹配，没有新增视觉类别。
- 遗忘删除数据库中的指定偏好历史、任务历史、实体版本、对应轨迹/视图/理解和关联文本日志；不删除磁盘原始视频或图片文件，不宣称物理介质取证级擦除。无关对话和独立偏好保留。自动每日定时触发未实现，支持用户询问生成小结并存为普通对话。

# 失败实例：输入 → 实际 → 期望

1. D-1「帮我找一家吃饭的地方」→ 真模型链路原输出「会留意按名称查找」，任务是错误的字面名称 → 期望餐厅类别。原因是规则 targets 把 compile_intents 的按名称查找类型当成了名称，覆盖了模型动作。已保留 real.json 原结果，修复通用吃饭请求及命名目标保留逻辑；test_named_targets_and_generic_restaurant、replay D-1 验证修复。
2. D-4「只看厕所」→ 模型原始动作字段与冻结期望不完全一致 → 期望 set_focus/exclusive，保留其他任务但暂停。最终执行器按确定性路由执行；raw 严格失败仍保留 scored.json。
3. D-8「刚才那家在哪」（两家）→ 原始模型动作严格不符 → 期望先问是哪家；最终执行器返回两个有证据的店名选项，无未确认定位。见 real/replay D-8。
4. D-12 没有店铺证据 → 最终「没看到可靠的匹配记录」；原冻结期望是带选项 clarify。新策略明确拒绝无证据回答，保留两种口径差异。
5. 「找奶差」→ 请求先确认奶茶，不直接改写新增；原 D 也允许澄清替代。见 D-14/E-voice。

模型原始动作失败清单可直接从 scored.json 的 raw_actions_strict=false 获取。没有把执行器纠偏后的成功改写为原始模型成功。

# 耗时、计费和停止证据

'''
s+=f"请求端到端延迟（包含检索、RPC、生成及执行，不含启动/载权重）中位 **{statistics.median(r['latency_s'] for r in real):.3f} 秒**，最大 **{max(r['latency_s'] for r in real):.3f} 秒**。单条见 real.json.latency_s。\n\n"
s+=f"先写 BUDGET.json：预计120–300秒、$0.08–$0.30，600秒停止条件，保守计算$0.60并预留$0.30，计量上限$1。第一次在打包阶段因相对路径 download_model.py 缺失退出，无推理结果；记录保存在 attempt-startup/。修正工作目录后只做一次完整真模型验收。\n\n账单查询首次超时（real-driver.log），后续只读查询成功（billing-check.log/billing.json）。查询时两次启动的应用合计已列费用 **${bill['total_usd']:.8f}**，资源明细包含A10G/CPU/内存；初次失败应用没有已列费用。成功应用 `{json.loads((H/'modal-app.json').read_text())['app_id']}` 已 stopped / tasks=0（apps-final.json）；初次失败也 stopped / tasks=0（apps-before-retry.json）。没有停止其他人的应用。账单为所注明查询时间的快照，不包含账户充值。\n\n"
s+='''# 改动文件与接入范围

新增 assistant/agent/{brain,core,storage}.py、assistant/scheduling/dialogue.py、tests/test_agent.py 和本 eval/agent/ 目录；ARCHITECTURE.md 已更新分层。

既有文件：pipeline.py 创建 Agent 与队列并转发 command/source；input/server.py 透传 source 和 dialogue RPC；cloud/modal_worker.py 为现有 Vision 添加 dialogue；understanding/text_classifier.py 与 cloud/role_image.py 配置缓存文本模型；understanding/worker.py 在既有 GPU 线程先取对话并统计 GPU 用量；memory/store.py 的 pending 支持优先顺序和暂停；decision/evidence.py 在已验证实体后触发画像建议；display/bridge.py 持久去重原两阶段通知；contracts.py 扩充来源接口/提醒阶段；config.yaml 添加 agent 模型、超时和失败注入配置。视觉模型、像素推理、验证门槛、原队列候选策略均未改。

不会另起并行 GPU 线程；优先级在下一次派发时生效，正在执行的 GPU 生成不能抢占。任务重点通过 priority 顺序和 paused 候选过滤生效。模型更换需兼容缓存镜像，当前配置只实测 Qwen3-4B；没有实测 Qwen3-VL。/state 增加 agent 字段，未改眼镜端界面。原有 agent-v1 未被继续维护。
'''
(H/'REPORT.md').write_text(s)
