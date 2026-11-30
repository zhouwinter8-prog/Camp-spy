# 本地向量检索

当前组合：Qdrant Client 1.17.0 的持久本地模式、FastEmbed 0.9.1、BAAI/bge-small-zh-v1.5（512维、CPU、余弦距离）。模型和索引留在本机，无 Docker、无新增云端密钥。聊天生成及原子陈述提取仍走已有的大模型 API。

## 安装与启动

Windows / Python 3.12 / Node.js 24：

```powershell
npm run vector:install
npm run vector:model
npm start
```

依赖安装在 vendor/vector，完整已验证版本锁在 scripts/vector-lock.txt，不覆盖语音依赖。下载脚本固定模型仓库 Qdrant/bge-small-zh-v1.5 的 revision 46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59，校验上游 LFS SHA256 并记录所有文件 SHA256。缓存位于 models/memory-embedding。worker 只从指定目录加载模型，启用 Hugging Face 离线模式，不运行远程模型代码。

## 数据和检索流程

memory.sqlite 是唯一记忆依据；data/vectors 是可重建的派生索引。Node 从当前可用、处理完成的用户原话中生成索引文档；助手回复、待确认高权重内容、拒绝、过时和停用来源不进入索引。长文本按500字符、50字符重叠切片。Qdrant payload 只保存来源ID和内容哈希，不复制原话正文。

后台每8秒对账，确认、更正、清空会话也触发同步。稳定片段UUID和哈希使重复同步不重复插入；旧片段删除，缺少片段生成本地向量。确认或删除发生在一次同步进行中时，下一次对账补齐。

查询同时取 SQLite FTS5 关键词候选和 Qdrant 语义候选，合并来源后按相关度、重要度、时间、确认状态排序。语义候选余弦分数默认至少0.50，这是演示阈值，不是概率，也未做大规模中文召回评测。混合相关度=0.45×关键词排名得分+0.55×归一化语义分数；随后沿用原记忆权重公式。最多6条原话进入陪伴提示词，来源卡片继续关联真实原话。

每次收到向量命中后，以及把来源拼入提示词前，都回查 SQLite 的可用状态；因此索引尚未完成物理删除时，已忘记或未确认来源也不会重新被长期检索采用。模型尚未加载、队列繁忙或请求超时会退回关键词候选，聊天可继续。

## 配置与维护

- COMPANION_DATA_DIR：业务数据库和 vectors 的根目录，默认 data。
- VECTOR_PYTHON：Python 启动命令，默认 python。
- MEMORY_VECTOR_ENABLED=false：不启动向量进程，保留关键词检索。
- 配置页 Memory Agent：查看模型、维数、索引片段数量及本机运行状态；检索结果显示来自关键词、语义或两者。
- npm run verify:vector：使用隔离的虚构记录测试无关键词命中的语义检索、删除和重启持久性。

同一个 vectors 目录仅由一个 worker 持有。停服后备份 memory.sqlite 与 vectors 整个目录；索引损坏可在停服后移走 vectors，再启动从可用记忆重建。更换模型或维数时必须使用新 collection，不混用旧向量。当前本地模式面向单人 Demo，没有独立对外数据库端口；不是生产集群部署。

向量相似不意味着事实相同，本次没有用向量自动合并记忆或覆盖否定/更正，原有保守去重与用户确认继续生效。

官方参考：[Qdrant Client 本地持久模式](https://github.com/qdrant/qdrant-client#local-mode)、[FastEmbed 模型列表](https://qdrant.tech/documentation/embeddings/fastembed/)、[模型仓库](https://huggingface.co/Qdrant/bge-small-zh-v1.5)。
