> 最新决定：以 `main` 为统一开发入口，整合来源为 `integrate/v1`；此前阶段状态保留作历史记录。当前运行方式和已知限制以 [README](README.md) 为准。

> 当前状态（2026-11-07，用户决定先合并、同分支继续修改）：agent-core 已提交为 `e82eff2`，并以 `820d749` 合入 `integrate/v1`。后续统一在 `/home/ubuntu/wevisone-modal/live-pipeline-integrate` 开发，不再在各功能分支分散修改。main 未合并、未推送。
>
> 合并后 120 项 Python 单测、HUD check/input-check、SDK test/build 全部通过；仅 .gitignore 冲突并保留双方规则。未启动 Modal/GPU。源码、测试和必要文档入库，运行证据保留原 worktree；报告中的本地产物链接不代表产物已归档进 Git。
>
> 后续接口对齐已完成：补齐 `/mode`、agent.mode、voice、input_source、bridge_session，关闭/仅语音模式阻止视觉派发并隔离旧结果；修复导航选项来源及请求编号、HUD本地传感器停用和重连顺序。详见 [bridge API](docs/bridge-api.md)。真实HTTP处理器和Pipeline使用本地模型/ASR替身联调，不连接Modal；CPU实时性、mall定位、迟到提醒和方向可靠性仍是已知缺口。以下保留第一阶段历史记录。

# 第一阶段整合记录

日期：2026-11-07（Asia/Shanghai）。第一阶段已完成，停在 `integrate/v1`，等待窗格 2.1 的 Claude 通知后才能处理第二阶段。

整合 worktree：`/home/ubuntu/wevisone-modal/live-pipeline-integrate`。
本阶段没有进入或修改 `feat/agent-core` 的 worktree，没有操作其窗格或进程；没有启动 Modal、GPU、模拟器、bridge 或云端测量；没有合并到 main，也没有执行任何 push。

## 分支内容与提交

沿用仓库 git 身份 Huxingyu / 13092210+Huxingyu@users.noreply.github.com。新增提交及 merge commit 均使用 Conventional Commits，并附 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。

| 分支 | 新提交 | 纳入内容 |
|---|---|---|
| `refactor/track-pipeline` | `31721bc` | `eval/model_compare/`：WeVisOne / Qwen 对比报告、冻结样例与标签、评测和评分脚本、参考提示、评分 JSON、低体积原始文本结果及报告用裁图；忽略执行日志。 |
| `feat/glasses-hud2` | `d344642` | 状态栏 HUD、原生世界层摄像头读取、图标/目标框/多行确认卡片、模式与输入事件处理、设计规格、mock/检查脚本和历史验收报告；忽略本地检查日志。 |
| `eval/small-models` | `6de896c` | CPU 小模型评测脚本、配置/标签、预算和中文报告、汇总 JSON、五张缩小配图。 |
| `eval/agent-audit` | `d12ba25` | personal agent 能力核查脚本、中文报告、任务说明和 63 条证据快照。 |

原有 `refactor/track-pipeline` 的历史全部保留；整合从包含 model_compare 提交的 `31721bc` 出发，不改写历史。没有删除任何分支或 worktree。

## 合并顺序与冲突

1. `git worktree add -b integrate/v1 /home/ubuntu/wevisone-modal/live-pipeline-integrate refactor/track-pipeline`。
2. 普通 `--no-ff` merge `feat/glasses-hud2`，产生 `7e39cb7`。
3. 普通 `--no-ff` merge `eval/small-models`，产生 `0a3a194`。
4. 普通 `--no-ff` merge `eval/agent-audit`，产生 `a83e960`。

前两次 merge 均只在 `.gitignore` 尾部发生内容冲突：不同分支在同一位置追加各自的产物忽略规则。处理为保留 model_compare 日志、HUD 日志、小模型原始数据与重复交付目录的所有新增规则，并保留原有规则；未采用整份 ours/theirs 覆盖。agent-audit 合并无冲突，产品代码无合并冲突。

已用 `git merge-base --is-ancestor <branch> HEAD` 确认上述四个来源分支的提交均在整合历史中。

明确未合并：`feat/agent-core`（窗口 6 仍在修改）、`feat/asr`（按任务说明已复制进 agent-core）、`feat/glasses-dock`（被 hud2 取代）。

## 文件筛选与提交检查

每个来源提交前都查看了 `git diff --cached --stat`，执行了 `git diff --cached --check`；检查通过。以下大小按暂存的新建/修改文件计算，删除文件不计入字节数。

| 提交范围 | 新建/修改文件数 | 总字节 | 超过 1,000,000 字节文件 | 密钥关键词命中行数 |
|---|---:|---:|---:|---:|
| hud2 | 23（另删除 5 个旧 HUD 模块） | 183719 | 0 | 5 |
| small-models | 35 | 1255866 | 0 | 12 |
| agent-audit | 5 | 450960 | 0 | 0 |
| model_compare | 91 | 1864837 | 0 | 399 |

对全部暂存文本（包括 JSONL 和参考源码）不区分大小写搜索 `sk-`、`token`、`api_key`、`secret`，逐类核对上下文：无 `sk-` / `api_key` / `secret` 命中；其余均为 tokenizer、max_new_tokens、output_tokens、分词逻辑、模型 token 限制或 HUD `tokens.js` 路径，未发现凭据。

合并后再次检查相对 `f61c088` 的新增/修改产物：152 个文件，最大文件为 agent-audit 的 `results.json`（422230 字节）；没有超过 1 MB 的文件，没有新增 runtime、fuiapp、权重、视频或 shots 截图目录。

小模型目录特别处理：

- 原始 `*result*.json`、`checkpoint*.json`、账单快照、日志、原始 JPG、重复 `delivery/` 留在原 worktree 并加入 `.gitignore`，不删除本地证据。
- 五张报告引用的联系表/反例图放入 `eval/small_models/assets/`，最长边不超过 1280 像素，JPEG quality 78，最大 237635 字节；报告链接已改为缩小图。
- 七张单帧链接改为“原始单帧图仅本地保留”，不产生指向未提交单帧图的链接。
- README 与报告已注明归档范围；完整重算需要本地原始结果及外部帧/模型，仓库汇总不能代替原始测量。

model_compare 的报告配图与冻结样例均为已有小尺寸裁图/联系表（最大 312505 字节）；未加入新媒体下载或截图目录。HUD 历史报告中的 shots、正式 fuiapp 和 Mac 交付链接属于历史验收证据，不随本次源码整合入库，也不代表本次重新进行了设备截图验收。

## 测试与离线验证

来源分支提交前：

- `refactor/track-pipeline`、`eval/small-models`、`eval/agent-audit` 分别运行 `python3 -m unittest discover -s tests -q`，各 58 项全部通过。
- hud2 运行 `node assistant/display/glasses/dev/check.js`、`node assistant/display/glasses/dev/input-check.js`、`python3 tools/sdk.py test assistant/display/glasses`，全部通过。
- 三组 eval 顶层 Python 脚本经 AST 解析；本地 JSON 经解析检查，通过。
- 小模型：将脚本与原始 JSON 复制到临时目录运行 `analyze.py`，重算的 `metrics.json`、`classification_metrics.json` 与归档快照逐对象相等。
- agent-audit：在临时目录执行 `run.py` 与 `write_report.py`，读取原型 `/home/ubuntu/wevisone-modal/agent-v1` 和指定历史数据库（不读取 agent-core worktree），得到 63 条证据；源数据库运行前后 SHA256 相等，`gpu_calls=0`。SQLite 工作副本仅存在于临时目录。
- model_compare：在临时目录复制脚本、manifest、raw 数据，使用只读历史 runtime 输入运行 `report.py`，重算的 `scored.json` 与归档快照逐对象相等。
- 离线重算只写临时目录，不覆盖原报告/原始证据；不运行推理引擎、云端启动/清理/计费控制脚本。

合并后的 `live-pipeline-integrate` 中再次运行：

```bash
python3 -m unittest discover -s tests -v
node assistant/display/glasses/dev/check.js
node assistant/display/glasses/dev/input-check.js
python3 tools/sdk.py test assistant/display/glasses
python3 tools/sdk.py build assistant/display/glasses
```

结果：58 项单元测试全部通过（2.234 秒）；HUD 权威动画/布局、旧请求作废、兼容坐标和密集场景检查通过（普通 61 / 密集 63 个控件，不超过 64）；输入事件检查通过；SDK test 通过（11 个文件、9 个 JavaScript）；SDK build 成功生成 Android/Linux 产物，位于被忽略的 dist 目录，未提交产物。

本阶段验证的是已有产品逻辑、HUD 和历史离线结果的一致性。未测试真实 bridge 的新增 agent/voice/mode 契约，未宣称真实麦克风、动态相机、设备或 GPU 推理验收通过。

## 第二阶段交接（尚未执行）

还差 `feat/agent-core` 一项。等待 Claude 明确通知其修改完成后，依 TASK-INTEGRATE.md 继续：提交该分支并移动其 TASK 文档至 docs/tasks，合并到 integrate/v1，对齐 `/state.agent`（含 mode）、`/state.voice`、`input_source` 与 `POST /mode` 的 off/voice/vision 行为，补测试；再做 mock 和无视频/无 Modal 的真实 bridge 接口验证。

之后才更新 README、普通 merge 到 main，并推送 main 和 refactor/track-pipeline。本阶段结束时本地 main 和 origin/main 均仍为 `2aaa887b1e99962c48a4087fe148e5dc343c30d4`，没有执行 push。
