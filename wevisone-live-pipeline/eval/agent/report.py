"""Render the current model-first report from preserved measurements."""
import hashlib
import json
import statistics
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def load(name):
    return json.loads((HERE / name).read_text())


def table():
    rows = [
        ('模型合法输出优先；不按输入关键词覆盖', '通过', 'test_model_none_overrides_keyword_request / test_model_other_target_is_used'),
        ('未知目标按 taxonomy/现有数据澄清', '通过', 'test_unknown_target_clarifies_without_fallback'),
        ('清空和删除经历记忆强制确认', '通过', 'test_model_clear_cannot_execute / test_recall_and_forget'),
        ('指代候选 0 / 1 / 多个', '通过', 'test_reference_zero / one / many'),
        ('纠正找不到旧任务时用上轮记录或澄清', '通过', 'test_missing_old_target_uses_last_change / without_last_clarifies'),
        ('确认、取消、无关输入、状态重开', '通过', 'test_confirmation_persistent / test_unclear_confirmation_preserves_pending'),
        ('模型申请确认的普通动作可确认后执行', '通过', 'test_model_requested_confirmation_executes_grounded_action'),
        ('失败时才用通用规则；来源、迟到作废', '通过', 'test_failure_and_malformed / test_request_stale / test_queue_skips_stale'),
        ('短卡片 ≤12 字；长证据独立保留', '通过', 'test_short_cards_keep_full_evidence / test_failure_and_malformed'),
        ('删除测试原话和旧规则覆盖入口', '通过', 'source-search-agent2.log；test_fallback_source_has_no_acceptance_phrases'),
        ('同格式自定义用例和输出路径', '通过', 'test_custom_case_and_output_paths / test_prefix_is_model_input；cli-agent2.log'),
        ('可重复运行；每次预算检查', '通过', 'test_repeat_requires_budget_not_once_flag / test_failed_stop_keeps_reservation'),
        ('原 40 题模型语义与最终效果', '部分', 'real-agent2.json / replay-agent2.json；失败逐条保留'),
    ]
    return '| 检查项 | 状态 | 运行证据（tests-agent2.log 与对应脚本） |\n|---|---|---|\n' + ''.join(
        f'| {name} | {status} | {evidence} |\n' for name, status, evidence in rows)


def failures(results):
    output = []
    for result in results:
        if result['pass_effect'] is not False:
            continue
        expected = json.dumps(result['context']['expected_actions'], ensure_ascii=False)
        output.append(f"- `{result['id']}` 输入「{result['input']}」 → 卡片「{result['reply']}」；模型原文 `{result['model_raw']}`。冻结期望 `{expected}`；状态 `{result['state']['status']}`，选项 `{result['state']['options']}`。")
    return '\n'.join(output)


def main():
    measured = load('real-agent2.json')
    replay = load('replay-agent2.json')
    ledger = load('budget-agent2.json')
    receipt = ledger['runs'][0]
    folder = HERE / ('real-agent2-run-' + receipt['id'])
    billing = json.loads((folder / 'billing.json').read_text())
    strict = sum(row['raw_actions_match'] for row in measured)
    correct = sum(row['pass_effect'] is True for row in replay)
    durations = [row['latency_s'] for row in measured]
    document = table() + '\n\n# 本轮结果\n\n'
    document += f'''按 TASK-AGENT2.md 改成模型优先；没有 commit。本轮结果不能与上一版规则优先的 40/40 相提并论。上一版报告保存在 REPORT-AGENT1.md。

| 指标 | 本轮结果 | 证据 |
|---|---:|---|
| 原始模型动作逐字段严格匹配 | {strict}/40 | real-agent2.json.raw_actions_match |
| 最终执行器效果正确 | {correct}/40 | replay-agent2.json.pass_effect |
| 最终输入走失败兜底 | 0/40 | real-agent2.json.state.fallback |
| 全部对话轮走失败兜底 | 0/53 | 40 条最终输入及 13 条 prefix |

原始在线检查为 29/40，未修改 real-agent2.json；在线原始统计在运行目录 summary.json。最终执行器 32/40 是同一批 **53 条完整原文**的离线回放，不是第二次真模型推理。差额来自：D-14 的原始期望本就允许直接新增，旧 effect 却只接受澄清；E-empty-target 的「未发现」属于无证据否定，旧判分仅接受「没」；E-forget-profile 的旧历史值保留问题，经通用数据匹配修复后回放通过。原始结果和最终回放均保留，未覆盖在线失败记录。

严格匹配保持原 cases.json.expected_actions 的字段和值，不做目标别名归一；例如「咖啡店」与「咖啡」严格不等。E 系列还有只写动作名的旧占位期望，因此这个数表示冻结字段相等，不表示只有这些输入语义可理解。最终效果按持久任务、画像、选项和 evidence 判定。删除经历记忆按最新要求判定为先确认，不把尚未删除误判为失败。cases.json 的 40 条输入未按本轮输出重写。

# 实现与底线

正常路径是 `brain → validate → policy.guard → executor`。合法动作不再调用关键词路由。primary 模块不读取自然语言关键词判断意图；query_memory 的种类、日期偏移及目标由模型指定，代码检索后将事实放入 `/state.agent.evidence`。普通闲聊或错误 none 动作不会被代码擅自改成记忆查询，这也是 E-summary 暴露语义失败的原因。

校验器只根据 taxonomy、已存任务/实体/画像查找目标。新目标不能任意注册，找不到时给最近候选；自由画像事实仍可存储。未知具体店名查询无证据时返回未看到。replace_task 的旧目标不存在时只用对话状态中的上次改动，仍不唯一就澄清。模型直接给出一个真实店名/任务时，代码无法凭原话关键词断定它其实误解了用户指代，D-6 等失败据实保留。

clear_all 和 scope=memory 的 forget 无论模型 needs_confirm 如何都先确认；状态存数据库，确认执行快照。判断不清会继续询问，不执行。task/profile 的 forget 保留原范围语义；删除偏好时按数据值匹配历史，保留其他值。遗忘不删除磁盘上的原始视频/图片，不宣称物理取证级擦除。

失败仅因模型超时、报错或 JSON/字段非法触发 fallback.py。它仅使用 taxonomy descriptors 与通用句式，不含具体测试原话/目标词表；正常合法 none、澄清、安全阻止都不记为兜底。错误信息放 error/fallback/injected；卡片无长异常前缀。证据详情从卡片移到 state，真实位置仍只有画面方向/框，不是地图导航。

代码拆为 core（请求）、brain（协议）、policy（结构与底线）、targets（数据匹配）、executor（动作）、mutations（写库）、recall（证据）和 fallback（失败规则）。所有 agent 函数最长 26 行，见 final-agent2-checks.json；一行一个语句并使用有意义变量名。ARCHITECTURE.md 已更新。

# 失败实例

''' + failures(replay)
    document += '''

这些失败没有用测试关键词修补：D-6、D-18、D-19 是模型错误消解或遗漏范围冲突；E-summary 漏掉小结意图；E-parallel 漏掉并列目标；E-forget-memory 把经历删除误判成偏好删除；E-forget-task 因数据库副本存在两条对应任务而进入澄清，没有静默删除多条；E-voice 保守期望澄清，但模型直接归一后新增。所有情况可检查对应 raw、任务表和状态，未声称 40 条全过。

# 脚本与运行方式

```bash
python3 -m unittest discover -s tests
python3 eval/agent/real.py --cases /absolute/cases.json --out /absolute/results.json
python3 eval/agent/acceptance.py --cases /absolute/cases.json --out /absolute/offline.json
python3 -m eval.agent.replay_agent2 --cases eval/agent/cases.json \\
  --recorded eval/agent/real-agent2.json --out eval/agent/replay-agent2.json
```

用例格式沿用 cases.json；可选 tasks、profiles、history、fixture_memory、pending、day、source、prefix。prefix 是真实模型输入，不按 ID 注入动作；expected_actions/effect 不送给模型。D 的明确店名使用数据库副本上的 fixture，其他经历记忆用统一库只读备份。测试数据库用后删除。unknown effect 明确 unscored，不冒充通过。offline 入口无模型时只验证失败路径，不再输出一个虚假的“假大脑40/40”。

每次 real.py 先按用例数量及前置轮数检查固定的本任务累计 ledger（CLI 不提供更换账本绕过额度的参数），预留 conservative_rate × hard_wall + reserve，余额不足在导入 Modal 前拒绝。运行结束停止本次 App、确认零任务并查询账单后结算；没有只能跑一次的标记。账单或停止未确认时继续占用预留，避免下轮超支。可再次运行，须有足够余额。

# 搜索与测试证据

```bash
rg -n '奶差|腰不舒服|前面那个|中医馆|def deterministic|chosen.*deterministic|compile_intents' assistant/agent --glob '*.py'
```

无匹配，退出码 1（source-search-agent2.log）。搜索限定生产 agent Python 源码，测试夹具保留原输入。few-shot 示例与验收输入不完全相同，单元测试检查无交集。

大脑本轮及原有回归共 95 项通过：原有 58 项回归、19 项改为显式假大脑的执行器契约，以及新增 18 项模型优先/底线/自定义验收/预算等测试。最终全 worktree 测试为 108 项全部通过（tests-agent2.log），另外 13 项来自同一工作目录中并行加入的语音/ASR 测试，并非本任务实现。迁移旧测试是因为原先用 none 假大脑仍期待按原话执行的断言与新要求矛盾；现在每项明确提供应执行的模型动作，不以产品规则偷答。`git diff --check` 通过。

# 延迟、费用和停止

'''
    document += f'''最终输入端到端延迟中位 **{statistics.median(durations):.3f} 秒**，最大 **{max(durations):.3f} 秒**，不含启动载权重；每条及前置轮延迟均在 real-agent2.json。模型为现有 Vision 内已加载的 Qwen3-4B，A10G、max_containers=1，没有新模型、GPU 线程或容器拓扑。

先写运行目录 budget.json：53 次调用，预计 204 秒，计算估计 $0.204；保守预留 $0.46（360 秒 × $0.001/s + $0.10），本任务累计上限 $0.50。应用 `{billing['app_id']}` 已 stopped / tasks=0（运行目录 apps-final.json）。已列账单 **${billing['cost_usd']:.8f}**，包括 GPU/CPU/内存（billing.json）；ledger 已结算，可审计剩余额度。没有停止其他应用。

没有启动 bridge、模拟器或视频推理，不触碰指定端口/显示器。没有本地模型下载、大依赖安装或其他 worktree/agent-v1 修改。源数据库哈希与核查前一致（final-agent2-checks.json）。本轮新增/重写仅 agent 层、tests/test_agent*.py、eval/agent/ 和架构说明；上一轮接入文件的未提交改动仍保留，未再次改视觉识别策略。同工作目录里的 voice/ASR 并行改动保持原样，不计为本任务成果。
'''
    (HERE / 'REPORT.md').write_text(document)


if __name__ == '__main__':
    main()
