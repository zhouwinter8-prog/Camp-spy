# 统一记忆来源与时间语义

`unified_memory.py` 适配自 `../agent-v1/memory.py` 的设计：原始观测与核验身份分表、附近身份合并、画像历史、待办、会话日期和证据截图。已只读检查原模块；没有修改 agent-v1 下的文件。

本项目增加 tracks / track_views、entity_versions、understandings、intent_history，保留每次结果实际可得时间。显式历史查询 `as_of` 只使用该时刻之前的原始视图、核验版本、画像和待办；禁止拿当前实体的末次时间或后来的截图回答过去的问题。

普通当前查询没有足够实体时可触发惰性理解，只提供查询请求前已捕获的视图。新推导结果按真实完成时间入库，回答截止时刻随推导完成更新，日志同时记录 requested_at/source_cutoff/as_of。显式历史查询不执行这种补推导，避免回填“当时已经知道”的假象。
