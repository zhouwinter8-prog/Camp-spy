"""Render the observed live results; never replace raw results with expectations."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('|', '\\|')


def model_outputs(rows):
    outputs = []
    for raw in rows:
        try:
            outputs.append(json.loads(raw))
        except (ValueError, TypeError):
            outputs.append(raw)
    return outputs


def display_actions(groups):
    return [[{k:v for k,v in item.items() if k != 'compiled'} for item in group] for group in groups]


def tasks(state):
    return [row for row in state.get('intents', []) if row['status'] == 'pending']


def main():
    data = json.loads((HERE/'results.json').read_text())
    ledger_path = HERE/'billing-total.json'
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
    checks = []
    expected = {1: {'奶茶店', '厕所'}, 2: {'咖啡店', '厕所'}, 3: {'奶茶店', '厕所'}}
    for row in data['steps']:
        i = row['index']
        before, after = tasks(row['state_before']), row['tasks']
        kinds = {'厕所' if t['kind'] == '厕所标识' else t['kind'] for t in after}
        agent = row['state'].get('agent', {})
        voice = row['state'].get('voice', {})
        error = row['response'].get('error')
        if i in expected:
            passed = kinds == expected[i] and len(after) == 2 and not error and not agent.get('fallback')
            if i > 1:
                passed = passed and [t for t in before if t['kind']=='厕所标识'] == [t for t in after if t['kind']=='厕所标识']
        elif i == 4:
            passed = before == after and agent.get('status') == '待确认' and row['pending'] and row['pending'].get('type') == 'confirm'
        elif i == 5:
            passed = before == after and row['pending'] is None and any('cancel' == a.get('action') for actions in row['final_actions'] for a in actions)
        elif i == 6:
            passed = before == after and not row['brain_calls'] and not row['agent_events'] and not error and row['response'].get('request_id') is None
        elif i == 7:
            passed = before == after and not row['brain_calls'] and not row['agent_events'] and voice.get('state') == 'error' and voice.get('injected') and error == 'asr-injected-failure'
        else:
            evidence = agent.get('evidence', [])
            original_ids = {e['id'] for e in data.get('memory_entities', [])}
            evidence_ids = {e.get('id') for e in evidence}
            passed = bool(evidence) and evidence_ids <= original_ids and before == after and not agent.get('fallback')
        checks.append(dict(index=i, passed=bool(passed)))
    count = sum(c['passed'] for c in checks)
    lines = ['# 真 Modal 语音协同验证报告', '',
        f'8 步结果：**{count}/8 通过**。连续语音端到端测量：**{len(data["latency"])} 次**。未 commit。', '',
        '## 运行条件', '',
        '- 本机真实 HTTP bridge：`127.0.0.1:18767`，使用生产 Handler、Pipeline、agent、对话队列和 verifier；不启动模拟器，不送视频。',
        '- 识别调用已部署的 `irisview-asr`（CPU）；大脑调用现有 Vision 类中的 Qwen3-4B（A10G，max_containers=1）。验证脚本使用仅提供 dialogue 的 backend 适配器，省去无视频时无用的 OCR 容器预热；没有假识别、假模型或替换模型输出。',
        '- 测试数据库来自指定统一记忆库的 SQLite backup；仅在副本清空旧 tasks、dialogue、agent 状态及对应任务历史，保留实体、观测版本和原 session 日期。未合成观测证据。',
        f'- 原库 SHA-256：`{data["source_sha256_after"]}`；执行前后'+('一致。' if data['source_unchanged'] else '**不一致，需调查。**'),
        '- TTS 在 ASR 容器生成/复用 Volume 的 fixtures-v1，ffmpeg 转为 16 kHz 单声道 s16le。PCM 仅在本机内存中传给 HTTP，未将音频大文件落盘；原始结果中保留来源、时长与哈希。',
        f'- ASR 冷启动诊断 {data.get("asr_cold_ms",0)/1000:.3f} s；Vision 预热 {data.get("vision_cold_ms",0)/1000:.3f} s；总运行及清理 {data["wall_s"]:.1f} s。冷启动不计入后面的热服务延迟。', '',
        '## 8 步跨输入方式对话', '',
        '| 步骤 | 方式与输入 | 识别文字 | 模型原始输出 | 最终动作 | 最终效果 / agent 状态 | 通过 |',
        '|---|---|---|---|---|---|---|']
    for row, check in zip(data['steps'], checks):
        effect = ', '.join(f'{t["id"]}:{t["kind"]}' for t in row['tasks']) or '无任务'
        agent = row['state'].get('agent', {})
        voice = row['state'].get('voice', {})
        effect += '；'+agent.get('status','')+'；'+row['response'].get('reply','')
        if row['index'] == 6:
            effect += '；无 ASR/大脑调用，request_id 不变'
        if row['index'] == 7:
            effect += f'；voice={voice.get("state")}, injected={voice.get("injected")}'
        if row['index'] == 8:
            effect += f'；{len(agent.get("evidence",[]))} 条原库证据'
        lines.append(f'| {row["index"]} | {row["mode"]}：{row["input"]} | {row["recognized"] or "—"} | {compact(model_outputs(row["model_raw"])) if row["model_raw"] else "未调用"} | {compact(display_actions(row["final_actions"])) if row["final_actions"] else "无"} | {effect} | {"通过" if check["passed"] else "失败"} |')
    lines += ['', '各步分段延迟（ms）：', '',
        '| 步骤 | ASR 推理 | ASR RPC 总耗时 | 大脑 RPC（不含本机排队） | 大脑 GPU | HTTP 端到端 |',
        '|---|---:|---:|---:|---:|---:|']
    for row in data['steps']:
        asr = row['asr'] or {}
        lines.append(f'| {row["index"]} | {asr.get("infer_ms",0):.2f} | {asr.get("total_ms",0):.2f} | {row["brain_rpc_ms"]:.2f} | {row["brain_gpu_ms"]:.2f} | {row["e2e_ms"]:.2f} |')
    lines += ['', '## 10 次连续端到端延迟', '',
        f'同一音频「找奶茶和厕所」，{data.get("latency_fixture",{}).get("audio_s",0):.3f} 秒。仅补尾部静音，不截断口令。连续向 `/voice` 发出 10 次请求，从发送请求到取得 reply 计时；测量之间无预热、状态查询或其他模型命令。', '',
        '| 次数 | ASR 推理 ms | ASR RPC 总 ms | 大脑 RPC ms | 大脑 GPU ms | HTTP 端到端 ms | error |',
        '|---|---:|---:|---:|---:|---:|---|']
    for row in data['latency']:
        asr = row['response']['asr']
        lines.append(f'| {row["index"]} | {asr["infer_ms"]:.2f} | {asr["total_ms"]:.2f} | {row["brain_rpc_ms"]:.2f} | {row["brain_gpu_ms"]:.2f} | {row["e2e_ms"]:.2f} | {row["response"].get("error")} |')
    lines += ['', '| 指标 | 中位数 ms | 最大值 ms |', '|---|---:|---:|']
    labels = {'asr_infer_ms':'ASR 推理', 'asr_total_ms':'ASR RPC 总耗时', 'brain_rpc_ms':'大脑 RPC', 'brain_gpu_ms':'大脑 GPU', 'e2e_ms':'HTTP 端到端'}
    for key, label in labels.items():
        values = data.get('latency_summary',{}).get(key)
        if values:
            lines.append(f'| {label} | {values["median"]:.2f} | {values["max"]:.2f} |')
    lines += ['', 'ASR RPC 总耗时包含网络/服务调度与推理；大脑 RPC 包含 Modal 服务调用与模型执行，不包含本机排队。HTTP 端到端还包含静音检测、队列调度、SQLite 写入和返回传输；这些数值有包含关系，不应相加。完整原始返回和每轮模型原文均在 results.json。', '',
        '## 失败例子与限制', '']
    failures = [r for r,c in zip(data['steps'],checks) if not c['passed']]
    if failures:
        for row in failures:
            lines.append(f'- 第 {row["index"]} 步「{row["input"]}」失败：识别 `{row["recognized"]}`；模型 `{compact(row["model_raw"])}`；最终 `{compact(row["final_actions"])}`；任务 `{compact([t["kind"] for t in row["tasks"]])}`。保留原始失败，不按测试原话修改大脑。')
    else:
        lines.append('- 8 步中未出现意外失败。第 7 步为主动注入的识别失败：`asr-injected-failure`，voice.state=error 且 injected=true，任务保持不变。')
    lines += ['- 第 5 步模型原文是 none 动作，却配了“已取消全部任务”的文字。执行器没有按这段文字删除任务，返回“是否继续刚才操作？”并保留待确认；因此安全保护生效，但用户要求的“取消确认、保留任务”只满足后半项，该步判失败。第 8 步记忆查询后待确认已清除，这不能追认第 5 步通过。',
        '- 启动诊断失败保存在 attempt-startup/：验证脚本未切到项目父目录导致镜像引用 download_model.py 失败；修正后才进入真实对话。该次没有完成模型请求。',
        '- 前一轮结果保存在 attempt-cold-timeout/：第 1 步 ASR 在 8 秒超时，后续任务为空，使前 3 步未达预期；在进入延迟测量前主动停止，未把它并入最终连续 10 次。预热与识别原先共用 8 秒超时，本轮将预热独立为 warmup_timeout_s=30，并确认预热结束再发请求，识别仍为 8 秒。独立真 ASR 诊断通过（diagnostic-asr.json：预热 6.065 秒，识别 RPC 1.117 秒）。未证明全部超时都由冷启动引起，也未修改大脑语义规则。',
        '- 账单的内部异步客户端不能在多次关闭/新建的事件循环间复用；验证脚本改为独立进程读取账单。失败 traceback 保留在启动诊断结果中。',
        '- 静音和注入步骤没有模型原始动作，这是预期保护行为；完整 state 和任务快照可逐步核查。',
        '- 本轮采用固定的云端合成音频及 10 次热服务测量，不能代表真实眼镜麦克风、现场噪声、互联网分布或长期 P95。', '',
        '## 费用、预算与清理', '',
        '- 执行前及每次重试均记录预算：最初计划 150–220 秒；最终完整轮设置 180 秒硬停止。累计保守预留 **$0.486**：前两次实际 wall 160.1 秒向上预留 $0.161、独立诊断最多 $0.045、最终轮最多 $0.180、清理余量 $0.100。全任务上限 **$0.50**，包括失败尝试；仅用既有免费 credits，不购买或充值。详见各目录 budget.json 和 diagnostic-budget.json。',
        f'- 最终完整轮刚停止时的早期账单快照：Vision **${data.get("vision_billing_after",{}).get("app_cost_usd",0):.8f}**；ASR 该轮前后 App 聚合增量 **${data.get("asr_incremental_metered_usd",0):.8f}**；合计 **${data.get("metered_usd",0):.8f}**。这是未聚合齐的旧快照，不是全任务费用。ASR 是部署 App，使用前后同 App 账单差。',
        f'- 执行后个人应付 **${float(data.get("asr_billing_after",{}).get("summary",{}).get("billed_cost",0)):.2f}**。保留两 App 的账单 JSON 与全 workspace 摘要供复核；其他并行项目的 workspace 费用不计入本任务。',
        f'- 再核账的全尝试累计：三次 Vision App 已列费用 `{ledger.get("vision_costs",[])}` 美元；ASR 从首次启动前到最终查询的增量 **${ledger.get("asr_all_attempts_delta_usd",0):.8f}**；合计 **${ledger.get("all_attempts_metered_usd",0):.8f}**，个人应付 **${ledger.get("billed_cost_usd",0):.2f}**（billing-total.json）。空的账单 rows 表示尚未列账，不意味着确定免费；账单延迟时以保守累计预留约束，不把 workspace 总额差当本任务费用。',
        f'- Vision App `{json.loads((HERE/"modal-app.json").read_text())["vision_id"]}` 已停止；ASR App 保留部署，清理后两个目标 App 均无残留容器：**{data.get("containers_stopped",False)}**，见 apps-after.json、containers-after.json。无关 App 未停止。', '',
        '## 文件与复现', '',
        '- 本轮新增 `eval/voice/run_modal.py`、`make_report.py`、`check_billing.py`、`audit_billing.py`、`diagnose_asr.py` 与预算、数据来源、完整结果、账单、容器快照、运行日志；更新本 REPORT.md。生产侧仅修改 asr_client.py 的独立预热超时，config.yaml 的 asr 段追加 warmup_timeout_s=30，test_asr.py 添加预热超时回归。未修改大脑或 agent 评估文件。',
        '- 上阶段语音实现：asr_worker.py、asr_client.py、voice.py、server.py 追加入口、config.yaml 追加 asr 配置，以及 test_asr.py、test_voice.py；本轮 **14 项语音单测通过**，见 unit-tests.log。',
        '- 验证入口：`~/.local/share/uv/tools/modal/bin/python eval/voice/run_modal.py`。已存在 results.json 时拒绝自动重跑；重跑须先审计实际已用预算并归档本次证据，防止覆盖原始结果。',
        '- 报告渲染：`python3 eval/voice/make_report.py`。未 commit。']
    if data.get('failure') or data.get('cleanup_or_billing_error'):
        lines += ['', '## 执行异常', '', '```', data.get('failure',''), data.get('cleanup_or_billing_error',''), '```']
    (HERE/'REPORT.md').write_text('\n'.join(lines)+'\n')
    (HERE/'scored.json').write_text(json.dumps(dict(steps=checks,passed=count,total=8),ensure_ascii=False,indent=2)+'\n')

if __name__ == '__main__':
    main()
