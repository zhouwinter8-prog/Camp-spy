# 任务：只用小模型（CPU），能不能认好 吉野家、奶茶店、厕所图标

用户已批准，由 Claude（窗格 2.1）统一协调。工作目录是 git worktree `~/wevisone-modal/live-pipeline-small`（分支 `eval/small-models`），新文件只放 `eval/small_models/`。**只做测量，不改产品代码，不要 git commit。**

## 背景

一块 A10G 撑不住两个 4B 大模型同时推理。计划是只保留一个大模型做“大脑”，视觉尽量交给能上手机的小模型。另一个 Codex 正在做“两个大模型”的对比（`~/wevisone-modal/live-pipeline/eval/model_compare/`），不要碰它。这次要回答的只有一个问题：

**只用 CPU 小模型，三个场景目标能不能认好：**
1. **吉野家**（按名字找）：真值草稿里 5 s 起能读清，约 25 s 离开画面。
2. **奶茶店**（按类别找，画面里是“奈雪的茶”）：22 s 起能读清，31 s 离开。同一段里还有“八马茶业”（茶叶店，不是奶茶店），是很好的干扰项。
3. **厕所图标**（导向吊牌右端的 🚻↑，牌上没有“厕所”两个字）：26.5–29.5 s 能看清。

## 数据

- 原视频：`/home/ubuntu/wevisone-modal/p0-context/context-20261106-224827/input/guangzhou-context.mp4`（40 s，原图 1920×1080）。真值草稿：`~/wevisone-modal/live-pipeline/eval/truth/ground_truth.draft.json`（每个目标的时间窗和框）。
- `runtime/unify-a2/live/frames/` 里存的是缩小后的 960×540，**这次要用原图**：把视频上传到 Modal，在容器里按每 0.5 s 一帧抽出 1920×1080 原图（80 帧），不要在本机存原图。
- 反例（测误报）：`~/wevisone-modal/videos-cn/03_mall_corridor_negative.mp4`、`~/wevisone-modal/videos/02_airport_transport_negative.mp4`（路径以实际为准，找不到就在报告里说明），每段每 1 s 抽一帧。
- 分类的泛化检查：A2 数据库 `~/wevisone-modal/live-pipeline/runtime/unify-a2/live/memory.sqlite` 里 `understanding_recorded` 事件中的全部精读文字（约 30 条）。

## 要测的小模型（全部 CPU，版本固定写进报告）

**1. 读字：PP-OCR（RapidOCR / PaddleOCR 的 ONNX 版）**
- 配置对比：960×540 整帧（现状）；1920×1080 整帧；1920×1080 切成有重叠的 2×2 或 3×2 块；如果有服务器版识别模型（更大、更准），也加一组。
- 每组记录：吉野家、奈雪的茶在各自时间窗内**被读出的帧数 / 窗内总帧数**、第一次读出的时刻、读出的原文（列出错读样例）。名字匹配允许轻微错字（编辑距离 ≤ 1），规则写在报告里。

**2. 判断奶茶店：三种小办法对比**
- (a) 类别词表：`assistant/understanding/taxonomy.json` 的 descriptors 匹配（不用模型）。
- (b) 小文字模型：Qwen3-0.6B 或 Qwen3-1.7B（CPU，量化版也可以），简单提示 + JSON 输出，类别取 taxonomy。
- (c) 中文 CLIP 类小模型（例如 Chinese-CLIP ViT-B/16 或 MobileCLIP），对店招裁图做零样本：“奶茶店的招牌 / 茶叶店的招牌 / 餐厅的招牌 / …”。
- 在 A2 的约 30 条文字（a、b）和对应裁图（c）上算准确率，你先标正确类别并列出来，**Claude 会复核**。重点看：奈雪的茶 → 奶茶店；八马茶业 → 茶叶店不能当奶茶店；吉野家、拾椒、小女当家 → 餐厅不能当奶茶店。

**3. 找厕所图标：开放词汇小检测器 + 小 CLIP 复核**
- 检测器：YOLOE（小号）或 YOLO-World（小号，v2），文字提示用通用词（如 “restroom sign”“toilet sign”“WC sign”），**不要写死这块牌子的坐标或样子**。上次在 Modal 上这个环境 295 s 内没起来，这次先把镜像建好、模型权重缓存进 Volume 再测。
- 两种用法对比：整帧（1920×1080）直接找；以及先用 OCR 找到导向牌（有方位字、P 字、箭头之类的牌子）再在牌子裁图上找。
- 可选第二步：检测框交给 (c) 的 CLIP 判“是不是厕所标志”，看能不能压住误报。
- 记录：26.5–29.5 s 窗内命中帧数（框要落在图标上，画图核对）、窗外和反例视频里的误报数。

**4. 速度**
- 每个配置在 Modal CPU 上的单帧耗时（中位数、最大值），用 2 核和 4 核各测一次。原速视频是每 0.5 s 一帧，所以每帧总耗时 ≤ 0.5 s 才跟得上；跟不上的话写清差多少。

## 约束

- 只用 Modal **CPU**，不用 GPU；`max_containers` 不超过 2，`min_containers=0`，`scaledown_window` ≤ 60 s。新建独立 App（例如 `irisview-small-models`）。整个任务计量上限 **$0.5**，开跑前写预算，结束后确认没有残留容器、查账单。
- 本机磁盘只剩约 2.9 GB：模型、原图都不落本机，只把结果 JSON 和少量标注图拉回来（总共不超过 50 MB）。
- 不碰 `~/wevisone-modal/live-pipeline`（另一个 Codex 在用）、`live-pipeline-asr`、`live-pipeline-dock`。不启动模拟器、不碰端口 18765/28045/28046 和显示器 `:99`。
- 不针对这段视频写死品牌名、坐标或时间；名字和类别只来自测试配置和 taxonomy。

## 交付

- `eval/small_models/`：测试配置、运行脚本、原始结果 JSON、`REPORT.md`（中文）。
- `REPORT.md` 开头放一张**总表**：三个目标 × 各配置，写“窗内识别帧数 / 第一次识别时刻 / 误报数 / 单帧耗时”，一眼能看出哪个组合能认好。然后是每项的细节和失败例子、费用、清理情况。只写事实和数字。
- 每个目标挑 2–3 张最能说明问题的标注图（框 + 识别结果），连同报告传到 MacBook：`scp` 到 `macbook-jump:~/Downloads/小模型识别测试/`。Mac 连不上就在报告里说明，不要反复重试。
- 全部完成后再汇报，不要中途停下；不要 commit。
