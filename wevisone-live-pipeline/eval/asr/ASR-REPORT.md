# SenseVoice-Small CPU ASR 实测报告

日期：2026-11-07；分支 `feat/asr`；原始记录：[20261107T113900Z.json](results/20261107T113900Z.json)。

## 结论与选型

选择 sherpa-onnx SenseVoice-Small int8：中文识别准确、CPU 推理快，同一 ONNX 模型可迁移到 Android。

**验收通过**：8 条干净指令总 CER **0%（0/47）**，两条约 10 dB 白噪声样本单列且均为 0%；3 秒热调用总延迟中位数 **493.82 ms**，低于 1500 ms。完整评测只执行了一轮；此前失败尝试停在构建或 TTS 阶段。

## 环境与模型

- 独立 App `irisview-asr`，CPU=2、内存请求 2048 MiB、2 推理线程、CPU provider；没有 GPU。
- `max_containers=1`、`min_containers=0`、`scaledown_window=10 s`；模型保存在独立 Volume `irisview-asr-models`。
- sherpa-onnx 1.12.40；`language=zh`、`use_itn=True`；默认客户端超时 8 s。
- 模型：`sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17/model.int8.onnx`。
- ONNX 文件 **239,233,841 bytes（239.23 MB / 228.15 MiB）**；压缩发布包 163,002,883 bytes。
- 下载包 SHA256：`7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e`；下载后校验。
- 容器 RSS：加载后 509.78 MiB，全部评测后 563.96 MiB。这是快照，不是峰值。

## 冷启动

- 首次 Volume 无模型：本地调用到返回 22.904 s，其中容器内下载、解压和模型加载 19.262 s。
- Volume 已有模型、全新容器：5.841 s，容器内加载 1.470 s。
- 部署后的按名称客户端实测：冷调用 5.938 s，随后默认 8 s 超时调用 983.58 ms，均成功。
- 冷启动测量使用 3 秒全零 PCM。镜像构建不算入冷调用；完整评测的应用墙钟耗时另列在费用部分。

## 准确率

所有音频均在 Modal CPU 容器生成/转换为 16 kHz、单声道、s16le；本机没有下载模型、安装 sherpa-onnx/torch 或保存音频。Edge TTS 云端 HTTP 403，实际八条命令全部使用免费 gTTS zh-CN 备选。CER 使用 NFKC、忽略空白及标点/符号、英文转小写；用编辑距离之和除以参考字符总数，不是逐条 CER 的平均值。

| 样本 | 期望文本 | 识别文本 | CER |
|---|---|---|---|
| command-0 | 找奶茶和厕所 | 找奶茶和厕所。 | 0% |
| command-1 | 不要奶茶了，找咖啡 | 不要奶茶了，找咖啡。 | 0% |
| command-2 | 先找厕所 | 先找厕所。 | 0% |
| command-3 | 不对，是奶茶 | 不对，是奶茶。 | 0% |
| command-4 | 只停咖啡 | 只停咖啡。 | 0% |
| command-5 | 全部清空 | 全部清空。 | 0% |
| command-6 | 帮我找一家吃饭的地方 | 帮我找一家吃饭的地方。 | 0% |
| command-7 | 刚才看到什么 | 刚才看到什么？ | 0% |
| noise-0 | 找奶茶和厕所 | 找奶茶和厕所。 | 0% |
| noise-1 | 不要奶茶了，找咖啡 | 不要奶茶了，找咖啡。 | 0% |

干净指令：0/47 字，CER 0%。噪声：0/14 字，CER 0%。噪声为固定随机种子 2026/2027 的白噪声，按整段语音均方能量缩放至约 10 dB SNR，混合后饱和裁剪；不代表真实商场噪声。

模型包的全部五条 `test_wavs` 也已跑通：

| 官方样本 | 参考 | 实际识别 | CER |
|---|---|---|---|
| official-en | 未提供人工金标 | The tribal chieftain called for the boy and presented him with 50 pieces of gold. | N/A |
| official-ja | 未提供人工金标 | うちの中学は弁当制で持っていけない場合は、50円の学校販売のパンを買う。 | N/A |
| official-ko | 未提供人工金标 | 조 금만 생각 을 하 면서 살 면 훨씬 편할 거야. | N/A |
| official-yue | 未提供人工金标 | 呢几个字都表达唔到我想讲嘅意思。 | N/A |
| official-zh | 开放时间早上9点至下午5点。 | 开放时间早上9点至下午5点。 | 0%（报告阶段与上游公布文本核对） |

中文官方样本验证 ITN 将数字输出为 `9`、`5`。参考来源：[上游示例输出](https://github.com/k2-fsa/sherpa/blob/master/docs/source/onnx/sense-voice/code/2024-07-17-itn.txt)。原始 JSON 保留当时官方样本 `expected=null`，没有事后改写识别结果；评测脚本现已包含该中文参考。其余语言只作运行烟测，不计入中文指令总 CER。

## 热调用延迟

同一容器，串行调用，均无错误和自动重试。3 秒音频为「找奶茶和厕所」原始 2.376 s 语音加尾部静音至恰好 3 s；10 秒音频为该 3 秒片段重复后截取至恰好 10 s。每组固定同一份 PCM，连续调用 10 次。`infer_ms` 含 PCM 转换、特征提取与解码；`total_ms` 是本机调用到收到响应，含网络/RPC/调度。

### 3 秒音频 × 10

| 次数 | infer_ms | total_ms |
|---:|---:|---:|
| 1 | 77.99 | 495.70 |
| 2 | 77.62 | 491.67 |
| 3 | 78.48 | 502.50 |
| 4 | 76.87 | 497.92 |
| 5 | 77.69 | 490.78 |
| 6 | 77.42 | 494.30 |
| 7 | 77.33 | 492.82 |
| 8 | 78.15 | 493.32 |
| 9 | 77.07 | 493.35 |
| 10 | 93.96 | 509.07 |
| 中位数 | 77.65 | 493.82 |
| 最大值 | 93.96 | 509.07 |

### 10 秒音频 × 10

| 次数 | infer_ms | total_ms |
|---:|---:|---:|
| 1 | 232.89 | 659.16 |
| 2 | 219.12 | 645.68 |
| 3 | 220.18 | 646.55 |
| 4 | 222.15 | 655.04 |
| 5 | 223.49 | 651.72 |
| 6 | 226.69 | 651.42 |
| 7 | 218.76 | 648.12 |
| 8 | 221.07 | 647.89 |
| 9 | 221.59 | 653.82 |
| 10 | 224.81 | 648.93 |
| 中位数 | 221.87 | 650.17 |
| 最大值 | 232.89 | 659.16 |

3 秒总延迟中位数与推理中位数相差约 416 ms，10 秒约 428 ms。额外耗时主要在网络与 Modal RPC；这里只能合计测量，不能进一步区分网络、序列化和队列各自占比。

## Modal 费用与清理

执行前先记录了 [预算与停止条件](BUDGET.md)，未购买、充值或切换付费资源。执行前账单为个人应付 $0，计算费用由现有 credits 抵扣。

- 查询到单价：CPU $0.0473/core-hour，内存 $0.008/GiB-hour；按 2 CPU + 2 GiB 保守估算每秒 **$0.00003072**。
- 完整评测应用墙钟 68.474 s（含镜像准备、下载客户端素材、RPC等待等），按全程足额请求资源估算 **$0.00210**。
- 真正识别容器从 enter 到末次诊断观测 42.560 s；首次下载尝试对应观测 19.858 s。这些是观测区间，并非供应商最终计费秒数。
- 三次评测尝试的实测墙钟分别为 124.683 s（首个依赖版本不存在，构建失败）、46.424 s（Edge 403）、68.474 s（完整成功），合计 239.581 s，按全程足额请求资源估算约 $0.00736。
- 部署最初用文件路径造成远端模块名 `asr_worker` 找不到，已停止错误部署，改用 `modal deploy -m assistant.cloud.asr_worker` 后按名称客户端冷/热调用成功。失败部署与烟测窗口约 121 s，加上构建/清理间隙，云端活动按 600 秒足额请求资源保守预算估算约 **$0.01844**；没有再次执行完整准确率/20 次延迟评测。
- 模型文件若长期保留，按 $0.09/GiB-month 约 $0.020/月，另有小量 tokens/测试素材；现有免费存储抵扣见账单。
- [账单快照](billing-after.json) 的个人应付仍为 **$0**；账单聚合有延迟，不能用前后全 workspace 数值差冒充本 App 的精确费用。
- [容器最终列表](containers-after.json) 应为空；[App 列表](apps-after.json) 中 `irisview-asr` 已部署且 tasks=0，错误部署及评测临时 App 已停止。只对本任务容器进行过清理。

## 已知限制与后续手机迁移

- 当前验证是合成指令和白噪声，尚未用眼镜真实麦克风、口音、远场、混响和商场人声混叠验证。不要把 0% CER 当作真实环境保证。
- SenseVoice 对全零但长度合法的音频也会输出「我。」；空 bytes/过短/过长会返回明确错误码，但尚无 VAD 或静音门控。后续 `/voice` 应加入静音检查，避免静音触发任务。
- 默认 8 s 超时不保证覆盖所有冷启动（首次下载实测 22.9 s）。客户端返回 `asr-timeout` 并取消本地等待；不保证终止远端已开始的工作，不自动重试。生产首次调用可显式增加超时或提前预热，仍保持 min_containers=0。
- 客户端在同步上下文使用 `ASRClient().transcribe(pcm)`；异步 bridge 使用 `await ASRClient().transcribe_async(pcm)`。结果固定包含 text/audio_s/infer_ms/total_ms/error。
- 只接受 16 kHz、小端 signed int16 单声道 bytes；无法从原始 bytes 判断调用方是否真的用了该编码。`0.3 s` 和 `60 s` 边界有效，奇数字节、其他采样率、空音频及越界返回各自错误码。
- 手机端：集成 sherpa-onnx Android AAR/JNI，将同一 ONNX/tokens 打包或校验下载，使用 language=zh/ITN、后台解码线程、录音权限、PCM 帧拼接/取消及超时；实测 ARM 的启动、峰值内存、发热、电量和 60 秒最坏输入，再调线程数。模型许可证与分发条款需随包保留。

## 复现与验证

本机使用已安装的 Modal CLI 所属 Python（系统 python3 没有 modal）：

```bash
/home/ubuntu/.local/share/uv/tools/modal/bin/python -m eval.asr.run_asr_eval
modal deploy -m assistant.cloud.asr_worker
python3 -m unittest discover -s tests
python3 eval/asr/make_report.py
modal app list
modal container list
```

离线单元测试 **56 项通过**，包含 PCM 边界/错误码、客户端超时取消、服务异常及成功结果；未连接 Modal。`git diff --check` 通过。未 commit。
