# 真 Modal 语音协同验证报告

8 步结果：**7/8 通过**。连续语音端到端测量：**10 次**。未 commit。

## 运行条件

- 本机真实 HTTP bridge：`127.0.0.1:18767`，使用生产 Handler、Pipeline、agent、对话队列和 verifier；不启动模拟器，不送视频。
- 识别调用已部署的 `irisview-asr`（CPU）；大脑调用现有 Vision 类中的 Qwen3-4B（A10G，max_containers=1）。验证脚本使用仅提供 dialogue 的 backend 适配器，省去无视频时无用的 OCR 容器预热；没有假识别、假模型或替换模型输出。
- 测试数据库来自指定统一记忆库的 SQLite backup；仅在副本清空旧 tasks、dialogue、agent 状态及对应任务历史，保留实体、观测版本和原 session 日期。未合成观测证据。
- 原库 SHA-256：`8562de6ae6605ea8fad5b8392a2416fda8eb87a35aa29ec056fc3f68591cc399`；执行前后一致。
- TTS 在 ASR 容器生成/复用 Volume 的 fixtures-v1，ffmpeg 转为 16 kHz 单声道 s16le。PCM 仅在本机内存中传给 HTTP，未将音频大文件落盘；原始结果中保留来源、时长与哈希。
- ASR 冷启动诊断 5.554 s；Vision 预热 19.529 s；总运行及清理 121.8 s。冷启动不计入后面的热服务延迟。

## 8 步跨输入方式对话

| 步骤 | 方式与输入 | 识别文字 | 模型原始输出 | 最终动作 | 最终效果 / agent 状态 | 通过 |
|---|---|---|---|---|---|---|
| 1 | voice：找奶茶和厕所 | 找奶茶和厕所。 | [{"actions":[{"action":"add_task","target":"奶茶店"},{"action":"add_task","target":"厕所标识"}],"needs_confirm":false,"reply":"已添加奶茶和厕所"}] | [[{"action":"add_task","target":"奶茶店"},{"action":"add_task","target":"厕所标识"}]] | 1:奶茶店, 2:厕所标识；完成；已添加奶茶和厕所 | 通过 |
| 2 | text：不要奶茶了，找咖啡 | — | [{"actions":[{"action":"replace_task","old_target":"奶茶店","new_target":"咖啡店"}],"needs_confirm":false,"reply":"已改找咖啡店"}] | [[{"action":"replace_task","old_target":"奶茶店","new_target":"咖啡店","task_id":1}]] | 2:厕所标识, 3:咖啡店；完成；已改找咖啡店 | 通过 |
| 3 | voice：不对，是奶茶 | 不对，是奶茶。 | [{"actions":[{"action":"replace_task","old_target":"咖啡店","new_target":"奶茶店"}],"needs_confirm":false,"reply":"已改找奶茶店"}] | [[{"action":"replace_task","old_target":"咖啡店","new_target":"奶茶店","task_id":3}]] | 2:厕所标识, 4:奶茶店；完成；已改找奶茶店 | 通过 |
| 4 | voice：全部清空 | 全部清空。 | [{"actions":[{"action":"clear_all"}],"needs_confirm":true,"reply":"确认取消全部任务？"}] | [[{"action":"clear_all","task_ids":[2,4]}]] | 2:厕所标识, 4:奶茶店；待确认；确认执行此操作？ | 通过 |
| 5 | text：算了 | — | [{"actions":[{"action":"none"}],"needs_confirm":false,"reply":"已取消全部任务"}] | [[{"action":"clarify","options":["确认","取消"]}]] | 2:厕所标识, 4:奶茶店；待确认；是否继续刚才操作？ | 失败 |
| 6 | voice：纯静音 | — | 未调用 | 无 | 2:厕所标识, 4:奶茶店；待确认；；无 ASR/大脑调用，request_id 不变 | 通过 |
| 7 | voice：识别失败注入 | — | 未调用 | 无 | 2:厕所标识, 4:奶茶店；待确认；；voice=error, injected=True | 通过 |
| 8 | voice：刚才看到什么 | 刚才看到什么？ | [{"actions":[{"action":"query_memory","kind":"observations","day_offset":0}],"needs_confirm":false,"reply":"查到的观测如下"}] | [[{"action":"query_memory","kind":"observations","day_offset":0}]] | 2:厕所标识, 4:奶茶店；完成；观测记录已列出；8 条原库证据 | 通过 |

各步分段延迟（ms）：

| 步骤 | ASR 推理 | ASR RPC 总耗时 | 大脑 RPC（不含本机排队） | 大脑 GPU | HTTP 端到端 |
|---|---:|---:|---:|---:|---:|
| 1 | 84.76 | 1362.49 | 2472.97 | 2195.98 | 3904.91 |
| 2 | 0.00 | 0.00 | 1887.21 | 1618.49 | 1953.00 |
| 3 | 82.46 | 1048.80 | 2046.07 | 1772.47 | 3142.60 |
| 4 | 64.64 | 857.96 | 1641.09 | 1359.87 | 2528.91 |
| 5 | 0.00 | 0.00 | 1574.67 | 1302.85 | 1619.97 |
| 6 | 0.00 | 0.00 | 0.00 | 0.00 | 4.09 |
| 7 | 0.00 | 0.00 | 0.00 | 0.00 | 3.40 |
| 8 | 104.80 | 892.86 | 1818.37 | 1548.41 | 2772.78 |

## 10 次连续端到端延迟

同一音频「找奶茶和厕所」，3.000 秒。仅补尾部静音，不截断口令。连续向 `/voice` 发出 10 次请求，从发送请求到取得 reply 计时；测量之间无预热、状态查询或其他模型命令。

| 次数 | ASR 推理 ms | ASR RPC 总 ms | 大脑 RPC ms | 大脑 GPU ms | HTTP 端到端 ms | error |
|---|---:|---:|---:|---:|---:|---|
| 1 | 134.32 | 926.70 | 1988.70 | 1716.09 | 2950.13 | None |
| 2 | 130.53 | 949.18 | 1996.90 | 1724.03 | 2983.34 | None |
| 3 | 100.15 | 902.78 | 1996.90 | 1725.28 | 2947.60 | None |
| 4 | 99.12 | 904.66 | 2037.76 | 1722.65 | 3025.90 | None |
| 5 | 98.84 | 897.54 | 2117.23 | 1838.99 | 3062.19 | None |
| 6 | 101.85 | 901.95 | 2015.37 | 1733.04 | 2980.03 | None |
| 7 | 132.99 | 946.14 | 1994.07 | 1720.89 | 3001.60 | None |
| 8 | 98.84 | 889.20 | 2003.41 | 1727.42 | 2930.92 | None |
| 9 | 89.83 | 912.55 | 2008.73 | 1727.62 | 2975.38 | None |
| 10 | 90.43 | 885.04 | 2004.25 | 1726.34 | 2941.54 | None |

| 指标 | 中位数 ms | 最大值 ms |
|---|---:|---:|
| ASR 推理 | 99.64 | 134.32 |
| ASR RPC 总耗时 | 903.72 | 949.18 |
| 大脑 RPC | 2003.83 | 2117.23 |
| 大脑 GPU | 1725.81 | 1838.99 |
| HTTP 端到端 | 2977.70 | 3062.19 |

ASR RPC 总耗时包含网络/服务调度与推理；大脑 RPC 包含 Modal 服务调用与模型执行，不包含本机排队。HTTP 端到端还包含静音检测、队列调度、SQLite 写入和返回传输；这些数值有包含关系，不应相加。完整原始返回和每轮模型原文均在 results.json。

## 失败例子与限制

- 第 5 步「算了」失败：识别 `None`；模型 `["{\"actions\":[{\"action\":\"none\"}],\"needs_confirm\":false,\"reply\":\"已取消全部任务\"}"]`；最终 `[[{"action":"clarify","options":["确认","取消"]}]]`；任务 `["厕所标识","奶茶店"]`。保留原始失败，不按测试原话修改大脑。
- 第 5 步模型原文是 none 动作，却配了“已取消全部任务”的文字。执行器没有按这段文字删除任务，返回“是否继续刚才操作？”并保留待确认；因此安全保护生效，但用户要求的“取消确认、保留任务”只满足后半项，该步判失败。第 8 步记忆查询后待确认已清除，这不能追认第 5 步通过。
- 启动诊断失败保存在 attempt-startup/：验证脚本未切到项目父目录导致镜像引用 download_model.py 失败；修正后才进入真实对话。该次没有完成模型请求。
- 前一轮结果保存在 attempt-cold-timeout/：第 1 步 ASR 在 8 秒超时，后续任务为空，使前 3 步未达预期；在进入延迟测量前主动停止，未把它并入最终连续 10 次。预热与识别原先共用 8 秒超时，本轮将预热独立为 warmup_timeout_s=30，并确认预热结束再发请求，识别仍为 8 秒。独立真 ASR 诊断通过（diagnostic-asr.json：预热 6.065 秒，识别 RPC 1.117 秒）。未证明全部超时都由冷启动引起，也未修改大脑语义规则。
- 账单的内部异步客户端不能在多次关闭/新建的事件循环间复用；验证脚本改为独立进程读取账单。失败 traceback 保留在启动诊断结果中。
- 静音和注入步骤没有模型原始动作，这是预期保护行为；完整 state 和任务快照可逐步核查。
- 本轮采用固定的云端合成音频及 10 次热服务测量，不能代表真实眼镜麦克风、现场噪声、互联网分布或长期 P95。

## 费用、预算与清理

- 执行前及每次重试均记录预算：最初计划 150–220 秒；最终完整轮设置 180 秒硬停止。累计保守预留 **$0.486**：前两次实际 wall 160.1 秒向上预留 $0.161、独立诊断最多 $0.045、最终轮最多 $0.180、清理余量 $0.100。全任务上限 **$0.50**，包括失败尝试；仅用既有免费 credits，不购买或充值。详见各目录 budget.json 和 diagnostic-budget.json。
- 最终完整轮刚停止时的早期账单快照：Vision **$0.01470681**；ASR 该轮前后 App 聚合增量 **$0.00178175**；合计 **$0.01648856**。这是未聚合齐的旧快照，不是全任务费用。ASR 是部署 App，使用前后同 App 账单差。
- 执行后个人应付 **$0.00**。保留两 App 的账单 JSON 与全 workspace 摘要供复核；其他并行项目的 workspace 费用不计入本任务。
- 再核账的全尝试累计：三次 Vision App 已列费用 `[0, 0.02015175, 0.02646322]` 美元；ASR 从首次启动前到最终查询的增量 **$0.00565277**；合计 **$0.05226774**，个人应付 **$0.00**（billing-total.json）。空的账单 rows 表示尚未列账，不意味着确定免费；账单延迟时以保守累计预留约束，不把 workspace 总额差当本任务费用。
- Vision App `ap-wfJ9w3FOYNlNjoc0ZQ2WxN` 已停止；ASR App 保留部署，清理后两个目标 App 均无残留容器：**True**，见 apps-after.json、containers-after.json。无关 App 未停止。

## 文件与复现

- 本轮新增 `eval/voice/run_modal.py`、`make_report.py`、`check_billing.py`、`audit_billing.py`、`diagnose_asr.py` 与预算、数据来源、完整结果、账单、容器快照、运行日志；更新本 REPORT.md。生产侧仅修改 asr_client.py 的独立预热超时，config.yaml 的 asr 段追加 warmup_timeout_s=30，test_asr.py 添加预热超时回归。未修改大脑或 agent 评估文件。
- 上阶段语音实现：asr_worker.py、asr_client.py、voice.py、server.py 追加入口、config.yaml 追加 asr 配置，以及 test_asr.py、test_voice.py；本轮 **14 项语音单测通过**，见 unit-tests.log。
- 验证入口：`~/.local/share/uv/tools/modal/bin/python eval/voice/run_modal.py`。已存在 results.json 时拒绝自动重跑；重跑须先审计实际已用预算并归档本次证据，防止覆盖原始结果。
- 报告渲染：`python3 eval/voice/make_report.py`。未 commit。
