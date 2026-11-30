# Meoo 项目开发指南

本项目从 [Meoo](https://meoo.space) 平台导出，修改后可重新导入。
以下规则确保项目能被平台正确识别和恢复，请在使用本地 AI 工具（Cursor / Copilot / Claude Code 等）开发时遵守。

## 运行融合版小棘 Demo

先在 `companion-demo` 项目根目录启动小棘 API，再在 `bramble-app` 目录启动 Expo Web：

```powershell
# companion-demo 根目录
npm start

# 新终端，进入 bramble-app
pnpm install
pnpm exec expo start --web --port 3015
```

浏览器打开 `http://localhost:3015`。聊天使用小棘服务端 SSE 接口，回复通过本地 ChatTTS 自动播报并可重播；聊天和日记页均支持按住录音，日记语音在设备本地保存、调用本机语音识别转写，也可以回放和删除。记忆页读取记忆 Agent 的记录。模型密钥由 companion-demo 服务端管理。

默认 API 地址为 `http://127.0.0.1:8790/api/v1`，也可用 `EXPO_PUBLIC_COMPANION_API_URL` 或应用内 API 地址配置覆盖。当前电脑上的 Web Demo 可直接访问本机服务；真机与生产 App 需要设置设备可达的 HTTPS API 地址，并配置身份认证与用户数据隔离。Pipecat 全双工通话的移动端部署仍待配置。

`pnpm dev` 脚本内含 Unix shell 环境变量写法；Windows 下请使用上面的直接 Expo 命令。

## 原 Meoo 项目说明

```bash
pnpm install
pnpm dev
```

开发服务器端口：**3015**（`http://localhost:3015`）

## 开发约束

- **技术栈**：react + none，不要更换框架或构建工具（如切换为 Angular / Svelte），否则导入时会被拒绝
- **不要删除以下文件**：`meoo-manifest.json`、`meoo-cloud-snapshot.json`（重新导入时需要；同名隐藏文件为平台兼容副本）

## 导入回平台

1. 将项目打包为 ZIP（排除 `node_modules`、`.git`、`dist` 目录）
2. 在 Meoo 首页点击输入框的「+」→「导入项目」
3. 上传 ZIP → 平台自动验证 → 创建新项目

