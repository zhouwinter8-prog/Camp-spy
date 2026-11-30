# RESTORE-GROUND：离线通过，容量未通过，未实跑

2026-11-07，分支 `refactor/track-pipeline`。用户要求的恢复路径已实现并接入，当前仅有离线识别和本地测试证据。

## 核心结论

恢复历史整帧 referring → 原帧裁图核验后，27.5 和 29.0 源秒均读出“公共厕所”，框落在男女厕图标。18 张反例零核验通过，满足离线门槛。旧“从未识别成功”的结论有误：这条路径能认出目标；独立分类器、触发/预算限制及排队可能阻止其最终提醒。

新路径无需分类器同意，首帧只提示，同牌或相近框不同帧第二次通过才确认。但实跑容量估算超过现有门槛，故没有开启本轮实跑，不声称已经实时提醒或验证 HUD 效果。

## 离线方法及框证据

- 从 `runtime/unify-a2/live/memory.sqlite` 的 track_views 顺序恢复轨迹；从同轮 OCR 恢复 parts，历史分类只在原 available 时间到达后使用。与生产共用 `ground_trigger.trigger`，不是按成功时刻硬编码触发。
- 0–23 秒无符合触发条件的帧。23–31 秒共 12 个触发帧全部测试；31–39.5 秒全部 18 帧作反例，其中只有 5 帧触发，其余 13 帧是额外离线反例，不代表生产会盲扫。31 秒边界归反例，避免重复计数。
- 所有输入均为已有 1920×1080 原帧。查询来自 taxonomy 的当前类别 queries。未使用切块、旧截图或完整流水线云端回放。
- 在推理前人工查看 26.5–29.5 秒原帧，保存草稿图标框与拼图。两次通过都与目标框相交，附原帧截图：红框为模型结果，绿框为推理前草稿框。

[27.5 秒定位截图](/home/ubuntu/wevisone-modal/live-pipeline/runtime/restore-ground/offline-startup-1/accepted-27.5.jpg) · [29.0 秒定位截图](/home/ubuntu/wevisone-modal/live-pipeline/runtime/restore-ground/offline-startup-1/accepted-29.0.jpg)

定位会生成错误候选：例如 28.5 秒落在“出口”上；核验读文不含待查类别通用词，因此丢弃。只有定位没有核验通过不提示。真值保持草稿，单场景重复帧不能作为跨场景泛化结论。

## 实现与验证

- `understanding/grounding.py` 保留 b6be78e 的 referring 参数及定位后裁图读文字参数；坐标在原帧解释、裁图外扩 12 像素。核验读文含 query 所属类别 descriptor，且无否定/不清楚表述，直接判类，不调用分类器。
- 历史中性问句只保留在 referring 后的核验裁图中，以复现用户要求的 startupfix 读文方式。CPU 切图/整牌泛问的主流程调用及旧源码已归档，不再触发。
- 导向牌当前帧触发，每帧最多一次；最新帧替代旧 pending，替代/过期写入统一记忆。与精读、粗分类沿用唯一 GPU 截止时间选择器和执行线程；不再检查旧盲扫间隔/成本窗。
- 核验通过后首帧提示，第二个不同帧同牌/相近位置才确认；每个目标关联邻近牌。过期结果不实时提示。object 可由原 CPU 模板跟踪更新当前位置，避免另一次 GPU 精读/分类。
- 通用类别按 taxonomy 标准名匹配，移除旧的特定类别前缀特例；原有“饮品看到后仍待完成”和标识提示文案改由 taxonomy 元数据保持，生产 Python 不硬编码场景类别词。
- 网格相关纯函数移到 `eval/diagnostics/tile_tools/`，不被生产导入；旧云端切块驱动归档。
- **58 项测试通过**：旧测试保留；新增当前帧/待完成 query 触发、descriptor 判类、同帧不重复投票、两帧确认、过期定位转记忆、真实决策链首帧提示/第二帧确认且不调用分类器、过期结果不提醒，以及最新帧合并且不并行派发。

## 容量：为何停止实跑

实测 12 个正例窗口触发帧的完整定位+核验成本均值 **2.0529 秒**，范围 **1.3739–3.2051 秒**。不能只取“公共厕所”短回答的约 1.4 秒代表全部请求，错误候选的长核验回答也耗 GPU。

A2 总量 26.8093 秒，其中旧 CPU 图标提问 0.9196 秒随本轮移除。保留文字精读 21.4168 秒、分类 4.4730 秒，基数 **25.8897 秒**。

| 预计新增请求 | 新路径秒 | 总量（未加余量） | 既有 1.2 倍余量后 | <48 秒 |
|---:|---:|---:|---:|---|
| 7 | 14.3701 | 40.2599 | 48.3119 | 不通过 |
| 10 | 20.5288 | 46.4185 | 55.7022 | 不通过 |

`eval/preflight.py` 保持配置中已有的 `preflight_margin=1.2`，按计划 7–10 次的上端 10 次验收，输出 passes=false。原始预计总量虽小于 48 秒，保留现有安全余量后超标，不能把“预计只需 7 次”或“恰好问到成功帧”当作保证。本轮没有改变余量、加回硬成本窗、按场景固定触发时刻或擅自运行。最新帧合并可能节约，但实跑前缺乏可靠的节约量证据。

容量文件：`runtime/restore-ground/preflight.json`。实跑入口会拒绝该结果。因而没有本轮实时提醒时刻、排队等待、高亮回执或新录屏，未执行 Mac 传输。

## A2 对照（实跑口径）

| 项目 | A2 | 本轮恢复版 |
|---|---|---|
| 厕所提示/确认 | 均无 | 未实跑；离线 27.5/29.0 核验通过不等于实时提醒 |
| 厕所是否 31 秒前提醒 | 否 | 未验证 |
| 厕所高亮回执 | 0 | 未验证 |
| 吉野家提示/确认源秒 | 11.817 / 12.482 | 未实跑，不能宣称不退化 |
| 奈雪提示/确认源秒 | 31.804 / 32.192 | 未实跑，不能宣称不退化 |
| 名称意图口径错确认 | 0 | 未实跑 |
| 严格类别口径错确认 | 1 | 未实跑 |
| 总 GPU 秒 | 26.8093 | 未实跑；离线 30 帧 52.5280 秒不是实跑总量 |
| 排队 p50/p90 墙钟秒 | 0.0757 / 1.0060 | 未实跑 |

## 预算、停止与计费

本轮只启动一次，预算在启动前写入：墙钟 65–230 秒、推理 GPU 55 秒、费用 $0.02–0.12，250 秒硬停止。单 A10G，既有两个驻留模型，不调用 CPU OCR 云端服务，不增加 GPU 或容器拓扑。

应用 `ap-AXGGu1mWos3QIv4TRJhxES`：19:25:07 创建，19:27:04 停止（北京时间，约 117 秒），已复核 stopped、0 tasks。30 帧推理 GPU 总计 **52.5279746 秒**。应用计费 **$0.03021792**，其中 A10G $0.02505544、CPU $0.00223360、内存 $0.00292888。没有启动失败或重试，没有实跑费用。

原始预算、启动回执、逐帧结果、gate、停止与账单在 `runtime/restore-ground/offline-startup-1/`。本轮新增产物约 0.73 MB，复用原帧；没有新增完整视频、没有删除其他文件。

## 逐帧定位、核验及耗时

以下是完整 30 帧结果，总耗时包含定位和裁图核验，不是逐候选独立耗时。

| 源秒 | 触发 | 定位原文 | 候选框（原帧像素） | 核验原文 | 通过 | GPU 秒 |
|---:|---|---|---|---|---|---:|
| 23.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;458&gt;&lt;444&gt;&lt;475&gt;&lt;477&gt;&lt;/box&gt;&#x27;] | [[879.36, 479.52, 912.0, 515.16]] | [&#x27;&lt;ref&gt;这是什么标识？请用一句话说明图标和方向。看不清请说明。&lt;/ref&gt;&lt;box&gt;none&lt;/box&gt;&#x27;] | False | 3.2051 |
| 25.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;375&gt;&lt;239&gt;&lt;567&gt;&lt;289&gt;&lt;/box&gt;&#x27;] | [[720.0, 258.12, 1088.6399999999999, 312.12]] | [&#x27;&lt;ref&gt;这个标识是一个带有箭头的交通指示牌，显示了前往花城汇北区、P4P2停车场以及巴蜀·安泰步幼儿园的方向。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 2.4266 |
| 26.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;354&gt;&lt;214&gt;&lt;383&gt;&lt;255&gt;&lt;/box&gt;&#x27;] | [[679.68, 231.12, 735.36, 275.4]] | [&#x27;&lt;ref&gt;中区&lt;/ref&gt;&lt;box&gt;&lt;188&gt;&lt;236&gt;&lt;729&gt;&lt;665&gt;&lt;/box&gt;&#x27;] | False | 1.4056 |
| 26.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;372&gt;&lt;198&gt;&lt;592&gt;&lt;257&gt;&lt;/box&gt;&#x27;] | [[714.24, 213.84, 1136.6399999999999, 277.56]] | [&#x27;&lt;ref&gt;这是地铁站的指示牌，显示了前往花城汇北区、花城汇南区、P4 P2、巴蜀·安莎莎、妇儿中心站等地点的方向。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 2.6624 |
| 27.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;364&gt;&lt;171&gt;&lt;600&gt;&lt;233&gt;&lt;/box&gt;&#x27;] | [[698.88, 184.68, 1152.0, 251.64000000000001]] | [&#x27;&lt;ref&gt;这是“花城汇北区”停车场的指示牌，标有P4P2车位，以及巴县-夜莎幼儿园、妇儿中心等地点的方向指引。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 2.4994 |
| 27.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;582&gt;&lt;165&gt;&lt;606&gt;&lt;195&gt;&lt;/box&gt;&#x27;] | [[1117.4399999999998, 178.20000000000002, 1163.52, 210.6]] | [&#x27;&lt;ref&gt;公共厕所&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | True | 1.3739 |
| 28.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;766&gt;&lt;410&gt;&lt;848&gt;&lt;438&gt;&lt;/box&gt;&#x27;] | [[1470.72, 442.79999999999995, 1628.1599999999999, 473.04]] | [&#x27;&lt;ref&gt;这个图标是“出口”标志，位于画面中央偏上位置，为白色汉字，背景为深色，指示紧急疏散方向。&lt;/ref&gt;&lt;box&gt;&lt;390&gt;&lt;340&gt;&lt;608&gt;&lt;639&gt;&lt;/box&gt;&#x27;] | False | 2.2298 |
| 28.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;812&gt;&lt;408&gt;&lt;842&gt;&lt;431&gt;&lt;/box&gt;&#x27;] | [[1559.0400000000002, 440.64, 1616.6399999999999, 465.48]] | [&#x27;&lt;ref&gt;这是“出口”标识，白色字体在黄色背景上，位于画面中央。&lt;/ref&gt;&lt;box&gt;&lt;252&gt;&lt;333&gt;&lt;740&gt;&lt;720&gt;&lt;/box&gt;&#x27;] | False | 1.8499 |
| 29.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;646&gt;&lt;40&gt;&lt;680&gt;&lt;76&gt;&lt;/box&gt;&#x27;] | [[1240.32, 43.2, 1305.6000000000001, 82.08]] | [&#x27;&lt;ref&gt;公共厕所&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | True | 1.3866 |
| 29.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;353&gt;&lt;0&gt;&lt;729&gt;&lt;54&gt;&lt;/box&gt;&#x27;] | [[677.76, 0.0, 1399.68, 58.32]] | [&#x27;&lt;ref&gt;婴儿中心&lt;/ref&gt;&lt;box&gt;&lt;665&gt;&lt;0&gt;&lt;796&gt;&lt;420&gt;&lt;/box&gt;&#x27;] | False | 1.3786 |
| 30.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;865&gt;&lt;394&gt;&lt;894&gt;&lt;420&gt;&lt;/box&gt;&#x27;] | [[1660.8, 425.52000000000004, 1716.48, 453.59999999999997]] | [&#x27;&lt;ref&gt;这个图标是“出口”标志，黄色背景上带有白色大字，位于画面中央。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 1.9578 |
| 30.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;877&gt;&lt;390&gt;&lt;908&gt;&lt;418&gt;&lt;/box&gt;&#x27;] | [[1683.84, 421.2, 1743.3600000000001, 451.44]] | [&#x27;&lt;ref&gt;这个图标是“出口”标志，位于画面中央，背景为黄色，文字为白色，字体粗大醒目，指示紧急疏散方向。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 2.2588 |
| 31.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;888&gt;&lt;378&gt;&lt;925&gt;&lt;410&gt;&lt;/box&gt;&#x27;] | [[1704.96, 408.24, 1776.0, 442.79999999999995]] | [&#x27;&lt;ref&gt;出口&lt;/ref&gt;&lt;box&gt;&lt;217&gt;&lt;284&gt;&lt;755&gt;&lt;672&gt;&lt;/box&gt;&#x27;] | False | 1.3491 |
| 31.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;906&gt;&lt;358&gt;&lt;938&gt;&lt;384&gt;&lt;/box&gt;&#x27;] | [[1739.52, 386.64, 1800.9599999999998, 414.72]] | [&#x27;&lt;ref&gt;出口&lt;/ref&gt;&lt;box&gt;&lt;162&gt;&lt;219&gt;&lt;812&gt;&lt;720&gt;&lt;/box&gt;&#x27;] | False | 1.3376 |
| 32.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;925&gt;&lt;327&gt;&lt;960&gt;&lt;356&gt;&lt;/box&gt;&#x27;] | [[1776.0, 353.16, 1843.1999999999998, 384.47999999999996]] | [&#x27;&lt;ref&gt;出口&lt;/ref&gt;&lt;box&gt;&lt;177&gt;&lt;250&gt;&lt;810&gt;&lt;720&gt;&lt;/box&gt;&#x27;] | False | 1.3476 |
| 32.5 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;940&gt;&lt;295&gt;&lt;975&gt;&lt;324&gt;&lt;/box&gt;&#x27;] | [[1804.8, 318.59999999999997, 1872.0, 349.92]] | [&#x27;&lt;ref&gt;出口&lt;/ref&gt;&lt;box&gt;&lt;153&gt;&lt;250&gt;&lt;812&gt;&lt;750&gt;&lt;/box&gt;&#x27;] | False | 1.3461 |
| 33.0 | True | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;960&gt;&lt;270&gt;&lt;996&gt;&lt;302&gt;&lt;/box&gt;&#x27;] | [[1843.1999999999998, 291.6, 1912.32, 326.15999999999997]] | [&#x27;&lt;ref&gt;这个图标是“出口”标志，白色字体在深色背景上，位于画面中央偏左位置。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 2.0420 |
| 33.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;640&gt;&lt;505&gt;&lt;685&gt;&lt;627&gt;&lt;/box&gt;&#x27;] | [[1228.8, 545.4, 1315.2, 677.16]] | [&#x27;&lt;ref&gt;这是什么标识？请用一句话说明图标和方向。看不清请说明。&lt;/ref&gt;&lt;box&gt;&lt;100&gt;&lt;90&gt;&lt;779&gt;&lt;840&gt;&lt;/box&gt;&#x27;] | False | 1.8636 |
| 34.0 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;240&gt;&lt;378&gt;&lt;257&gt;&lt;481&gt;&lt;/box&gt;&#x27;] | [[460.79999999999995, 408.24, 493.44, 519.48]] | [&#x27;&lt;ref&gt;这是什么标识？请用一句话说明图标和方向。看不清请说明。&lt;/ref&gt;&lt;box&gt;&lt;0&gt;&lt;0&gt;&lt;1000&gt;&lt;1000&gt;&lt;/box&gt;&#x27;] | False | 1.8516 |
| 34.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;272&gt;&lt;401&gt;&lt;290&gt;&lt;500&gt;&lt;/box&gt;&#x27;] | [[522.24, 433.08000000000004, 556.8, 540.0]] | [&#x27;&lt;ref&gt;大清区&lt;/ref&gt;&lt;box&gt;&lt;353&gt;&lt;142&gt;&lt;640&gt;&lt;455&gt;&lt;/box&gt;&#x27;] | False | 1.4159 |
| 35.0 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;804&gt;&lt;593&gt;&lt;863&gt;&lt;742&gt;&lt;/box&gt;&#x27;] | [[1543.68, 640.4399999999999, 1656.96, 801.36]] | [&#x27;&lt;ref&gt;这是什么标识？请用一句话说明图标和方向。看不清请说明。&lt;/ref&gt;&lt;box&gt;&lt;83&gt;&lt;81&gt;&lt;808&gt;&lt;880&gt;&lt;/box&gt;&#x27;] | False | 1.9214 |
| 35.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;626&gt;&lt;574&gt;&lt;646&gt;&lt;636&gt;&lt;/box&gt;&#x27;] | [[1201.92, 619.92, 1240.32, 686.88]] | [&#x27;&lt;ref&gt;这是什么标识？请用一句话说明图标和方向。看不清请说明。&lt;/ref&gt;&lt;box&gt;none&lt;/box&gt;&#x27;] | False | 1.7433 |
| 36.0 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;425&gt;&lt;477&gt;&lt;443&gt;&lt;586&gt;&lt;/box&gt;&#x27;] | [[816.0, 515.16, 850.5600000000001, 632.88]] | [&#x27;&lt;ref&gt;大湾区&lt;/ref&gt;&lt;box&gt;&lt;250&gt;&lt;135&gt;&lt;537&gt;&lt;430&gt;&lt;/box&gt;&#x27;] | False | 1.4077 |
| 36.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;457&gt;&lt;477&gt;&lt;476&gt;&lt;588&gt;&lt;/box&gt;&#x27;] | [[877.44, 515.16, 913.92, 635.04]] | [&#x27;&lt;ref&gt;大湾区&lt;/ref&gt;&lt;box&gt;&lt;353&gt;&lt;140&gt;&lt;638&gt;&lt;438&gt;&lt;/box&gt;&#x27;] | False | 1.3810 |
| 37.0 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;474&gt;&lt;473&gt;&lt;496&gt;&lt;588&gt;&lt;/box&gt;&#x27;] | [[910.0799999999999, 510.84, 952.3199999999999, 635.04]] | [&#x27;&lt;ref&gt;大湾区&lt;/ref&gt;&lt;box&gt;&lt;450&gt;&lt;135&gt;&lt;670&gt;&lt;438&gt;&lt;/box&gt;&#x27;] | False | 1.4551 |
| 37.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;285&gt;&lt;577&gt;&lt;320&gt;&lt;870&gt;&lt;/box&gt;&#x27;] | [[547.1999999999999, 623.16, 614.4, 939.6]] | [&#x27;&lt;ref&gt;二维码&lt;/ref&gt;&lt;box&gt;&lt;407&gt;&lt;410&gt;&lt;639&gt;&lt;630&gt;&lt;/box&gt;&#x27;] | False | 1.3477 |
| 38.0 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;500&gt;&lt;466&gt;&lt;521&gt;&lt;585&gt;&lt;/box&gt;&#x27;] | [[960.0, 503.28000000000003, 1000.32, 631.8]] | [&#x27;&lt;ref&gt;大湾区&lt;/ref&gt;&lt;box&gt;&lt;377&gt;&lt;148&gt;&lt;650&gt;&lt;438&gt;&lt;/box&gt;&#x27;] | False | 1.4629 |
| 38.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;522&gt;&lt;466&gt;&lt;541&gt;&lt;587&gt;&lt;/box&gt;&#x27;] | [[1002.24, 503.28000000000003, 1038.72, 633.9599999999999]] | [&#x27;&lt;ref&gt;大湾区&lt;/ref&gt;&lt;box&gt;&lt;353&gt;&lt;125&gt;&lt;700&gt;&lt;417&gt;&lt;/box&gt;&#x27;] | False | 1.4210 |
| 39.0 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;840&gt;&lt;408&gt;&lt;885&gt;&lt;471&gt;&lt;/box&gt;&#x27;] | [[1612.8, 440.64, 1699.2, 508.67999999999995]] | [&#x27;&lt;ref&gt;这是什么标识？请用一句话说明图标和方向。看不清请说明。&lt;/ref&gt;&lt;box&gt;&lt;111&gt;&lt;141&gt;&lt;875&gt;&lt;795&gt;&lt;/box&gt;&#x27;] | False | 1.8583 |
| 39.5 | False | [&#x27;&lt;ref&gt;restroom sign&lt;/ref&gt;&lt;box&gt;&lt;478&gt;&lt;614&gt;&lt;522&gt;&lt;999&gt;&lt;/box&gt;&#x27;] | [[917.76, 663.12, 1002.24, 1078.92]] | [&#x27;&lt;ref&gt;绿色箭头&lt;/ref&gt;&lt;point&gt;&lt;500&gt;&lt;538&gt;&lt;/point&gt;&#x27;] | False | 1.3416 |
