# 随行助手接入

2026-11-30，小棘新增 wevisone.mjs 并复用现有 /api/chat 的陪伴、回应策略、长期记忆及来源机制。相邻的 wevisone-live-pipeline 通过本机HTTP接入。

- POST /api/wevisone/context：以 session + observations 同步完整视觉会话快照。传感器证据存独立表，不进入用户原话与个人事实提取；更新同一会话时同步删除与撤回。
- POST /api/chat 可携带 wevisone: {session, execution:{reply,status,error}}。系统仅注入执行结果与最多8条视觉证据；done事件新增 visualSources 与 proposals。现有客户端不带该字段时保持原行为。
- 视觉来源保留状态、时间、方向与截图路径。视觉证据变更后，相应助手历史不再作为后续上下文。个人记忆仍用原有确认、拒绝、纠正、事件策略和遗忘；关闭记忆/禁止回忆时不注入历史视觉记录。
- 单用户本机协议，沿用服务现有Host/Origin校验。不增加外部通知，不暴露密钥，不直接访问另一项目数据库。

完整运行方式与边界见相邻项目 docs/xiaoci-integration.md。新增 wevisone.test.mjs 两项检查已加入 npm test，总计179项通过；Python端6项集成测试使用真实Node服务和模型替身。真实模型问候在隔离临时库通过，不能代替真实视觉或眼镜验收。
