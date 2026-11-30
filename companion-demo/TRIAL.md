# 小棘受控试用

**当前版本已改为一人一码、独立数据库的文字试用。** 以 USER-ISOLATION.md 为准；下文共享档案、8791 和语音测试为部署历史，当前网关按账号分配后端，不再接受旧共享口令。

2026-11-22：本机后端 + Cloudflare 临时 HTTPS 隧道，入口为 3020 登录网关。不是云服务器独立部署，电脑需要保持开机联网。

- 启动：PowerShell 执行 `./scripts/start-trial.ps1`。
- 当前链接见 `.trial/tunnel-error.log` 中的 `https://…trycloudflare.com`；隧道重启可能改变网址。
- 邀请口令在 `.trial/access-code.txt`；不要将该文件、日志、模型密钥或个人数据库发布到代码仓库。
- 登录后使用 HttpOnly/Secure Cookie，八小时有效；API、SSE、WebSocket 都需要登录。
- HTTPS 前端使用同源 `/api/v1`，通话使用同源 WSS；网关 API 转发至本机 8791，页面直接提供 `bramble-app/trial-dist` 正式静态构建，不依赖 Metro。
- 更新前端：在 bramble-app 执行 `pnpm exec expo export --platform web --output-dir trial-dist`，完成后用户刷新。构建目录不包含源码或密钥。
- 独立后端启动文件 `scripts/trial-api.mjs` 使用 `.trial/data/`，原始 `data/` 保留。试用记录会持续保存，不会在重启时清空。
- 试用环境关闭真实手机通知，只保留风险识别和页面提示。正式使用通知需另行配置试用接收者。
- 退出开放：结束 cloudflared 进程即可撤掉此公网入口。
- 口令轮换：修改口令文件并重启 trial-gateway；重启会使全部登录会话失效。

## 使用边界

当前试用档案从独立空白数据库开始，不读取原本机聊天和记忆；仍不具备测试者之间的账号数据隔离。仅适合由开发者陪同、一次一位使用虚构信息的功能试用，不能开放多人独立私密使用。第二位可能召回第一位的测试信息。

实时通话已验证公网 WSS 返回 Pipecat ready；没有通过远程手机实际验证完整录音、识别和音频播放。试用环境中已有通话时，新连接返回明确忙碌错误，不会挂断上一位。

## 已运行检查

- 未登录 API 401；口令登录 303；登录后首页/API 200。
- 公网真实文字聊天：SSE delta/done，无 error。
- 公网 WSS：Pipecat ready，16kHz。
- Bramble TypeScript 检查通过。
- 2026-11-22 正式构建成功；公网页面和 SPA 子路由 200，源码路径 404。
- 独立试用数据库手动记忆列表为空；手机预警关闭状态验证成功。
- 真实 PCM 测试音频 → Pipecat/VAD → ASR 转写 → 第二次开口打断 → 挂断清理检查通过。
- ChatTTS CUDA 合成返回 200 和 PCM 音频，无错误。
- 公网双连接测试：第二连接收到忙碌，第一连接保持打开。
- 常规测试 117/117 通过。
