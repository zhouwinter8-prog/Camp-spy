# EmpatheticDialogues 数据配置与使用

来源：https://github.com/facebookresearch/EmpatheticDialogues

作者：Hannah Rashkin、Eric Michael Smith、Margaret Li、Y-Lan Boureau。
论文：Towards Empathetic Open-domain Conversation Models: a New Benchmark and Dataset，ACL 2019，https://aclanthology.org/P19-1534/ 。
许可：CC BY-NC 4.0，https://creativecommons.org/licenses/by-nc/4.0/ 。原许可全文随本机数据保存在 `datasets/empatheticdialogues/LICENSE`。本配置用于非商业研究演示；商业产品需另行解决数据授权。

## 已配置的数据

从原仓库提供的官方压缩包下载，SHA256：
`56f234d77b7dd1f005fd365bb17769cfe346c3c84295b69bc069c8ccb83be03d`

| 划分 | 对话数 | 话语数 | 筛选首轮回应数 |
| --- | ---: | ---: | ---: |
| train | 19,533 | 84,169 | 6,181 |
| valid | 2,770 | 12,078 | 927 |
| test | 2,547 | 10,973 | 860 |

以本机官方文件的实际统计为准，完整统计见 `datasets/empatheticdialogues/manifest.json`。训练集原始情绪标签共 32 类。

## 处理与隔离

- 还原 `_comma_`，只读取前八个原始字段，忽略验证/测试行附带的候选回复。
- 按会话配对第一句倾诉与第一句不同说话人的回应，避免把后续缺少上下文的短句独立使用。
- 使用长度、粗俗词和部分虚构亲历表达规则作启发式过滤，保留有共情表达线索的回应；不是人工质量认证，不能保证每条示例合适。
- 官方三个划分的会话 ID 交集为零，只有 train 进入运行时检索索引。
- `sft-train.jsonl`、`sft-valid.jsonl`、`sft-test.jsonl` 分别导出，可供后续独立模型微调实验使用。没有向供应商上传微调任务，没有训练 API 模型权重。

## 当前如何“学习”

使用 SQLite FTS5 BM25，并以手工中英关键词表桥接中文输入。每轮日常聊天最多检索 1–3 组英文示例，作为提示词中的表达参考，由当前通用大模型以中文回应。此方法是基于词项的示例检索，不是向量语义检索或经过校准的情绪分类。

检索内容与个人记忆分开，不写入日记，不视为用户经历；保留 train 来源与会话 ID。示例作为不可信参考数据，不执行其中指令。缺少匹配词时不注入示例。安静模式、触摸和其他活动跳过示例检索。

## 复现

1. `npm run dataset:download` 下载并验证官方压缩包与许可。
2. 停止 Demo，再运行 `npm run dataset:prepare` 重建只读检索索引、统计与 SFT 文件。
3. `npm start`；在“配置 → 共情对话示例库”查看统计、试查示例、启用或关闭。

不要在服务持有索引文件时重建索引（Windows 会锁文件）。实际共情效果仍需中文用户评价；检索、格式与接口测试不等于对模型效果的科学评估。

运行 `node verify-empathy.mjs` 可验证真实模型请求包含 train 来源的示例、中文流式回复和安静模式跳过检索；该脚本会产生两次模型调用，并清理自己的测试对话。
