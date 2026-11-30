# 文字试用的用户隔离

2026-11-22 已部署到现有 HTTPS 试用网关；本说明覆盖 TRIAL.md 中旧共享账号描述。

## 登录与数据

- 每人独立随机邀请码，服务端 `.trial/users.json` 绑定固定 UUID；旧共享 access-code 不再接受登录。邀请码等同密码，不可多人共用。
- 登录后 HttpOnly/Secure/SameSite Cookie 指向服务端账号，身份不取自客户端 userId、请求头或 conversation。
- 网关为每个账号按需启动独立后端进程，数据库与记忆位于 `.trial/users/<UUID>/`。SQLite、FTS、原子事实、人物关系、事件、历史、配置、服务端日记均独立。
- 后端只监听 loopback，内部请求使用每个 worker 独立随机密钥，网关覆盖外部伪造密钥。当前最多五个用户后端进程，未验证五人实用性能上限。
- 每个账号当前使用 SQLite FTS 记忆检索；关闭各进程的向量模型，避免重复占用内存，不表示停用原子事实记忆。
- 试用站关闭语音识别、ChatTTS、通话和真实手机推送，原本机开发站不变。
- 日记、待办、成长等 Bramble 本地数据以及录音 IndexedDB 增加账号命名空间，不导入旧共享空间。它们仍为浏览器本地数据，不具备跨设备同步。
- 页面右上角可退出；登录新账号后旧标签页 API 请求会被拒绝，重新聚焦会刷新身份。退出不删除记录。

## 发放与管理

已创建五个邀请码；运行 `node scripts/trial-invitations.mjs` 生成 `.trial/invitations/tester-1.txt` 至 `tester-5.txt`，分别私下发给对应测试者，不要发完整 users.json。

新增账号：`node scripts/trial-invitations.mjs create 测试者名称`。worker 上限仍为五个，不代表新增后可无限同时使用。

禁用：将 users.json 对应账号 enabled 改为 false，后续请求立即拒绝。修改邀请码可防止新登录；要使现有会话也失效，重启网关。重启时测试者需重新登录，数据保留。

## 已验证

公网 HTTPS 两账号：未登录拒绝；甲的手动记忆乙不可读；乙删除甲记忆无效；相同 conversation 下历史分开；伪造 userId 不影响所属身份；乙清空历史不影响甲；身份请求头与 Cookie 不符返回 409；HTML 注入对应账号的本地存储命名空间；旧共享口令失效；内部密钥不接受外部覆盖。

TypeScript 检查、正式 Web 构建、117 项常规测试通过。浏览器实际切换账号的可视化验收尚未完成；本机管理员仍可读取磁盘和日志，此方案不隔离服务器管理员。
