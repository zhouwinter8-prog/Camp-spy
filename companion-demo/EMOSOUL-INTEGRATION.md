# EmoSoul 模块设计适配记录

参考仓库：https://github.com/harvest0623/EmoSoul-Companion

审查提交：`01b59e861df723b50f4dc1e5585c5d2c15df884b`。

公开文件树及 GitHub 仓库元数据未显示明确许可证（license: null）。本次基于功能设计独立编写当前 Demo 的模块，不导入、分发上游源码、素材或 Live2D 模型。此记录不是对上游授权的认定。

| 上游参考文件 | 当前对应实现 | 适配方式 |
| --- | --- | --- |
| backend/src/services/emotionDiaryService.js | soul.mjs / 心情日记 | 用户主动选择情绪与强度，SQLite 保存，默认不进入模型上下文 |
| backend/src/controllers/emotionAnalysisController.js | soul.mjs / 七日分布 | 统计主动自评次数；不接摄像头、Coze 或自动心理判断 |
| backend/src/services/todoService.js | soul.mjs / 小目标 | 新增、完成/撤销、删除及单条分享开关 |
| frontend/src/constants/chatModes.js | soul.mjs activities / 聊天活动选择 | 游戏、创作、学习、思维练习、自我探索，接现有通用模型 API |
| frontend/src/pages/SelfExploration/index.jsx | public/space.js / 相处偏好 | 称呼、交流风格及可变的价值偏好；不将短问卷判定为人格类型 |

新增数据存于原 SQLite 的 `soul_diary`、`soul_goals`、`soul_profile` 表，不覆盖原有对话与个人记忆。

模型上下文仅包含勾选分享的最近三条日记、最多五个未完成目标和已允许使用的相处偏好。撤销分享会停止在后续请求中提供对应记录，但不能撤销之前已发送给模型的内容，也不会自动删除聊天中已有的信息。

本轮未接入的上游功能：多用户账号、社交发布、Live2D 素材、健康数据、摄像头情感分析、Coze 工作流。当前仍为单人本机 Demo。
